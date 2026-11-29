"""Stage an explicit publication set; verify the generated static site."""

from __future__ import annotations

import argparse
import os
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "publication-docs"
SITE = ROOT / "site"
REPO = "https://github.com/j3brns/ambient-engg-cell-public/blob/main/"
PAGES = (
    "docs/BRIEF.md",
    "docs/DESIGN.md",
    "docs/GITLAB.md",
    "docs/DEVELOPMENT.md",
    "docs/RUNBOOK.md",
    "docs/CODING_STANDARDS.md",
    "docs/QUALITY.md",
    "docs/WORK_PACKAGES.md",
    "docs/ambient-engineering-blueprint-rc-3-1a.html",
)
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)([^)]*)\)")


def publication_files() -> dict[Path, Path]:
    """Keep canonical files at their repository-relative location in the stage."""
    files = {ROOT / name: Path(name) for name in PAGES}
    for folder in ("docs/adr", "docs/img", "knowledge"):
        for source in (ROOT / folder).rglob("*"):
            if source.is_file() and source.suffix in {".md", ".svg", ".drawio"}:
                if source.name == "log.md" or "context" in source.parts:
                    continue
                files[source] = source.relative_to(ROOT)
    files[ROOT / "docs/img/logo.svg"] = Path("assets/images/logo.svg")
    for source in (ROOT / "documentation").rglob("*"):
        if source.is_file() and "overrides" not in source.parts:
            files[source] = source.relative_to(ROOT / "documentation")
    return files


def rewrite_links(source: Path, content: str, files: dict[Path, Path]) -> str:
    """Point unpublished references at Git, without copying internal content."""

    def replace(match: re.Match[str]) -> str:
        label, target, tail = match.groups()
        url = urlsplit(target)
        if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
            return match.group(0)
        resolved = (source.parent / unquote(url.path)).resolve()
        if resolved in files:
            target_path = os.path.relpath(files[resolved], files[source].parent)
            suffix = f"#{url.fragment}" if url.fragment else ""
            return f"[{label}]({target_path}{suffix}{tail})"
        if resolved.is_relative_to(ROOT) and resolved.exists():
            suffix = f"#{url.fragment}" if url.fragment else ""
            return f"[{label}]({REPO}{resolved.relative_to(ROOT)}{suffix}{tail})"
        return match.group(0)

    return LINK.sub(replace, content)


def stage() -> None:
    files = publication_files()
    if STAGE.exists():
        shutil.rmtree(STAGE)
    for source, relative in files.items():
        target = STAGE / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix == ".md":
            target.write_text(rewrite_links(source, source.read_text(), files))
        else:
            shutil.copyfile(source, target)
    print(f"Staged {len(files)} selected publication files in {STAGE.name}")


class PageLinks(HTMLParser):
    """Collect local navigable links and media without inspecting embedded data."""

    def __init__(self) -> None:
        super().__init__()
        self.targets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        attribute = "href" if tag == "a" else "src"
        if tag in {"a", "img", "script"} and data.get(attribute):
            self.targets.append(str(data[attribute]))


def check() -> None:
    required = (
        "index.html",
        "start/index.html",
        "blueprint/index.html",
        "assets/images/ambient-cell.svg",
        "assets/images/engineering-route.svg",
        "assets/images/scene-01.webp",
        "assets/images/scene-02.webp",
        "assets/images/scene-03.webp",
        "assets/images/scene-01.mp4",
        "assets/images/scene-02.mp4",
        "assets/images/scene-03.mp4",
        "assets/images/scene-01.webm",
        "assets/images/scene-02.webm",
        "assets/images/scene-03.webm",
        "assets/javascripts/ambient.js",
        "docs/ambient-engineering-blueprint-rc-3-1a.html",
    )
    for name in required:
        path = SITE / name
        if not path.is_file() or not path.stat().st_size:
            raise SystemExit(f"Missing or empty site asset: {name}")
    forbidden = {"SESSION_HANDOVER", "SESSION_REVIEW", "IMPLEMENTATION_PLAN", "evidence"}
    errors = []
    for page in SITE.rglob("*.html"):
        if any(part.split(".")[0] in forbidden for part in page.relative_to(SITE).parts):
            errors.append(f"Internal document published: {page.relative_to(SITE)}")
        parser = PageLinks()
        parser.feed(page.read_text())
        for target in parser.targets:
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                continue
            destination = page.parent / unquote(url.path)
            if destination.is_dir():
                destination /= "index.html"
            if not destination.is_file():
                errors.append(f"Broken local link: {page.relative_to(SITE)} → {target}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(
        "Documentation site: required pages, graphics, local links and publication exclusions pass"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check an already-built site")
    args = parser.parse_args()
    check() if args.check else stage()
