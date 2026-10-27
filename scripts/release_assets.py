"""Publish sealed file assets without assuming CDK deployment roles or executing stacks."""

import base64
import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path
from urllib.parse import quote

from scripts import release_changes as cf
from scripts.release_runtime import verify_bucket_encryption
from scripts.release_settings import verify_object_encryption
from scripts.sandbox_assembly import validate_assets

MAX_BYTES = 256 * 1024 * 1024


def sealed_file(directory: Path, packet: dict, path: Path) -> bytes:
    relative = path.relative_to(directory).as_posix()
    safe = cf.safe_file(directory, relative)
    data = safe.read_bytes()
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != packet["files"].get(relative):
        raise ValueError("Asset input differs from the sealed packet")
    return data


def source_files(directory: Path, packet: dict, source: Path) -> dict:
    if source.is_symlink() or not source.is_dir():
        raise ValueError("ZIP asset requires a sealed directory")
    files = {}
    size = 0
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError("Asset symlinks are not supported")
        if path.is_file():
            data = sealed_file(directory, packet, path)
            size += len(data)
            if size > MAX_BYTES:
                raise ValueError("Asset exceeds publisher size limit")
            files[path.relative_to(source).as_posix()] = data
        elif not path.is_dir():
            raise ValueError("Asset contains a special file")
    return files


def zip_bytes(files: dict) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return output.getvalue()


def equivalent_zip(data: bytes, files: dict) -> bool:
    """Legacy CDK ZIP bytes can differ, but their complete file contents cannot."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            actual = {}
            size = 0
            for item in archive.infolist():
                path = Path(item.filename)
                mode = item.external_attr >> 16
                if path.is_absolute() or ".." in path.parts or "\\" in item.filename:
                    return False
                if item.is_dir():
                    continue
                if stat.S_ISLNK(mode) or item.filename in actual:
                    return False
                size += item.file_size
                if size > MAX_BYTES or item.filename not in files:
                    return False
                actual[item.filename] = archive.read(item)
            return actual == files
    except (zipfile.BadZipFile, RuntimeError, ValueError):
        return False


def object_bytes(s3, target: dict, version: str) -> bytes:
    result = s3.get_object(**target, VersionId=version)
    body = result["Body"]
    try:
        data = body.read(MAX_BYTES + 1)
    finally:
        body.close()
    if result.get("VersionId") != version or len(data) > MAX_BYTES:
        raise ValueError("Asset version or size changed")
    return data


def checked_head(s3, target, version=None):
    try:
        return s3.head_object(
            **target, **({"VersionId": version} if version else {}), ChecksumMode="ENABLED"
        )
    except Exception as error:
        if cf.missing(error):
            return None
        raise


def verify_object(s3, target, head, data, files, version):
    if not head or head.get("VersionId") in (None, "null"):
        raise ValueError("Published asset requires an immutable version")
    if version and head["VersionId"] != version:
        raise ValueError("Published asset version changed")
    expected = base64.b64encode(hashlib.sha256(data).digest()).decode()
    if head.get("ChecksumSHA256") == expected and head.get("ContentLength") == len(data):
        return
    existing = object_bytes(s3, target, head["VersionId"])
    if existing != data and (files is None or not equivalent_zip(existing, files)):
        raise ValueError("Existing asset differs from the sealed source")


def publish(
    s3, bucket, key, account, data, journal, files=None, *, encryption, allow_legacy=False
) -> dict:
    target = {"Bucket": bucket, "Key": key, "ExpectedBucketOwner": account}
    operation = "asset:" + key
    sha = hashlib.sha256(data).hexdigest()
    identity = {"bucket": bucket, "key": key, "sha256": sha}
    retained = journal.entry(operation)
    if any(retained.get(k, v) != v for k, v in identity.items()):
        raise ValueError("Asset journal identity changed")
    version = retained.get("version")
    head = checked_head(s3, target, version)
    if head is None:
        if retained.get("requested") or version:
            raise RuntimeError("Asset upload outcome is unknown; inspect before retry")
        journal.record(operation, **identity, requested=True)
        result = s3.put_object(
            **target,
            Body=data,
            ContentLength=len(data),
            IfNoneMatch="*",
            ChecksumSHA256=base64.b64encode(bytes.fromhex(sha)).decode(),
            Metadata={"sha256": sha},
        )
        version = result.get("VersionId")
        if not version or version == "null":
            raise ValueError("Asset upload did not return an immutable version")
        journal.record(operation, version=version)
        head = checked_head(s3, target, version)
    verify_object(s3, target, head, data, files, version)
    expected_encryption = encryption
    if (
        allow_legacy
        and not journal.entry(operation).get("requested")
        and head.get("ServerSideEncryption") == "AES256"
    ):
        expected_encryption = {"algorithm": "AES256", "key_arn": None, "bucket_key_enabled": False}
    verify_object_encryption(head, expected_encryption)
    journal.record(operation, **identity, verified=True, version=head["VersionId"])
    return {"bucket": bucket, "key": key, "version": head["VersionId"], "source_sha256": sha}


def platform_assets(directory: Path, packet: dict):
    platform_template = cf.safe_file(directory, packet["templates"]["amb-sandbox-MultiAgent"])
    assembly = platform_template.parent
    manifest = json.loads(sealed_file(directory, packet, assembly / "manifest.json"))
    validate_assets(assembly, manifest["artifacts"], packet["account"])
    platform = manifest["artifacts"]["amb-sandbox-MultiAgent"]
    for dependency in platform.get("dependencies", []):
        artifact = manifest["artifacts"][dependency]
        if artifact["type"] != "cdk:asset-manifest":
            continue
        path = cf.safe_file(assembly, artifact["properties"]["file"])
        assets = json.loads(sealed_file(directory, packet, path))
        for asset in assets.get("files", {}).values():
            source = asset["source"]
            if set(source) - {"path", "packaging"}:
                raise ValueError("Unsupported executable or custom asset source")
            local = cf.safe_file(assembly, source["path"])
            files = source_files(directory, packet, local) if source["packaging"] == "zip" else None
            data = zip_bytes(files) if files is not None else sealed_file(directory, packet, local)
            if local == platform_template:
                continue  # Published separately with a pinned version under the template prefix.
            for destination in asset["destinations"].values():
                key = destination["objectKey"]
                if not re.fullmatch(r"[a-f0-9]{64}\.(zip|json)", key):
                    raise ValueError("Asset key must be a content-addressed CDK file")
                yield destination, data, files


def prepare(directory: Path, packet: dict, desired: dict, clients, journal) -> dict:
    verify_bucket_encryption(packet, clients)
    s3 = clients("s3")
    bucket = packet["runtime"]["code_bucket"]
    if (
        s3.get_bucket_versioning(Bucket=bucket, ExpectedBucketOwner=packet["account"]).get("Status")
        != "Enabled"
    ):
        raise ValueError("Asset publishing requires a versioned bootstrap bucket")
    receipts = []
    for destination, data, files in platform_assets(directory, packet):
        if destination["bucketName"] != bucket or destination["region"] != packet["region"]:
            raise ValueError("Asset destination differs from the reviewed bootstrap bucket")
        receipts.append(
            publish(
                s3,
                bucket,
                destination["objectKey"],
                packet["account"],
                data,
                journal,
                files,
                encryption=packet["runtime"]["code_encryption"],
                allow_legacy=True,
            )
        )
    template = cf.encoded(desired)
    key = "ambient-operational-templates/" + hashlib.sha256(template).hexdigest() + ".json"
    receipt = publish(
        s3,
        bucket,
        key,
        packet["account"],
        template,
        journal,
        encryption=packet["runtime"]["code_encryption"],
    )
    return {"assets": receipts, "template_object": receipt}


def template_url(receipt: dict, region: str) -> str:
    return f"https://{receipt['bucket']}.s3.{region}.amazonaws.com/{quote(receipt['key'], safe='/')}?versionId={quote(receipt['version'], safe='')}"


def verify_receipts(plan: dict, account: str, clients) -> None:
    """CDK templates reference unversioned asset keys; reject latest-version drift."""
    s3 = clients("s3")
    for entry in plan["change_sets"]:
        for receipt in entry.get("assets", []):
            target = {
                "Bucket": receipt["bucket"],
                "Key": receipt["key"],
                "ExpectedBucketOwner": account,
            }
            head = checked_head(s3, target)
            if head is None or head.get("VersionId") != receipt["version"]:
                raise ValueError("Planned application asset version changed")
