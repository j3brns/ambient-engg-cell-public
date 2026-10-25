# Infrastructure composition and offline reproduction

`MultiAgentStack` orchestrates dependencies. Builder functions receive the owning
stack as their construct scope, so extracting them does not introduce construct
nesting, rename resources, or change logical IDs. Modules separate storage,
AgentCore permission rendering, job Lambdas, signal/chat Lambdas, API routes,
frontend delivery, and operations/security exceptions. No runtime class mutation
or method reattachment is used. Every Python module is below 500 lines.

## Verification

From the repository root, with the root project test/deployment extras installed:

```bash
AWS_EC2_METADATA_DISABLED=true python -m pytest checks/infrastructure -q
```

The tests synthesize CDK locally with a temporary frontend asset and fixed account
and region. No AWS API calls, credentials, deployment, or production build are
needed. Both partition-literal and partition-token CDK contexts are exercised.
Assertions cover queues, encryption, TLS policies, partial batch failure reporting,
conversation/chat expiry, idempotency expiry, Cognito authorization, account/region
bounds on AgentCore invocation, exact bootstrap permissions and suppression scope,
and absence of unsuppressed cdk-nag errors.

Initial extraction validation used Python 3.12.14, aws-cdk-lib 2.274.0, cdk-nag 2.38.2,
constructs 10.8.1, and pytest 8.4.2; all 10 tests passed. The signal management ARN
is expressed with adjacent f-strings compatible with Python 3.11.

Full offline synthesis used a local copy of `config.example.yml`, fixed dummy
account `111111111111`, region `us-east-1`, metadata disabled, and existing local
frontend assets. Comparison against the pre-refactor synth retained all 196
multi-agent and 9 base-stack resources. After removing only cdk-nag metadata,
Lambda asset S3 keys, deployment source archive keys, and development deployment
timestamp/build hash, both complete templates were exactly equal. These exclusions
are nondeterministic packaging/configuration values; resource identities, code
strings, IAM policy documents, event wiring, outputs and every other property
were compared without normalization. No deployment was attempted.

## Bootstrap asset finding

The previously unsuppressed `AwsSolutions-IAM5` error was the generated
BucketDeployment provider's read permission on the bootstrap bucket object ARN.
The prior exception matched `arn:aws:...`, while synthesis without CDK CLI context
rendered `arn:<AWS::Partition>:...`. The policy grants only `s3:GetObject*`,
`s3:GetBucket*`, and `s3:List*` on the fixed bootstrap bucket and its objects.
The object-key wildcard is required for content-addressed CDK archives.

The stale stack-level bootstrap exception was removed. Its replacement is attached
only to the generated provider's DefaultPolicy, with exact object ARN strings for
both partition renderings, fixed to the configured account and region. It does
not suppress other buckets, wildcard actions, or future findings. Tests assert
both the policy contents and exact exception strings. IAM permissions were not
changed, and no dependency pin was needed.

Existing reviewed suppressions elsewhere in this imported stack were retained.
The standard example still reports three cdk-nag warnings: optional API WAF,
CloudFront WAF, and CloudFront geographic restrictions. These are not errors and
were not suppressed by this change. Existing CDK deprecation notices also remain.

## Maintained source layout

`infrastructure/` owns the CDK application and deployment configuration; root
`cdk.json` invokes `python -m infrastructure.app`. Copy
`infrastructure/config.example.yml` to `infrastructure/config.yml` for local
synthesis. The configuration copy is ignored by Git. Build browser assets with
`npm --prefix frontend ci` and `npm --prefix frontend run build`.

`paths.py` derives configuration, source assets and frontend output from its own
file location. The app therefore does not depend on the invoking working
directory. Lambda archives contain root `src/`, and all nine application handlers
resolve through `ambient_cell.platform`. Their archive includes platform and
domain packages together. Package initializers must not initialize runtime
clients or import the separate agent implementation. The optional frontend config
custom resource handler is maintained in `src/ambient_cell/platform`.

Layout verification on Python 3.11.14 retained all original 10 offline assertions and added two
handler-package assertions (both partition modes): 12 passed. Each fixture now
synthesizes from an unrelated temporary working directory. Before/after complete
template comparison preserved all 196 multi-agent and 9 base resources, including
IAM, routes, storage, outputs and cdk-nag metadata. Only Lambda handler module
prefixes, asset S3 keys, deployment source archive keys and development timestamp/
build hash were normalized. No deployment or live AWS calls were made.

The root frontend passed ESLint and TypeScript/Vite production build using the
existing locked dependency installation. Its existing large-chunk warning remains;
this check does not establish browser behavior. Runtime browser contracts are
maintained separately under the root contracts directory. Historical backend
requirements files were removed in favor of root project dependency ownership.

## Lambda source asset policy

`assets.lambda_source_code` is the single packaging owner for all application
Lambda functions. It packages the complete root `src` tree using CDK's GLOB
ignore mode, excluding only `__pycache__` directories, loose `.pyc`/`.pyo` files,
and generated `.egg-info` entries. Platform/domain code and other package data
remain in the archive. Local package builds or interpreter runs therefore cannot
change its content hash through generated metadata or bytecode.

The offline AssetStaging regression stages the actual maintained Python source
tree (45 modules at this revision), verifies every staged byte plus non-Python
package data, then adds root and nested generated artifacts. The asset object key
and staged contents remain identical; changing real Python source changes the
object key. All 13 infrastructure tests pass on Python 3.11.14. No staging copy or
alternate packaging path is used by production infrastructure.
