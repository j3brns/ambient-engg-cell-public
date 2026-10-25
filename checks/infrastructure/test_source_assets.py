"""Exercise the real CDK AssetStaging hash and packaged contents offline."""

from pathlib import Path

import aws_cdk as cdk

from infrastructure.assets import lambda_source_code
from infrastructure.paths import SOURCE_ROOT


def stage(source: Path, output: Path):
    app = cdk.App(outdir=str(output))
    stack = cdk.Stack(
        app, "AssetContract", env=cdk.Environment(account="111111111111", region="us-east-1")
    )
    configuration = lambda_source_code(source).bind(stack)
    staged = [node for node in stack.node.find_all() if isinstance(node, cdk.AssetStaging)]
    assert len(staged) == 1
    app.synth()
    return configuration.s3_location.object_key, Path(staged[0].absolute_staged_path)


def test_generated_files_do_not_change_staged_hash_or_hide_sources(tmp_path):
    source = tmp_path / "source"
    expected = {}
    # Copy the maintained Python tree, including every qualified handler and
    # domain module, rather than testing only a toy top-level package.
    for path in SOURCE_ROOT.rglob("*.py"):
        relative = path.relative_to(SOURCE_ROOT)
        if "__pycache__" in relative.parts or any(p.endswith(".egg-info") for p in relative.parts):
            continue
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        expected[relative.as_posix()] = path.read_bytes()
    # Non-Python package data must remain deployable as well.
    package_data = source / "ambient_cell" / "domain" / "asset-contract.json"
    package_data.parent.mkdir(parents=True, exist_ok=True)
    package_data.write_bytes(b'{"retained": true}')
    expected[package_data.relative_to(source).as_posix()] = package_data.read_bytes()
    assert expected
    clean_hash, clean_stage = stage(source, tmp_path / "clean")
    assert {
        p.relative_to(clean_stage).as_posix(): p.read_bytes()
        for p in clean_stage.rglob("*")
        if p.is_file()
    } == expected

    for directory in [source, source / "ambient_cell", source / "ambient_cell" / "platform"]:
        (directory / "__pycache__").mkdir(exist_ok=True)
        (directory / "__pycache__" / "handler.cpython-311.pyc").write_bytes(b"cache")
        (directory / "orphan.pyc").write_bytes(b"bytecode")
        (directory / "orphan.pyo").write_bytes(b"optimized bytecode")
        metadata = directory / "ambient_cell.egg-info"
        metadata.mkdir()
        (metadata / "PKG-INFO").write_text("generated packaging metadata")
    dirty_hash, dirty_stage = stage(source, tmp_path / "dirty")
    assert dirty_hash == clean_hash
    assert {
        p.relative_to(dirty_stage).as_posix(): p.read_bytes()
        for p in dirty_stage.rglob("*")
        if p.is_file()
    } == expected

    # Real source changes must still affect the content-addressed Lambda asset.
    changed = source / next(iter(expected))
    changed.write_bytes(changed.read_bytes() + b"\n# changed source\n")
    changed_hash, _ = stage(source, tmp_path / "changed")
    assert changed_hash != clean_hash
