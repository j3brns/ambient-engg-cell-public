# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""CloudFront routing, response security, and frontend asset deployment.

Builder functions receive the owning stack as their construct scope. This keeps
logical IDs stable while the orchestrator controls dependency ordering.
"""

import hashlib
import time

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from cdk_nag import NagSuppressions

from .paths import FRONTEND_DIST


def create_cloudfront_distribution(stack) -> cloudfront.Distribution:
    """Create CloudFront distribution for frontend and API"""
    cloudfront_access_logs_bucket = s3.Bucket(
        stack,
        f"{stack.config.stack_name}-CloudFrontAccessLogsBucket",
        removal_policy=RemovalPolicy.RETAIN
        if stack.config.retain_data_on_delete
        else RemovalPolicy.DESTROY,
        auto_delete_objects=not stack.config.retain_data_on_delete,
        enforce_ssl=True,
        block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        encryption=s3.BucketEncryption.S3_MANAGED,
        object_ownership=s3.ObjectOwnership.OBJECT_WRITER,
        lifecycle_rules=[
            s3.LifecycleRule(
                id="DeleteOldLogs",
                enabled=True,
                expiration=Duration.days(7),
                abort_incomplete_multipart_upload_after=Duration.days(1),
            )
        ],
    )

    NagSuppressions.add_resource_suppressions(
        cloudfront_access_logs_bucket,
        [
            {
                "id": "AwsSolutions-S1",
                "reason": "This is a logs destination bucket; enabling access logs would create circular logging",
            }
        ],
    )

    s3_origin = origins.S3BucketOrigin.with_origin_access_control(stack.website_bucket)

    default_cache_policy = (
        cloudfront.CachePolicy.CACHING_DISABLED
        if stack.config.cloudfront_cache_disable
        else cloudfront.CachePolicy.CACHING_OPTIMIZED
    )

    assets_cache_policy = (
        cloudfront.CachePolicy.CACHING_DISABLED
        if stack.config.cloudfront_cache_disable
        else cloudfront.CachePolicy.CACHING_OPTIMIZED
    )

    # Security headers policy for all responses
    security_headers_policy = cloudfront.ResponseHeadersPolicy(
        stack,
        f"{stack.config.stack_name}-SecurityHeadersPolicy",
        response_headers_policy_name=f"{stack.config.stack_name}-security-headers",
        security_headers_behavior=cloudfront.ResponseSecurityHeadersBehavior(
            content_type_options=cloudfront.ResponseHeadersContentTypeOptions(override=True),
            frame_options=cloudfront.ResponseHeadersFrameOptions(
                frame_option=cloudfront.HeadersFrameOption.DENY, override=True
            ),
            referrer_policy=cloudfront.ResponseHeadersReferrerPolicy(
                referrer_policy=cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN,
                override=True,
            ),
            strict_transport_security=cloudfront.ResponseHeadersStrictTransportSecurity(
                access_control_max_age=Duration.days(365),
                include_subdomains=True,
                override=True,
            ),
            xss_protection=cloudfront.ResponseHeadersXSSProtection(
                protection=True, mode_block=True, override=True
            ),
            content_security_policy=cloudfront.ResponseHeadersContentSecurityPolicy(
                # Defense-in-depth for a UI that renders LLM output
                # (chat/job responses via react-markdown). No inline
                # script/style, no plugins/objects, and framing
                # disallowed entirely (frame-ancestors backs up the
                # X-Frame-Options DENY above). connect-src covers
                # same-origin API calls (proxied through this
                # distribution at /prod/*) plus Cognito's IdP/token
                # endpoints that Amplify Auth calls directly from
                # the browser; img-src allows the AWS sign-in page
                # logo asset used in the login layout.
                # CSP host-source wildcards are only valid as a
                # LEADING label (e.g. `*.example.com`) - a wildcard
                # in the middle of a hostname like
                # `cognito-idp.*.amazonaws.com` is not valid syntax
                # and browsers silently drop that source entry,
                # blocking every Cognito call Amplify Auth makes
                # (observed as a live CSP violation against
                # cognito-idp.<region>.amazonaws.com). Cognito's
                # regional endpoints are always
                # `<service>.<region>.amazonaws.com`, and this stack
                # already knows its own deployment region at synth
                # time, so the exact hostnames are generated instead
                # of attempted via wildcard.
                content_security_policy=(
                    "default-src 'self'; "
                    "script-src 'self'; "
                    "style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data: https://*.amazonaws.com; "
                    f"connect-src 'self' https://cognito-idp.{stack.region}.amazonaws.com "
                    f"https://cognito-identity.{stack.region}.amazonaws.com; "
                    "object-src 'none'; "
                    "base-uri 'self'; "
                    "frame-ancestors 'none'"
                ),
                override=True,
            ),
        ),
    )

    # SPA routing: rewrite any extension-less request path to /index.html
    # at the viewer-request stage of the default (S3) behavior. The
    # function is scoped to the default behavior only so API responses
    # on /prod/* pass through untouched.
    spa_router_fn = cloudfront.Function(
        stack,
        f"{stack.config.stack_name}-SpaRouterFunction",
        function_name=f"{stack.config.stack_name}-spa-router",
        comment=(
            "Rewrites client-side React Router paths to /index.html so "
            "deep links and page refreshes load the SPA shell."
        ),
        code=cloudfront.FunctionCode.from_inline(
            "\nfunction handler(event) {\n    var request = event.request;\n    var uri = request.uri;\n    if (uri === '' || uri === '/') {\n        return request;\n    }\n    // Paths with a file extension are real assets; everything else is a\n    // React Router path and gets rewritten to the SPA shell.\n    var hasExtension = /\\.[a-zA-Z0-9]{1,8}$/.test(uri);\n    if (hasExtension) {\n        return request;\n    }\n    request.uri = '/index.html';\n    return request;\n}\n"
        ),
    )

    distribution = cloudfront.Distribution(
        stack,
        f"{stack.config.stack_name}-Distribution",
        default_root_object="index.html",
        default_behavior=cloudfront.BehaviorOptions(
            origin=s3_origin,
            viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            compress=True,
            cache_policy=default_cache_policy,
            response_headers_policy=security_headers_policy,
            function_associations=[
                cloudfront.FunctionAssociation(
                    function=spa_router_fn,
                    event_type=cloudfront.FunctionEventType.VIEWER_REQUEST,
                ),
            ],
        ),
        additional_behaviors={
            "/assets/*": cloudfront.BehaviorOptions(
                origin=s3_origin,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                compress=True,
                cache_policy=assets_cache_policy,
                origin_request_policy=cloudfront.OriginRequestPolicy(
                    stack,
                    f"{stack.config.stack_name}-AssetsOriginRequestPolicy",
                    origin_request_policy_name=f"{stack.config.stack_name}-assets-origin-request-policy",
                    query_string_behavior=cloudfront.OriginRequestQueryStringBehavior.all(),
                    header_behavior=cloudfront.OriginRequestHeaderBehavior.allow_list(
                        "Accept",
                        "Accept-Language",
                        "Cache-Control",
                        "Content-Type",
                        "Origin",
                        "Referer",
                        "User-Agent",
                    ),
                ),
            ),
            "/prod/*": cloudfront.BehaviorOptions(
                origin=origins.HttpOrigin(
                    f"{stack.api_gateway.rest_api_id}.execute-api.{stack.region}.amazonaws.com",
                    origin_ssl_protocols=[
                        cloudfront.OriginSslPolicy.TLS_V1_2,
                    ],
                    protocol_policy=cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
                ),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
            ),
        },
        # SPA fallback is handled by spa_router_fn so API 404s on
        # /prod/* pass through as genuine 404s.
        enable_ipv6=False,
        enable_logging=True,
        log_bucket=cloudfront_access_logs_bucket,
    )

    NagSuppressions.add_resource_suppressions(
        distribution,
        [
            {
                "id": "AwsSolutions-CFR4",
                "reason": "Using default CloudFront domain; TLS 1.2 enforcement requires custom domain with ACM certificate",
            }
        ],
    )

    return distribution


def deploy_frontend(stack):
    """Deploy frontend assets to S3 and invalidate CloudFront"""
    deployment_timestamp = (
        str(int(time.time())) if stack.config.cloudfront_cache_disable else "2025-06-16T19:41:00Z"
    )
    build_hash = (
        hashlib.sha256((deployment_timestamp + str(time.time())).encode()).hexdigest()[:8]
        if stack.config.cloudfront_cache_disable
        else "static"
    )

    aws_exports = s3deploy.Source.json_data(
        "aws-exports.json",
        {
            "region": stack.region,
            "Auth": {
                "Cognito": {
                    "userPoolClientId": stack.user_pool_client.user_pool_client_id,
                    "userPoolId": stack.user_pool.user_pool_id,
                    "identityPoolId": stack.identity_pool.ref,
                },
            },
            "API": {
                "REST": {
                    "MultiAgentApi": {
                        "endpoint": f"https://{stack.distribution.distribution_domain_name}/prod",
                    },
                },
            },
            "lastUpdated": deployment_timestamp,
            # Only bucket ambient S3 signals may point at. Surfaced
            # here so the signals UI can show/prefill it instead of
            # accepting a free-text bucket name.
            "signalUploadsBucket": stack.signal_uploads_bucket.bucket_name,
        },
    )

    frontend_asset = s3deploy.Source.asset(str(FRONTEND_DIST))

    cache_control = (
        [
            s3deploy.CacheControl.no_cache(),
            s3deploy.CacheControl.no_store(),
            s3deploy.CacheControl.must_revalidate(),
            s3deploy.CacheControl.max_age(Duration.seconds(0)),
        ]
        if stack.config.cloudfront_cache_disable
        else [
            s3deploy.CacheControl.set_public(),
            s3deploy.CacheControl.max_age(Duration.days(365)),
        ]
    )

    stack._bucket_deployment = s3deploy.BucketDeployment(
        stack,
        f"{stack.config.stack_name}-UserInterfaceDeployment",
        prune=False,
        sources=[frontend_asset, aws_exports],
        destination_bucket=stack.website_bucket,
        distribution=stack.distribution,
        cache_control=cache_control,
        metadata=(
            {
                "deployment-timestamp": deployment_timestamp,
                "build-hash": build_hash,
                "cdk-deployment": "true",
            }
            if stack.config.cloudfront_cache_disable
            else None
        ),
        sign_content=True if stack.config.cloudfront_cache_disable else False,
        extract=True,
    )

    # The CDK helper otherwise uses a hyphen-stripped name outside our IAM prefix.
    layer = stack._bucket_deployment.node.find_child("AwsCliLayer").node.default_child
    if not isinstance(layer, lambda_.CfnLayerVersion):
        raise TypeError("Expected the pinned BucketDeployment AWS CLI layer")
    layer.layer_name = f"{stack.config.stack_name}-FrontendDeploymentAwsCli"
