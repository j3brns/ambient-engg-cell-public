"""Build a sealed Linux ARM64 AgentCore CodeZip from the root lock; never publish."""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import yaml

from agent.build_source import build_source

REPOSITORY = Path(__file__).resolve().parents[1]
MAX_ZIP_BYTES = 250 * 1024 * 1024
MAX_UNZIPPED_BYTES = 750 * 1024 * 1024


def operational_config(repository: Path, model_id: str, guardrail_arn: str, version: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9._:-]+", model_id):
        raise ValueError("Exact model ID is required")
    if not re.fullmatch(r"arn:aws:bedrock:us-east-1:[0-9]{12}:guardrail/[a-z0-9]+", guardrail_arn):
        raise ValueError("Exact us-east-1 guardrail ARN is required")
    if not re.fullmatch(r"[1-9][0-9]*", version):
        raise ValueError("Published guardrail version is required")
    config = yaml.safe_load((repository / "agent/config.example.yaml").read_text())
    config["aws"]["bedrock"] = {
        "model_id": model_id,
        "region_name": "us-east-1",
        "guardrail_id": guardrail_arn,
        "guardrail_version": version,
        "max_tokens": 512,
    }
    config["agent"].update(verbose=False, max_iterations=3)
    config["execution"]["session_cache"] = {"max_sessions": 20, "ttl_seconds": 300}
    expected = {"text_inspection", "human_input", "s3_list", "s3_reader"}
    if len(config["tools"]) != 4 or {tool["type"] for tool in config["tools"].values()} != expected:
        raise ValueError("Review changed operational tool inventory")
    for tool in config["tools"].values():
        tool["enabled"] = True
    return config


def build_environment() -> dict[str, str]:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
    environment.update(
        AWS_EC2_METADATA_DISABLED="true",
        AWS_CONFIG_FILE=os.devnull,
        AWS_SHARED_CREDENTIALS_FILE=os.devnull,
        AWS_ENDPOINT_URL="http://127.0.0.1:9",
        UV_COMPILE_BYTECODE="false",
    )
    return environment


def dependency_commands(repository: Path, requirements: Path, package: Path) -> list[list[str]]:
    return [
        [
            "uv",
            "export",
            "--locked",
            "--project",
            str(repository),
            "--extra",
            "agent",
            "--no-dev",
            "--no-default-groups",
            "--no-emit-project",
            "--no-header",
            "--output-file",
            str(requirements),
        ],
        [
            "uv",
            "pip",
            "install",
            "--python-version",
            "3.13",
            "--python-platform",
            "aarch64-manylinux_2_28",
            "--only-binary",
            ":all:",
            "--no-deps",
            "--require-hashes",
            "--target",
            str(package),
            "--requirements",
            str(requirements),
        ],
    ]


def normalize_records(files: dict[str, Path]) -> None:
    """RECORD must describe packaged files, not excluded host launchers/bytecode."""
    for name, path in files.items():
        if not name.endswith(".dist-info/RECORD"):
            continue
        rows = []
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.reader(stream):
                if len(row) != 3:
                    raise ValueError("Malformed dependency RECORD")
                recorded = PurePosixPath(row[0])
                if recorded.as_posix() in files:
                    rows.append(row)
                    continue
                parts = list(recorded.parts)
                while parts and parts[0] == "..":
                    parts.pop(0)
                if (
                    parts
                    and parts[0] == "bin"
                    or "__pycache__" in parts
                    or recorded.suffix in {".pyc", ".pyo"}
                ):
                    continue
                raise ValueError("Dependency RECORD references an unreviewed missing file")
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream, lineterminator="\n").writerows(sorted(rows))


def archive_package(package: Path, destination: Path) -> dict[str, str]:
    """Deterministic archive metadata and modes; exclude architecture-specific bytecode."""
    files = {}
    for path in sorted(package.rglob("*")):
        if path.is_symlink():
            raise ValueError("Runtime package must not contain symlinks")
        if (
            path.is_file()
            and path.relative_to(package).parts[0] != "bin"
            and "__pycache__" not in path.parts
            and path.suffix not in {".pyc", ".pyo"}
        ):
            with path.open("rb") as stream:
                header = stream.read(20)
            if header.startswith(b"\x7fELF") and (
                len(header) < 20 or header[5] != 1 or int.from_bytes(header[18:20], "little") != 183
            ):
                raise ValueError("Runtime native library is not Linux ARM64")
            files[path.relative_to(package).as_posix()] = path
    if not files or sum(path.stat().st_size for path in files.values()) > MAX_UNZIPPED_BYTES:
        raise ValueError("Empty or oversized runtime package")
    normalize_records(files)
    directories = sorted(
        {parent.as_posix() for name in files for parent in Path(name).parents if str(parent) != "."}
    )
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in directories:
            info = zipfile.ZipInfo(name + "/", (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o40755 << 16) | 0x10
            archive.writestr(info, b"")
        for name, path in files.items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    if destination.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError("Runtime ZIP exceeds AgentCore limit")
    return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}


def source_revision(repository: Path) -> str:
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repository, text=True, timeout=30
    ).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Exact source revision required")
    paths = [
        "src/ambient_cell/agent",
        "src/ambient_cell/__init__.py",
        "agent",
        "LICENSES/ambient-MIT-0.txt",
        "pyproject.toml",
        "uv.lock",
    ]
    for relative in paths:
        source = repository
        for component in Path(relative).parts:
            source = source / component
            if source.is_symlink():
                raise ValueError("Runtime source inputs must not contain symlinks")
        if any(path.is_symlink() for path in source.rglob("*")):
            raise ValueError("Runtime source inputs must not contain symlinks")
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", *paths],
        cwd=repository,
        text=True,
        timeout=30,
    )
    if dirty:
        raise ValueError("Commit runtime source and lock before building a reviewable package")
    return revision


def build_runtime(
    repository: Path, output: Path, model_id: str, guardrail_arn: str, version: str
) -> dict:
    repository = repository.resolve()
    output = output.resolve()
    if output.exists():
        raise FileExistsError("Use a fresh runtime output directory")
    revision = source_revision(repository)
    config = operational_config(repository, model_id, guardrail_arn, version)
    output.mkdir(parents=True)
    try:
        with tempfile.TemporaryDirectory(prefix="ambient-runtime-") as temporary:
            workspace = Path(temporary)
            config_path = workspace / "config.yaml"
            config_path.write_text(yaml.safe_dump(config, sort_keys=False))
            source = build_source(repository, workspace / "source", config_path)
            package = workspace / "package"
            package.mkdir()
            requirements = output / "requirements.lock.txt"
            for command in dependency_commands(repository, requirements, package):
                subprocess.run(
                    command, cwd=repository, env=build_environment(), check=True, timeout=600
                )
            shutil.copytree(source / "src/ambient_cell", package / "ambient_cell")
            shutil.copytree(source / "agent", package / "agent")
            shutil.copytree(source / "LICENSES", package / "LICENSES")
            shutil.copy2(source / "app.py", package / "app.py")
            archive = output / "runtime.zip"
            inventory = archive_package(package, archive)
        review = {
            "source_revision": revision,
            "runtime": "PYTHON_3_13",
            "architecture": "arm64",
            "model_id": model_id,
            "guardrail_arn": guardrail_arn,
            "guardrail_version": version,
            "max_output_tokens": 512,
            "max_iterations": 3,
            "tools": sorted(config["tools"]),
            "zip_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "lock_sha256": hashlib.sha256((repository / "uv.lock").read_bytes()).hexdigest(),
            "requirements_sha256": hashlib.sha256(requirements.read_bytes()).hexdigest(),
            "files": inventory,
            "uploaded": False,
        }
        (output / "review.json").write_text(json.dumps(review, indent=2) + "\n")
        return review
    except Exception:
        shutil.rmtree(output)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-id", default="amazon.nova-lite-v1:0")
    parser.add_argument("--guardrail-arn", required=True)
    parser.add_argument("--guardrail-version", required=True)
    args = parser.parse_args()
    result = build_runtime(
        REPOSITORY, args.output, args.model_id, args.guardrail_arn, args.guardrail_version
    )
    print("Runtime ZIP SHA256:", result["zip_sha256"])


if __name__ == "__main__":
    main()
