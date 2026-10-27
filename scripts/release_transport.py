"""Restore a GitLab job's release files; subsequent release validation owns authority."""

import os
import re
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "dist/operational-release/"
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024
MAX_ENTRIES = 10_000


def secure_url(url: str):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Artifact transport requires an HTTPS endpoint")
    if parsed.fragment:
        raise ValueError("Invalid artifact endpoint")
    return parsed


class ArtifactRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        before, after = secure_url(request.full_url), secure_url(new_url)
        redirected = super().redirect_request(request, fp, code, message, headers, new_url)
        if redirected is not None and (before.hostname, before.port) != (
            after.hostname,
            after.port,
        ):
            redirected.remove_header("Job-token")
        return redirected


def artifact_request(environment: dict) -> Request:
    server = environment.get("CI_SERVER_URL", "").rstrip("/")
    api = environment.get("CI_API_V4_URL", "").rstrip("/")
    secure_url(server)
    if api != server + "/api/v4":
        raise ValueError("Artifact API differs from this GitLab server")
    project = environment.get("CI_PROJECT_ID", "")
    job = environment.get("OPERATIONAL_RESUME_JOB_ID", "")
    token = environment.get("CI_JOB_TOKEN", "")
    if not all(re.fullmatch(r"[1-9][0-9]*", value) for value in (project, job)):
        raise ValueError("Numeric current-project and resume-job IDs required")
    if not token or any(character in token for character in "\r\n"):
        raise ValueError("Current GitLab job token required")
    return Request(f"{api}/projects/{project}/jobs/{job}/artifacts", headers={"JOB-TOKEN": token})


def copy_bounded(source, destination, limit: int) -> None:
    total = 0
    while chunk := source.read(min(1024 * 1024, limit - total + 1)):
        total += len(chunk)
        if total > limit:
            raise ValueError("Artifact size limit exceeded")
        destination.write(chunk)


def members(archive: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES or sum(entry.file_size for entry in entries) > MAX_EXPANDED:
        raise ValueError("Expanded artifact exceeds limits")
    selected, names = [], set()
    for entry in entries:
        name = entry.filename
        parts = name.rstrip("/").split("/")
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (
            not name
            or entry.orig_filename != name
            or "\\" in name
            or "\x00" in name
            or ":" in name
            or any(part in ("", ".", "..") for part in parts)
            or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
            or entry.flag_bits & 1
            or name in names
        ):
            raise ValueError("Unsafe artifact member")
        names.add(name)
        if not name.startswith(PREFIX) or entry.is_dir():
            continue
        relative = PurePosixPath(name[len(PREFIX) :])
        if not relative.parts:
            raise ValueError("Invalid release artifact member")
        selected.append((entry, relative))
    if not selected or not any(str(path) == "packet.json" for _, path in selected):
        raise ValueError("Release packet missing from resume artifact")
    return selected


def restore(archive_file, destination: Path) -> None:
    if destination.is_symlink() or destination.parent.is_symlink():
        raise ValueError("Release destination cannot be a symlink")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".release-restore-", dir=destination.parent
    ) as temporary:
        staged = Path(temporary) / "staged"
        staged.mkdir()
        with zipfile.ZipFile(archive_file) as archive:
            for entry, relative in members(archive):
                target = staged.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, target.open("xb") as output:
                    copy_bounded(source, output, entry.file_size)
                target.chmod(0o644)
        previous = Path(temporary) / "previous"
        if destination.exists():
            destination.rename(previous)
        try:
            staged.rename(destination)
        except OSError:
            if previous.exists():
                previous.rename(destination)
            raise


def main() -> int:
    try:
        request = artifact_request(dict(os.environ))
        with tempfile.TemporaryFile() as downloaded:
            with build_opener(ArtifactRedirect()).open(request, timeout=30) as response:
                copy_bounded(response, downloaded, MAX_ARCHIVE)
            downloaded.seek(0)
            restore(downloaded, ROOT / "dist/operational-release")
    except Exception:
        # Never emit provider bodies, signed redirect URLs, headers or tokens.
        print("Release artifact restoration failed; operation remains incomplete.", file=sys.stderr)
        return 1
    print("Release artifact restored; source and approval validation still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
