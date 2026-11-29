"""Resumable setup/update jobs. Runtime dependencies are all in the stdlib.

``retry_delay`` is the base of the five exponential retry delays. A step is a
trusted callable; it should call its log callback regularly to observe cancel.
"""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import fnmatch
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import tarfile
import tempfile
import threading
import time
from typing import Callable
import urllib.error
import urllib.request
import zipfile

from . import drives

CHUNK_SIZE = 1024 * 1024
SPACE_MARGIN = 50 * 1024 * 1024
FAT32_LIMIT = 2**32 - 1


def _tmp_name(task_id: str) -> str:
    """File-name-safe form of a task id (":" is not allowed on Windows)."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", task_id)


@dataclass
class Task:
    id: str
    title: str
    kind: str = "file"
    url: str | None = None
    dest: str | None = None
    size: int | None = None
    sha256: str | None = None
    md5: str | None = None
    version: str | None = None
    pick: str | None = None
    # Archive members to leave out (fnmatch globs on the member path), e.g. "*/share/terminfo/*":
    # Linux Python ships names that differ only in case, which NTFS/exFAT/APFS can't hold side by side.
    exclude: list[str] = field(default_factory=list)
    # Optional allowlist of archive member paths; parent folders are created during extraction.
    include: list[str] = field(default_factory=list)
    replaces: list[str] = field(default_factory=list)
    run: Callable[[Callable[[str], None]], None] | None = None
    after: list[str] = field(default_factory=list)


class _Cancelled(Exception):
    pass


def _relative(value: str) -> Path:
    # Check Windows spellings even when running on POSIX (and vice versa).
    if (not value or "\\" in value or ":" in value or "\x00" in value
            or PureWindowsPath(value).drive or PurePosixPath(value).is_absolute()
            or any(part in {"", ".", ".."} for part in value.split("/"))):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return Path(value)


class Engine:
    def __init__(self, root: Path, workers: int = 2, *, retry_delay: float = 1.0):
        if workers < 1 or retry_delay < 0:
            raise ValueError("workers must be positive and retry_delay nonnegative")
        self.root = Path(root).resolve()
        self.workers = workers
        self.retry_delay = retry_delay
        self.request_timeout = 5.0
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = "idle"
        self._started = None
        self._tasks: list[Task] = []
        self._rows: list[dict] = []
        self._samples: dict[int, deque] = {}
        self._job_samples: deque = deque()
        # Checksums computed while downloading: {index: {"sha", "md5", "upto"}}. Re-reading a 20 GB file from
        # a USB stick just to hash it took minutes at "100 %" and looked frozen.
        self._hashes: dict[int, dict] = {}
        self._transferred: dict[int, int] = {}
        self._manifest: dict = {}
        self._fat32 = False
        # A saved running job was interrupted; it cannot still be running here.
        try:
            saved = json.loads(self._path(".setup/progress.json").read_text("utf-8"))
            if saved["kit"] == str(self.root):
                self._state = saved["state"]
                self._started = saved["started"]
                self._rows = saved["tasks"]
                if self._state not in {"idle", "running", "done", "error", "cancelled"}:
                    raise ValueError("Invalid saved job state")
                fields = {"id", "title", "state", "bytes", "total", "speed_bps", "error"}
                if not isinstance(self._rows, list) or not all(
                    isinstance(row, dict) and fields <= row.keys()
                    and isinstance(row["bytes"], int)
                    and (row["total"] is None or isinstance(row["total"], int))
                    for row in self._rows
                ):
                    raise ValueError("Invalid saved progress")
                for row in self._rows:
                    row["speed_bps"] = 0
                    if row["state"] in {"downloading", "verifying", "extracting", "building"}:
                        row["state"] = "queued"
                if self._state == "running":
                    self._state = "cancelled"
        except (OSError, ValueError, KeyError, TypeError):
            self._state, self._started, self._rows = "idle", None, []

    def _path(self, relative: str) -> Path:
        path = self.root / _relative(relative)
        cursor = self.root
        for part in path.relative_to(self.root).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError(f"Symlink in kit path: {relative}")
        if not path.resolve().is_relative_to(self.root):
            raise ValueError(f"Path escapes kit root: {relative}")
        return path

    def _check_cancel(self):
        if self._cancel.is_set():
            raise _Cancelled()

    def start(self, tasks: list[Task]) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Download engine is already running")
            if len({task.id for task in tasks}) != len(tasks):
                raise ValueError("Task ids must be unique")
            self._tasks = list(tasks)
            self._rows = [dict(id=t.id, title=t.title, state="queued", bytes=0,
                               total=None if t.kind == "step" else (t.size or 0),
                               speed_bps=0, error=None, message=None) for t in tasks]
            self._samples, self._transferred = {}, {}
            self._job_samples = deque()
            self._started = time.time()
            self._state = "running"
            self._cancel.clear()
            self._thread = threading.Thread(target=self._work, name="setup", daemon=True)
            self._thread.start()
        self.log(f"Job started: {len(tasks)} tasks")

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout=None) -> bool:
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def _speed(self, index: int, now: float) -> float:
        samples = self._samples.get(index)
        if not samples or self._rows[index]["state"] != "downloading":
            return 0
        while len(samples) > 1 and samples[1][0] <= now - 5:
            samples.popleft()
        elapsed = now - max(samples[0][0], now - 5)
        return max(0, (self._transferred[index] - samples[0][1]) / elapsed) if elapsed > 0 else 0

    ETA_WINDOW = 120.0   # seconds of history behind the time estimate

    def _average_speed(self, now: float) -> float:
        """Bytes/s over the last ETA_WINDOW seconds of the whole job. The 5 s per-file speed jumps with every
        mirror hiccup; a 2-minute average gives an estimate that only moves when the real pace changes."""
        transferred = sum(self._transferred.values())
        samples = self._job_samples
        if not samples or samples[-1][0] < now - 0.5:
            samples.append((now, transferred))
        while len(samples) > 2 and samples[1][0] <= now - self.ETA_WINDOW:
            samples.popleft()
        t0, b0 = samples[0]
        return (transferred - b0) / (now - t0) if now - t0 >= 10 else 0.0

    def snapshot(self) -> dict:
        with self._lock:
            now = time.monotonic()
            rows = [dict(row, speed_bps=self._speed(i, now)) for i, row in enumerate(self._rows)]
            downloads = [row for row in rows if row["total"] is not None]
            size = sum(row["bytes"] for row in downloads)
            total = sum(row["total"] for row in downloads)
            speed = sum(row["speed_bps"] for row in downloads)
            pace = self._average_speed(now) or speed
            eta = ((max(0, total - size) / pace)
                   if pace > 0 and self._state == "running" and all(row["total"] for row in downloads) else None)
            return dict(state=self._state, kit=str(self.root), bytes=size, total=total,
                        speed_bps=speed, eta_s=eta, started=self._started, tasks=rows)

    def _update(self, index: int, **values):
        with self._lock:
            self._rows[index].update(values)
        if values.get("state") == "error" and values.get("error"):
            self.log(f"[{self._rows[index]['id']}] ERROR {values['error']}")

    def log(self, line: str) -> None:
        """Append to <kit>/.setup/setup.log – what diagnostics and helpers (people or AI agents) read."""
        try:
            path = self._path(".setup/setup.log")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > 2_000_000:      # keep it small: start over at 2 MB
                os.replace(path, path.with_suffix(".log.1"))
            with path.open("a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line.replace("\n", " ") + "\n")
        except (OSError, ValueError):   # ValueError: _path refused an unsafe (symlinked) location
            pass

    def _atomic_json(self, relative: str, value):
        target = self._path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=target.parent, prefix=".download-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self._path(relative))
        finally:
            Path(name).unlink(missing_ok=True)

    def _persist(self):
        self._atomic_json(".setup/progress.json", self.snapshot())

    def _detect_fat32(self) -> bool:
        try:
            matches = [d for d in drives.list_drives()
                       if self.root.is_relative_to(Path(d["mount"]).resolve())]
            return bool(max(matches, key=lambda d: len(Path(d["mount"]).parts))["fat32"]) if matches else False
        except Exception:
            # Discovery tools may be unavailable. Space checks still work.
            return False

    def _validate(self, task: Task):
        # Ids are labels ("engine:macos-arm64"); file names use _tmp_name(), safe on Windows too.
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", task.id):
            raise ValueError("Unsafe task id")
        if task.kind not in {"file", "archive", "step"}:
            raise ValueError(f"Unknown task kind: {task.kind}")
        if task.size is not None and task.size < 0:
            raise ValueError("Negative task size")
        if task.dest is not None:
            self._path(task.dest)
            if _relative(task.dest).parts[0] == ".setup":
                raise ValueError("Destination uses reserved .setup directory")
        if task.kind != "step" and (not task.dest or not task.url):
            raise ValueError("Download requires url and dest")
        if task.kind == "step" and not callable(task.run):
            raise ValueError("Step requires run(log)")
        if task.pick is not None:
            _relative(task.pick)   # a file name, or a relative path like "bin/python3" (no "..", not absolute)
        for pattern in task.replaces:
            _relative(pattern)

    def _work(self):
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            self._path(".setup/tmp").mkdir(parents=True, exist_ok=True)
            try:
                self._manifest = json.loads(self._path(".setup/manifest.json").read_text("utf-8"))
                if not isinstance(self._manifest, dict):
                    self._manifest = {}
            except (OSError, ValueError):
                self._manifest = {}
            self._persist()
            self._fat32 = self._detect_fat32()
            for i, task in enumerate(self._tasks):
                try:
                    self._validate(task)
                except Exception as exc:
                    self._update(i, state="error", error=str(exc))
            self._schedule()
        except Exception as exc:
            for i, row in enumerate(self._rows):
                if row["state"] not in {"done", "skipped", "error"}:
                    self._update(i, state="error", error=str(exc))
            with self._lock:
                self._state = "error"
        else:
            with self._lock:
                self._state = ("cancelled" if self._cancel.is_set() else
                               "error" if any(r["state"] == "error" for r in self._rows) else "done")
        finally:
            self.log(f"Job finished: {self._state}")
            try:
                self._persist()
            except (OSError, ValueError) as exc:
                with self._lock:
                    self._state = "error"
                    for row in self._rows:
                        if row["state"] not in {"error", "skipped"}:
                            row.update(state="error", error=f"Cannot save progress: {exc}")

    def _schedule(self):
        ids = {task.id: i for i, task in enumerate(self._tasks)}
        pending = {i for i, row in enumerate(self._rows) if row["state"] == "queued"}
        active = {}
        last_save = time.monotonic()
        # Steps have a separate single lane, so a build does not occupy a
        # download slot. The first pending step gates subsequent steps.
        with ThreadPoolExecutor(max_workers=self.workers) as downloads, ThreadPoolExecutor(max_workers=1) as steps:
            while pending or active:
                for future in list(active):
                    if future.done():
                        future.result()
                        del active[future]
                if self._cancel.is_set():
                    if not active:
                        break
                else:
                    pending_count = len(pending)
                    step_busy = any(self._tasks[i].kind == "step" for i in active.values())
                    download_count = sum(self._tasks[i].kind != "step" for i in active.values())
                    # Steps (one at a time, any that is ready, in list order) before downloads; downloads
                    # smallest first, so maps/apps/Python/AI land early and the builds can run while the big
                    # Wikipedia file is still coming.
                    def order(i):
                        t = self._tasks[i]
                        return (0, i) if t.kind == "step" else (1, t.size or 0, i)
                    for i in sorted(pending, key=order):
                        task = self._tasks[i]
                        failed = next((dep for dep in task.after
                                       if dep in ids and self._rows[ids[dep]]["state"] == "error"), None)
                        missing = next((dep for dep in task.after if dep not in ids), None)
                        if failed is not None or missing is not None:
                            error = f"skipped: {failed} failed" if failed is not None else f"Unknown dependency: {missing}"
                            self._update(i, state="error", error=error)
                            pending.remove(i)
                            continue
                        if not all(self._rows[ids[dep]]["state"] in {"done", "skipped"} for dep in task.after):
                            continue
                        if task.kind == "step":
                            if step_busy:
                                continue
                            pool, step_busy = steps, True
                        else:
                            if download_count >= self.workers:
                                continue
                            pool = downloads
                            download_count += 1
                        active[pool.submit(self._execute, i)] = i
                        pending.remove(i)
                    if pending and not active and len(pending) == pending_count:
                        for i in pending:
                            self._update(i, state="error", error="Unresolvable dependencies or step order")
                        pending.clear()
                if time.monotonic() - last_save >= 2:
                    self._persist()
                    last_save = time.monotonic()
                # Event.wait makes backoff and scheduling immediately cancellable.
                if self._cancel.is_set():
                    time.sleep(0.01)
                else:
                    self._cancel.wait(0.01)

    def _execute(self, index: int):
        task = self._tasks[index]
        try:
            self._check_cancel()
            dest = self._path(task.dest) if task.dest is not None else None
            record = self._manifest.get(task.id, {})
            if (task.version is not None and dest is not None and dest.exists()
                    and isinstance(record, dict) and record.get("version") == task.version
                    and record.get("dest") == task.dest):
                size = task.size if task.size is not None else (record.get("size") or 0)
                self._update(index, state="skipped", bytes=size if task.kind != "step" else 0)
                if task.kind != "step":
                    self._update(index, total=size)
                return
            size, digest = None, None
            if task.kind == "step":
                self._update(index, state="building")

                def log(message: str):
                    self._check_cancel()
                    self._update(index, message=str(message)[:300])   # shown under the task on the page
                    self.log(f"[{task.id}] {message}")

                task.run(log)
                self._check_cancel()
                if dest is not None and dest.is_file():
                    size = dest.stat().st_size
            else:
                relative = f".setup/tmp/{_tmp_name(task.id)}.part" if task.kind == "archive" else task.dest + ".part"
                part = self._path(relative)
                part.parent.mkdir(parents=True, exist_ok=True)
                if part.exists() and (not part.is_file() or part.stat().st_nlink > 1):
                    raise ValueError("Partial download must be a regular, unshared file")
                self._download(index, relative)
                size, digest = self._verify(index, part)
                self._check_cancel()
                if task.kind == "archive":
                    self._install_archive(index, part)
                    self._path(relative).unlink()
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(self._path(relative), self._path(task.dest))
            self._cleanup_replaced(task)
            with self._lock:
                self._manifest[task.id] = dict(version=task.version, dest=task.dest,
                                              size=size, sha256=digest, done_at=time.time())
                self._atomic_json(".setup/manifest.json", self._manifest)
            self._update(index, state="done")
        except _Cancelled:
            self._update(index, state="queued")
        except Exception as exc:
            self._update(index, state="error", error=str(exc))

    def _check_space(self, total: int | None, offset: int):
        if self._fat32 and total is not None and total > FAT32_LIMIT:
            raise ValueError("FAT32 can't hold files over 4 GB – reformat as exFAT")
        remaining = max(0, (total or 0) - offset)
        try:
            free = shutil.disk_usage(self.root).free
        except OSError:
            if not hasattr(os, "statvfs"):
                raise
            usage = os.statvfs(self.root)
            free = usage.f_bavail * usage.f_frsize
        if free < remaining + SPACE_MARGIN:
            raise ValueError(f"Not enough free space: need {remaining + SPACE_MARGIN} bytes, have {free}")

    def _download(self, index: int, relative: str):
        task = self._tasks[index]
        with self._lock:
            self._samples[index] = deque([(time.monotonic(), 0)])
            self._transferred[index] = 0
        total = task.size
        # Retries only count when an attempt made no progress: a slow mirror that stalls every few hundred MB
        # (kernel.org → Brazil, Linux Mint ISO) must keep resuming, while a dead link still fails after
        # one attempt plus five retries (1, 2, 4, 8, 16 × retry_delay).
        failures = 0
        while True:
            received = 0
            self._check_cancel()
            part = self._path(relative)
            offset = part.stat().st_size if part.exists() else 0
            self._update(index, state="downloading", bytes=offset)
            self._check_space(total, offset)
            request = urllib.request.Request(task.url, headers={"Range": f"bytes={offset}-"} if offset else {})
            try:
                try:
                    response = urllib.request.urlopen(request, timeout=self.request_timeout)
                except urllib.error.HTTPError as exc:
                    with exc:
                        match = re.fullmatch(r"bytes \*/(\d+)", exc.headers.get("Content-Range", ""))
                        complete = int(match[1]) if match else total
                        if exc.code == 416 and part.exists() and complete is not None and offset == complete:
                            self._update(index, total=complete)
                            return
                    raise
                with response:
                    if response.status == 206:
                        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                        if not match or int(match[1]) != offset or not offset <= int(match[2]) < int(match[3]):
                            raise ValueError("Invalid HTTP Content-Range")
                        total = int(match[3])
                        length = int(match[2]) - offset + 1
                    elif response.status == 200:
                        offset = 0
                        length_header = response.headers.get("Content-Length")
                        length = int(length_header) if length_header is not None else None
                        total = length if length is not None else task.size
                    else:
                        raise ValueError(f"Unexpected HTTP status: {response.status}")
                    self._update(index, bytes=offset, total=total or 0)
                    h = self._hashes.get(index)
                    if h is None or h["upto"] != offset:
                        h = self._hashes[index] = self._new_hash(task)
                        if offset:   # resuming: hash the part we already have, once
                            self._hash_file(index, self._path(relative), h, offset, "resume")
                    with self._path(relative).open("ab" if offset else "wb") as stream:
                        self._check_space(total, offset)
                        received = 0
                        while True:
                            self._check_cancel()
                            block = response.read(CHUNK_SIZE)
                            if not block:
                                break
                            self._check_cancel()
                            if total is None:
                                self._check_space(offset + received + len(block), offset + received)
                            stream.write(block)
                            received += len(block)
                            h["sha"].update(block)
                            if h["md5"] is not None:
                                h["md5"].update(block)
                            h["upto"] += len(block)
                            if self._fat32 and offset + received > FAT32_LIMIT:
                                raise ValueError("FAT32 can't hold files over 4 GB – reformat as exFAT")
                            with self._lock:
                                self._rows[index]["bytes"] = offset + received
                                self._transferred[index] += len(block)
                                self._samples[index].append((time.monotonic(), self._transferred[index]))
                        if ((length is not None and received != length)
                                or (total is not None and offset + received != total)):
                            raise http.client.IncompleteRead(b"", max(0, (total or 0) - offset - received))
                self._update(index, total=offset + received)
                return
            except (OSError, urllib.error.URLError, http.client.HTTPException):
                failures = 0 if received > 0 else failures + 1
                if failures > 5:
                    raise
                if self._cancel.wait(self.retry_delay * 2**max(0, failures - 1)):
                    raise _Cancelled()

    @staticmethod
    def _new_hash(task) -> dict:
        return {"sha": hashlib.sha256(), "md5": hashlib.md5() if task.md5 else None, "upto": 0}

    def _hash_file(self, index: int, path: Path, h: dict, limit: int | None, why: str) -> None:
        """Hash `path` (up to `limit` bytes) into `h`, showing "Checking… n %" under the task."""
        size = path.stat().st_size if limit is None else limit
        label = "Checking the partial download" if why == "resume" else "Checking the file"
        last = -1
        with path.open("rb") as stream:
            while h["upto"] < size:
                block = stream.read(min(CHUNK_SIZE, size - h["upto"]))
                if not block:
                    break
                self._check_cancel()
                h["sha"].update(block)
                if h["md5"] is not None:
                    h["md5"].update(block)
                h["upto"] += len(block)
                pct = int(h["upto"] * 100 / size) if size else 100
                if pct != last:
                    last = pct
                    self._update(index, message=f"{label}… {pct} %")

    def _verify(self, index: int, part: Path) -> tuple[int, str]:
        self._update(index, state="verifying", message=None)
        task = self._tasks[index]
        h = self._hashes.pop(index, None)
        size = part.stat().st_size
        if h is None or h["upto"] != size:     # not hashed while downloading → read it back once
            h = self._new_hash(task)
            self._hash_file(index, part, h, None, "verify")
        sha, md5 = h["sha"], h["md5"]
        self._update(index, message=None)
        if ((task.sha256 and sha.hexdigest() != task.sha256.lower())
                or (task.md5 and md5.hexdigest() != task.md5.lower())):
            part.unlink()
            self._update(index, bytes=0)
            raise ValueError("Checksum mismatch")
        return size, sha.hexdigest()

    def _remove(self, relative: str):
        path = self._path(relative)
        if path.is_dir():
            shutil.rmtree(path)  # rmtree unlinks contained symlinks; it never follows them.
        else:
            path.unlink(missing_ok=True)

    def _archive_path(self, base: Path, name: str) -> Path:
        relative = _relative(name.rstrip("/"))
        path = base / relative
        if not path.resolve().is_relative_to(base):
            raise ValueError(f"Archive path escapes extraction directory: {name}")
        return path

    def _link_target(self, base: Path, path: Path, name: str, hard=False) -> Path:
        if (not name or "\\" in name or PureWindowsPath(name).drive
                or PurePosixPath(name).is_absolute()):
            raise ValueError("Unsafe archive link")
        target = ((base if hard else path.parent) / name).resolve()
        if not target.is_relative_to(base) or target == base:
            raise ValueError("Archive link escapes extraction directory")
        return target

    def _materialize_links(self, base: Path, links: dict[Path, Path]):
        # Do not create symlinks even temporarily: the staging area is on exFAT.
        # Resolving iteratively also detects dangling links and link cycles.
        pending = dict(links)
        while pending:
            progress = False
            for path, target in list(pending.items()):
                self._check_cancel()
                if any(target == link or link in target.parents or target in link.parents for link in pending):
                    continue
                if not target.exists():
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists():
                    raise ValueError("Conflicting archive link")
                if target.is_dir():
                    shutil.copytree(target, path, symlinks=False)
                else:
                    shutil.copy2(target, path)
                del pending[path]
                progress = True
            if not progress:
                raise ValueError("Dangling or cyclic archive link")

    def _extract(self, part: Path, base: Path, exclude: list[str] | None = None,
                 include: list[str] | None = None):
        links = {}
        entries = set()
        if zipfile.is_zipfile(part):
            with zipfile.ZipFile(part) as archive:
                for member in archive.infolist():
                    self._check_cancel()
                    name = member.filename
                    while name.startswith("./"):
                        name = name[2:]
                    if name.rstrip("/") in {"", "."} and member.is_dir():
                        continue
                    if exclude and any(fnmatch.fnmatch(name, g) for g in exclude):
                        continue
                    if include and not any(fnmatch.fnmatch(name, g) for g in include):
                        continue
                    path = self._archive_path(base, name)
                    if path in entries and not member.is_dir():
                        raise ValueError("Duplicate archive entry")
                    entries.add(path)
                    mode = member.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        links[path] = self._link_target(base, path, archive.read(member).decode("utf-8"))
                    elif member.is_dir():
                        path.mkdir(parents=True, exist_ok=True)
                    else:
                        if stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
                            raise ValueError("Unsupported zip entry")
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(member) as source, path.open("wb") as target:
                            while block := source.read(CHUNK_SIZE):
                                self._check_cancel()
                                target.write(block)
                        path.chmod((mode & 0o777) or 0o644)
        else:
            with tarfile.open(part, "r:*") as archive:
                members = archive.getmembers()
                regular = []
                for member in members:
                    # A root './' entry is common in release tarballs.
                    name = member.name
                    while name.startswith("./"):
                        name = name[2:]
                    if name.rstrip("/") in {"", "."} and member.isdir():
                        continue
                    if exclude and any(fnmatch.fnmatch(name, g) for g in exclude):
                        continue
                    if include and not any(fnmatch.fnmatch(name, g) for g in include):
                        continue
                    path = self._archive_path(base, name)
                    if path in entries and not member.isdir():
                        raise ValueError("Duplicate archive entry")
                    entries.add(path)
                    tarfile.data_filter(member, str(base))
                    if member.issym() or member.islnk():
                        links[path] = self._link_target(base, path, member.linkname, member.islnk())
                    elif member.isfile() or member.isdir():
                        regular.append(member)
                    else:
                        raise ValueError("Unsupported tar entry")

                def safe_members():
                    for member in regular:
                        self._check_cancel()
                        yield member

                archive.extractall(base, members=safe_members(), filter="data")
                for member in regular:
                    if member.isfile() and member.mode & 0o111:
                        # The data filter can clear group/other execute bits
                        # when the owner execute bit was absent.
                        name = member.name
                        while name.startswith("./"):
                            name = name[2:]
                        path = self._archive_path(base, name)
                        path.chmod(path.stat().st_mode | 0o111)
        if any(link in entry.parents for link in links for entry in entries):
            raise ValueError("Archive entry nested under a link")
        self._materialize_links(base, links)

    def _install_archive(self, index: int, part: Path):
        task = self._tasks[index]
        self._update(index, state="extracting")
        temporary = f".setup/tmp/{_tmp_name(task.id)}"
        new, old = task.dest + ".new", task.dest + ".old"
        self._remove(temporary)
        self._remove(new)
        base = self._path(temporary)
        base.mkdir(parents=True)
        try:
            self._extract(part, base, task.exclude, task.include)
            source = base
            if task.pick:
                # "kiwix-serve" → the folder holding that file; "bin/python3" → the folder holding bin/.
                want = PurePosixPath(task.pick).parts
                names = {want[-1], want[-1] + ".exe"}
                # Shallowest match wins: Windows Python also ships Lib/venv/scripts/nt/python.exe.
                candidates = sorted((p for p in base.rglob("*") if p.is_file() and p.name in names
                                     and p.parent.parts[len(p.parent.parts) - (len(want) - 1):] == want[:-1]),
                                    key=lambda p: (len(p.parts), str(p)))
                if not candidates:
                    raise ValueError(f"Archive does not contain {task.pick}")
                source = candidates[0].parents[len(want) - 1]
            self._check_cancel()

            def copy(source_file, target_file):
                self._check_cancel()
                return shutil.copy2(source_file, target_file)

            shutil.copytree(source, self._path(new), symlinks=False, copy_function=copy)
            for path in self._path(new).rglob("*"):
                self._check_cancel()
                if path.is_file() and (path.stat().st_mode & 0o111
                                       or (task.pick and path.name in {PurePosixPath(task.pick).name,
                                                                       PurePosixPath(task.pick).name + ".exe"})
                                       or path.name.endswith((".so", ".dylib"))):
                    path.chmod(path.stat().st_mode | 0o111)
            self._check_cancel()
            self._remove(old)
            had_old = self._path(task.dest).exists()
            if had_old:
                os.replace(self._path(task.dest), self._path(old))
            try:
                os.replace(self._path(new), self._path(task.dest))
            except BaseException:
                if had_old:
                    os.replace(self._path(old), self._path(task.dest))
                raise
            self._remove(old)
        finally:
            self._remove(temporary)
            self._remove(new)

    def _glob(self, directory: Path, parts: tuple[str, ...]):
        """Expand root-relative globs without even traversing directory links."""
        if not parts:
            yield directory
            return
        head, tail = parts[0], parts[1:]
        if head == "**":
            yield from self._glob(directory, tail)
        try:
            entries = os.scandir(directory)
        except FileNotFoundError:
            return  # Another successful task may already have removed it.
        with entries:
            for entry in entries:
                if entry.is_symlink():
                    continue
                path = Path(entry.path)
                if head == "**":
                    if entry.is_dir(follow_symlinks=False):
                        yield from self._glob(path, parts)
                    elif not tail:
                        yield path
                elif fnmatch.fnmatchcase(entry.name, head):
                    if not tail:
                        yield path
                    elif entry.is_dir(follow_symlinks=False):
                        yield from self._glob(path, tail)

    def _cleanup_replaced(self, task: Task):
        dest = self._path(task.dest) if task.dest else None
        setup = self.root / ".setup"
        for pattern in task.replaces:
            # Materialize before deleting: a parent match may contain later
            # matches, and an open scandir handle can prevent Windows renames.
            matches = list(self._glob(self.root, _relative(pattern).parts))
            for match in matches:
                try:
                    path = self._path(match.relative_to(self.root).as_posix())
                except ValueError:
                    continue
                if path == setup or setup in path.parents or path in setup.parents:
                    continue
                if dest and (path == dest or path in dest.parents or dest in path.parents):
                    continue
                self._remove(path.relative_to(self.root).as_posix())
