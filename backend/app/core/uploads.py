"""Streaming multipart upload to a temporary file with a hard size cap (Phase 6 AC6.1).

Starlette's form parser spools a whole upload before the handler runs and has no size cap for
files, so the import endpoint reads the raw request stream itself: the `file` part is written
chunk by chunk to a temporary file the caller owns (and deletes), and the request is cut off
with `413 import_too_large` as soon as the part (or the body) passes the cap. Other parts are
read and discarded. The client's file name is used only for its extension and never stored or
logged.
"""

import os
import re
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect, Request

from app.api import errors

MULTIPART_OVERHEAD_BYTES = 64 * 1024
"""Allowance for boundaries, part headers and small extra fields on top of the file cap."""
FILE_FIELD = b"file"
TEMP_PREFIX = "zamor-import-"
TEMP_SUFFIX = ".upload"
TEMP_NAME_PATTERN = re.compile(r"zamor-import-[A-Za-z0-9_]{1,64}\.upload")
"""Names `new_temp_path` creates (`tempfile.mkstemp` adds 8 random `[a-z0-9_]` characters).
The stale-upload cleanup removes only names that match this in full."""


def temp_dir(directory: str | None) -> Path:
    """Where upload temp files go: `IMPORT_TMP_DIR`, or the system temporary directory."""
    return Path(directory if directory else tempfile.gettempdir())


JOB_NAME_PATTERN = re.compile(r"zamor-import-job_([0-9a-f]{32})\.upload")
"""An upload renamed for its import job once the job row exists (`job_temp_path`): the
stale-upload cleanup skips it while that job is still `processing`."""


def job_temp_path(path: Path, job_hex: str) -> Path:
    """Rename the upload at `path` to its job's name in the same directory; returns the new path
    (or `path` itself when the rename fails: the age rule then applies as before)."""
    target = path.with_name(f"{TEMP_PREFIX}job_{job_hex}{TEMP_SUFFIX}")
    try:
        os.replace(path, target)
    except OSError:
        return path
    return target


def new_temp_path(directory: str | None) -> Path:
    """A fresh, empty temporary file (mode 0600) the caller must delete."""
    fd, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=directory)
    os.close(fd)
    return Path(name)


def remove_stale_temp_files(
    directory: Path,
    *,
    now_timestamp: float,
    max_age_seconds: float,
    dry_run: bool = False,
    keep_jobs: frozenset[str] = frozenset(),
) -> int:
    """Delete upload temp files left behind (a crashed or killed worker) in `directory`: regular
    files directly inside it whose whole name matches `TEMP_NAME_PATTERN` and whose mtime is
    more than `max_age_seconds` before `now_timestamp`. Never follows a symlink (a link is
    neither counted nor removed, nor is its target), never descends into a subdirectory and
    never touches any other name. A missing directory is 0. Returns the number removed (with
    `dry_run`, the number that would be); a file that vanishes meanwhile is not counted. A
    job's upload (`JOB_NAME_PATTERN`) whose job id (hex) is in `keep_jobs` (jobs still
    `processing`) is never removed, whatever its age (L6 decision f)."""
    try:
        entries = list(os.scandir(directory))
    except FileNotFoundError:
        return 0
    removed = 0
    for entry in entries:
        if TEMP_NAME_PATTERN.fullmatch(entry.name) is None:
            continue
        job = JOB_NAME_PATTERN.fullmatch(entry.name)
        if job is not None and job.group(1) in keep_jobs:
            continue
        try:
            info = entry.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode):
            continue  # a symlink, directory, fifo, ... with our name: leave it alone
        if now_timestamp - info.st_mtime <= max_age_seconds:
            continue
        if dry_run:
            removed += 1
            continue
        try:
            # The name has no separator (pattern), so this path stays inside `directory`; and
            # if the entry was swapped for a symlink since the check, unlink removes only the
            # link, never its target.
            os.unlink(os.path.join(directory, entry.name))
        except FileNotFoundError:
            continue
        removed += 1
    return removed


def remove_quietly(path: Path) -> None:
    path.unlink(missing_ok=True)


@dataclass
class _PartState:
    out: IO[bytes]
    max_bytes: int
    header_field: bytearray = field(default_factory=bytearray)
    header_value: bytearray = field(default_factory=bytearray)
    headers: dict[bytes, bytes] = field(default_factory=dict)
    in_file: bool = False
    file_seen: bool = False
    written: int = 0
    too_large: bool = False
    extension: str | None = None

    def on_part_begin(self) -> None:
        self.headers = {}

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self.header_field += data[start:end]

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self.header_value += data[start:end]

    def on_header_end(self) -> None:
        self.headers[bytes(self.header_field).lower()] = bytes(self.header_value)
        self.header_field.clear()
        self.header_value.clear()

    def on_headers_finished(self) -> None:
        disposition = self.headers.get(b"content-disposition", b"")
        _, params = parse_options_header(disposition)
        if params.get(b"name") == FILE_FIELD and not self.file_seen:
            self.in_file = True
            filename = params.get(b"filename", b"").decode("utf-8", "replace")
            self.extension = Path(filename).suffix.lower() or None

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if not self.in_file or self.too_large:
            return
        self.written += end - start
        if self.written > self.max_bytes:
            self.too_large = True
            return
        self.out.write(data[start:end])

    def on_part_end(self) -> None:
        if self.in_file:
            self.in_file = False
            self.file_seen = True


async def receive_file(request: Request, dest: Path, max_bytes: int) -> str | None:
    """Stream the multipart `file` part of `request` into `dest`; return the lowercased
    extension of the client's file name (None when it has none).

    `415 unsupported_import_file` when the body is not multipart; `413 import_too_large` when
    the declared length, the body or the file part passes the cap; `422 invalid_import` for a
    malformed body or no `file` part."""
    content_type, params = parse_options_header(request.headers.get("content-type", ""))
    boundary = params.get(b"boundary")
    if content_type != b"multipart/form-data" or not boundary:
        raise errors.unsupported_import_file()
    body_cap = max_bytes + MULTIPART_OVERHEAD_BYTES
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > body_cap:
        raise errors.import_too_large(max_bytes)

    with dest.open("wb") as out:
        state = _PartState(out=out, max_bytes=max_bytes)
        parser = MultipartParser(
            boundary,
            {
                "on_part_begin": state.on_part_begin,
                "on_header_field": state.on_header_field,
                "on_header_value": state.on_header_value,
                "on_header_end": state.on_header_end,
                "on_headers_finished": state.on_headers_finished,
                "on_part_data": state.on_part_data,
                "on_part_end": state.on_part_end,
            },
        )
        received = 0
        try:
            async for chunk in request.stream():
                received += len(chunk)
                if received > body_cap:
                    raise errors.import_too_large(max_bytes)
                parser.write(chunk)
                if state.too_large:
                    raise errors.import_too_large(max_bytes)
            parser.finalize()
        except (MultipartParseError, ClientDisconnect) as exc:
            raise errors.invalid_import() from exc
    if not state.file_seen:
        raise errors.invalid_import()
    return state.extension
