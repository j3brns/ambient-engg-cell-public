#!/usr/bin/env python3
"""Validate this project's JSON-frontmatter OKF authoring profile and derive its graph.

JSON is a YAML subset. This deliberately validates the repository profile, not
all valid OKF. In particular, unresolved local links fail here although OKF
consumers must tolerate them. It does not verify factual truth or human approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

PROFILE = "ambient-cell-okf/1"
RESERVED = {"index.md", "log.md"}


def frontmatter(text: str, name: str) -> tuple[dict, str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{name}: concept requires frontmatter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError(f"{name}: unclosed frontmatter")
    try:
        metadata = json.loads("".join(lines[1:end]))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name}: profile requires JSON-object YAML frontmatter: {exc}") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"{name}: frontmatter must be an object")
    return metadata, "".join(lines[end + 1 :])


def local_target(target: str, name: str, *, bundle_root: bool = False) -> str | None:
    url = urlsplit(target)
    if url.scheme or url.netloc or not url.path:
        return None
    path = unquote(url.path)
    # OKF permits a leading slash relative to the bundle, not the host filesystem.
    if path.startswith("/"):
        path = path[1:]
        bundle_root = True
    resolved = posixpath.normpath(
        posixpath.join("" if bundle_root else posixpath.dirname(name), path)
    )
    if resolved == ".." or resolved.startswith("../") or resolved.startswith("/"):
        raise ValueError(f"{name}: path escapes knowledge bundle: {target}")
    return resolved


def markdown_links(body: str) -> list[str]:
    body = re.sub(r"```.*?```|~~~.*?~~~", "", body, flags=re.S)
    targets = re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", body)
    targets += re.findall(r"(?m)^\s{0,3}\[(?!\^)[^\]]+\]:\s*(\S+)", body)
    return [target.strip().split(' "', 1)[0].strip("<>") for target in targets]


def bundle_files(root: Path) -> dict[str, Path]:
    files = {
        p.relative_to(root).as_posix(): p
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != "graph.json"
    }
    for required in ("index.md", "log.md"):
        if required not in files:
            raise ValueError(f"Missing bundle {required}")
    return files


def validate_source_ids(sources: list, name: str) -> set[str]:
    ids = set()
    for source in sources:
        if (
            not isinstance(source, dict)
            or not isinstance(source.get("id"), str)
            or not source["id"]
        ):
            raise ValueError(f"{name}: source requires an id")
        if source["id"] in ids:
            raise ValueError(f"{name}: duplicate source id {source['id']}")
        ids.add(source["id"])
        if not isinstance(source.get("resource"), str) or not source["resource"].strip():
            raise ValueError(f"{name}: source requires a resource")
    return ids


def validate_metadata(meta: dict, body: str, name: str) -> None:
    for field in ("type", "title", "description"):
        if not isinstance(meta.get(field), str) or not meta[field].strip():
            raise ValueError(f"{name}: missing or invalid {field}")
    if meta.get("status") not in {"draft", "stable", "deprecated"}:
        raise ValueError(f"{name}: invalid lifecycle status")
    if not isinstance(meta.get("sources"), list) or not meta["sources"]:
        raise ValueError(f"{name}: profile requires nonempty sources")
    ids = validate_source_ids(meta["sources"], name)
    for label in re.findall(r"\[\^([^\]]+)\]", body):
        if label not in ids:
            raise ValueError(f"{name}: footnote {label} is not a source id")


def reserved_body(text: str, name: str) -> str:
    if not text.startswith("---"):
        return text
    meta, body = frontmatter(text, name)
    if name != "index.md" or set(meta) - {"okf_version"} or meta.get("okf_version") != "0.2":
        raise ValueError(f"{name}: reserved file has invalid frontmatter")
    return body


def load_pages(files: dict[str, Path]) -> tuple[dict, dict, dict]:
    pages, bodies, digests = {}, {}, {}
    for name, path in files.items():
        if path.suffix != ".md":
            continue
        data = path.read_bytes()
        text = data.decode("utf-8")
        digests[name] = hashlib.sha256(data).hexdigest()
        if path.name in RESERVED:
            bodies[name] = reserved_body(text, name)
        else:
            meta, bodies[name] = frontmatter(text, name)
            validate_metadata(meta, bodies[name], name)
            pages[name] = meta
    return pages, bodies, digests


def body_edges(files: dict, pages: dict, bodies: dict) -> set[tuple[str, str, str]]:
    edges = set()
    for name, body in bodies.items():
        for target in markdown_links(body):
            resolved = local_target(target, name)
            if resolved is None:
                continue
            if resolved not in files and not any(
                p.startswith(resolved.rstrip("/") + "/") for p in files
            ):
                raise ValueError(f"{name}: missing link target {target}")
            if name in pages and resolved in pages:
                edges.add((name[:-3], resolved[:-3], "link"))
    return edges


def source_edges(files: dict, pages: dict) -> tuple[set, set]:
    edges, external = set(), set()
    for name, meta in pages.items():
        for source in meta["sources"]:
            resource = source["resource"]
            resolved = local_target(resource, name)
            if resolved is None:
                if not urlsplit(resource).scheme:
                    raise ValueError(f"{name}: empty source target")
                external.add(resource)
                edges.add((name[:-3], resource, "source"))
            else:
                if resolved not in files:
                    raise ValueError(f"{name}: missing source target {resource}")
                edges.add((name[:-3], resolved[:-3] if resolved in pages else resolved, "source"))
    return edges, external


def graph_document(pages: dict, digests: dict, edges: set, external: set) -> dict:
    nodes = [
        {
            "id": name[:-3],
            "path": name,
            "type": meta["type"],
            "title": meta["title"],
            "status": meta["status"],
            "sha256": digests[name],
        }
        for name, meta in sorted(pages.items())
    ]
    node_ids = {node["id"] for node in nodes}
    for _, target, _ in edges:
        if target not in node_ids:
            nodes.append(
                {
                    "id": target,
                    "type": "External source" if target in external else "Source artefact",
                }
            )
            node_ids.add(target)
    return {
        "profile": PROFILE,
        "okf_version": "0.2",
        "pages": digests,
        "nodes": sorted(nodes, key=lambda x: x["id"]),
        "edges": [{"from": a, "to": b, "kind": c} for a, b, c in sorted(edges)],
    }


def compile_bundle(root: Path) -> dict:
    files = bundle_files(root)
    pages, bodies, digests = load_pages(files)
    edges, external = source_edges(files, pages)
    edges.update(body_edges(files, pages, bodies))
    return graph_document(pages, digests, edges, external)


def serialise(graph: dict) -> str:
    return json.dumps(graph, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def git_output(repo: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, timeout=30
    ).stdout


def stage_snapshot(root: Path, destination: Path) -> None:
    """Materialise regular staged blobs only; never follow working-tree symlinks."""
    repo = Path(git_output(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip())
    requested = root.absolute()
    try:
        prefix = requested.relative_to(repo).as_posix()
    except ValueError as exc:
        raise ValueError("Staged bundle must be inside the Git repository") from exc
    records = git_output(repo, "ls-files", "--stage", "-z", "--", prefix)
    for record in records.split(b"\0"):
        if record:
            write_stage_blob(repo, prefix, record, destination)


def write_stage_blob(repo: Path, prefix: str, record: bytes, destination: Path) -> None:
    metadata, name = record.split(b"\t", 1)
    mode, sha, stage = metadata.split()
    if stage != b"0":
        raise ValueError("Resolve knowledge merge conflicts before validating")
    if mode not in {b"100644", b"100755"}:
        raise ValueError("Staged knowledge must contain regular files, not symlinks/submodules")
    relative = PurePosixPath(name.decode()).relative_to(PurePosixPath(prefix))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Staged knowledge path escapes bundle")
    target = destination / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(git_output(repo, "cat-file", "blob", sha.decode()))


def check_graph(root: Path, *, check: bool) -> None:
    output = serialise(compile_bundle(root))
    path = root / "graph.json"
    if check:
        if not path.is_file() or path.read_text() != output:
            raise ValueError(
                "Derived graph missing or stale; run python scripts/check_knowledge.py"
            )
    else:
        path.write_text(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("knowledge"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Check working-tree graph without writing"
    )
    mode.add_argument("--staged", action="store_true", help="Check staged blobs and graph only")
    args = parser.parse_args()
    try:
        if args.staged:
            with tempfile.TemporaryDirectory(prefix="knowledge-index-") as temporary:
                snapshot = Path(temporary)
                stage_snapshot(args.root, snapshot)
                check_graph(snapshot, check=True)
        else:
            check_graph(args.root, check=args.check)
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Knowledge check failed: {exc}", file=sys.stderr)
        return 1
    print("Knowledge profile and derived graph checked; factual review remains required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
