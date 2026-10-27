"""CodeZip ownership and deterministic packaging contracts, without AWS calls."""

import os
import subprocess
import zipfile
from pathlib import Path

import pytest

from agent.build_runtime import (
    archive_package,
    build_environment,
    dependency_commands,
    operational_config,
    source_revision,
)
from ambient_cell.agent.core.agent_core import resolve_chat_bedrock_kwargs

ROOT = Path(__file__).resolve().parents[2]


def test_operational_profile_has_all_supported_tools_and_bounded_guarded_model():
    config = operational_config(
        ROOT,
        "amazon.nova-lite-v1:0",
        "arn:aws:bedrock:us-east-1:111111111111:guardrail/test123",
        "1",
    )
    assert len(config["tools"]) == 4
    assert all(tool["enabled"] for tool in config["tools"].values())
    assert config["agent"]["max_iterations"] == 3
    assert config["agent"]["verbose"] is False
    kwargs = resolve_chat_bedrock_kwargs(config["aws"]["bedrock"], env={})
    assert kwargs["max_tokens"] == 512
    assert kwargs["guardrails"]["guardrailIdentifier"].endswith(":guardrail/test123")
    assert kwargs["guardrails"]["guardrailVersion"] == "1"


@pytest.mark.parametrize("value", [True, False, 0, -1, 4097, "512", 1.5])
def test_model_output_bound_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        resolve_chat_bedrock_kwargs(
            {"model_id": "model", "region_name": "us-east-1", "max_tokens": value}, env={}
        )


def test_package_commands_use_root_lock_hashes_and_arm64_binary_wheels(tmp_path):
    export, install = dependency_commands(ROOT, tmp_path / "requirements.txt", tmp_path / "package")
    assert "--locked" in export and "--no-emit-project" in export
    assert export[export.index("--extra") + 1] == "agent"
    assert "--require-hashes" in install and "--no-deps" in install
    assert install[install.index("--python-platform") + 1] == "aarch64-manylinux_2_28"
    assert install[install.index("--python-version") + 1] == "3.13"
    assert install[install.index("--only-binary") + 1] == ":all:"


def test_builder_subprocesses_cannot_inherit_aws_credentials(monkeypatch):
    monkeypatch.setenv("AWS_PROFILE", "private")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "secret")
    monkeypatch.setenv("AWS_CONTAINER_CREDENTIALS_FULL_URI", "http://credential-provider")
    env = build_environment()
    assert "AWS_PROFILE" not in env and "AWS_ACCESS_KEY_ID" not in env
    assert "AWS_CONTAINER_CREDENTIALS_FULL_URI" not in env
    assert env["AWS_CONFIG_FILE"] == os.devnull
    assert env["AWS_ENDPOINT_URL"] == "http://127.0.0.1:9"


def test_archive_is_repeatable_and_has_portable_permissions(tmp_path):
    package = tmp_path / "package"
    (package / "agent").mkdir(parents=True)
    (package / "agent/config.yaml").write_text("example")
    (package / "app.py").write_text("print('hello')")
    (package / "bin").mkdir()
    (package / "bin/host-script").write_text("#!/host-specific/interpreter")
    (package / "__pycache__").mkdir()
    (package / "__pycache__/app.pyc").write_bytes(b"host bytecode")
    first, second = tmp_path / "one.zip", tmp_path / "two.zip"
    hashes = archive_package(package, first)
    os.utime(package / "app.py", (1234567890, 1234567890))
    archive_package(package, second)
    assert first.read_bytes() == second.read_bytes()
    assert set(hashes) == {"agent/config.yaml", "app.py"}
    with zipfile.ZipFile(first) as archive:
        assert archive.read("agent/config.yaml") == b"example"
        for item in archive.infolist():
            assert (item.external_attr >> 16) & 0o777 == (0o755 if item.is_dir() else 0o644)
            assert item.date_time == (1980, 1, 1, 0, 0, 0)


def test_archive_rejects_links_and_empty_packages(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    with pytest.raises(ValueError, match="Empty"):
        archive_package(package, tmp_path / "empty.zip")
    (package / "linked").symlink_to(ROOT / "pyproject.toml")
    with pytest.raises(ValueError, match="symlinks"):
        archive_package(package, tmp_path / "linked.zip")


def test_archive_rejects_native_host_binary(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    header = bytearray(20)
    header[:4] = b"\x7fELF"
    header[5] = 1
    header[18:20] = (62).to_bytes(2, "little")
    (package / "library.so").write_bytes(header)
    with pytest.raises(ValueError, match="not Linux ARM64"):
        archive_package(package, tmp_path / "wrong-machine.zip")


@pytest.mark.parametrize("relative", ["src/ambient_cell/__init__.py", "LICENSES/ambient-MIT-0.txt"])
def test_source_binding_rejects_dirty_copied_root_files(tmp_path, relative):
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    target.write_text("reviewed")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=tmp_path,
        check=True,
    )
    assert len(source_revision(tmp_path)) == 40
    target.write_text("unreviewed executable source or licence")
    with pytest.raises(ValueError, match="Commit runtime source"):
        source_revision(tmp_path)


def test_source_binding_rejects_committed_links_before_copy(tmp_path):
    repository = tmp_path / "repo"
    target = repository / "src/ambient_cell/__init__.py"
    target.parent.mkdir(parents=True)
    outside = tmp_path / "outside.py"
    outside.write_text("outside revision")
    target.symlink_to(outside)
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=repository,
        check=True,
    )
    with pytest.raises(ValueError, match="symlinks"):
        source_revision(repository)


@pytest.mark.parametrize("ancestor", ["src", "src/ambient_cell", "LICENSES"])
def test_source_binding_rejects_committed_ancestor_links(tmp_path, ancestor):
    repository = tmp_path / "repo"
    repository.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "__init__.py").write_text("outside code")
    (outside / "agent").mkdir()
    (outside / "ambient-MIT-0.txt").write_text("outside licence")
    link = repository / ancestor
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside, target_is_directory=True)
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=repository,
        check=True,
    )
    with pytest.raises(ValueError, match="symlinks"):
        source_revision(repository)


def test_record_omits_host_launcher_hashes_and_is_reproducible(tmp_path):
    package = tmp_path / "package"
    (package / "demo.dist-info").mkdir(parents=True)
    (package / "demo.py").write_text("pass")
    record = package / "demo.dist-info/RECORD"

    def install_record(host):
        record.write_text(
            f"../../../bin/demo,sha256={host},123\ndemo.py,sha256=code,4\ndemo.dist-info/RECORD,,\n"
        )

    install_record("host-one")
    archive_package(package, tmp_path / "one.zip")
    install_record("host-two")
    archive_package(package, tmp_path / "two.zip")
    assert (tmp_path / "one.zip").read_bytes() == (tmp_path / "two.zip").read_bytes()
    assert "bin/demo" not in record.read_text()
    record.write_text("missing_module.py,sha256=missing,1\n")
    with pytest.raises(ValueError, match="unreviewed missing file"):
        archive_package(package, tmp_path / "bad.zip")
