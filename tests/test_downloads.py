"""No upstream services: every HTTP request goes to this loopback fixture."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import stat
import tarfile
import threading
import time
from types import SimpleNamespace
import zipfile

import pytest

from survival import downloads
from survival.downloads import CHUNK_SIZE, Engine, SPACE_MARGIN, Task


def eventually(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.005)
    raise AssertionError("condition did not become true")


@pytest.fixture(scope="module")
def http_files():
    files = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            record = files[self.path]
            with record.lock:
                record.requests.append(self.headers.get("Range"))
                attempt = len(record.requests)
            if attempt <= record.failures:
                self.send_error(503)
                return
            body = record.body
            range_header = self.headers.get("Range")
            offset = int(range_header[6:-1]) if range_header and not record.ignore_range else 0
            if offset >= len(body) and range_header and not record.ignore_range:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{len(body)}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if offset else 200)
            if offset:
                self.send_header("Content-Range", f"bytes {offset}-{len(body) - 1}/{len(body)}")
            if not record.unknown_length:
                self.send_header("Content-Length", str(len(body) - offset))
            self.end_headers()
            record.entered.set()
            try:
                if record.gate:
                    record.release.wait(3)
                if record.truncate and attempt <= record.truncate:
                    self.wfile.write(body[offset:offset + CHUNK_SIZE])
                    return
                for position in range(offset, len(body), CHUNK_SIZE):
                    self.wfile.write(body[position:position + CHUNK_SIZE])
                    self.wfile.flush()
                    if record.pause and position == offset:
                        record.release.wait(4)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()

    def serve(body=b"download payload", **options):
        path = f"/{len(files)}"
        record = SimpleNamespace(body=body, requests=[], failures=0, ignore_range=False,
                                 truncate=0, pause=False, gate=False, unknown_length=False,
                                 entered=threading.Event(), release=threading.Event(),
                                 lock=threading.Lock())
        record.__dict__.update(options)
        record.url = f"http://127.0.0.1:{server.server_port}{path}"
        files[path] = record
        return record

    yield serve
    for record in files.values():
        record.release.set()
    server.shutdown()
    server.server_close()
    thread.join(1)


@pytest.fixture(autouse=True)
def local_drive(monkeypatch):
    # Filesystem discovery is separately tested; don't invoke platform commands.
    monkeypatch.setattr(downloads.drives, "list_drives", lambda: [])
    monkeypatch.setenv("no_proxy", "127.0.0.1")


def execute(root, tasks, **options):
    engine = Engine(root, retry_delay=0.001, **options)
    engine.start(tasks)
    assert engine.wait(3), engine.snapshot()
    return engine


def file_task(record, **options):
    values = dict(id="file", title="A file", url=record.url, dest="library/new.zim",
                  size=len(record.body))
    values.update(options)
    return Task(**values)


@pytest.mark.parametrize("ignore_range", [False, True])
def test_resume_and_range_ignored(tmp_path, http_files, ignore_range):
    body = b"0123456789abcdef" * 150_000
    remote = http_files(body, ignore_range=ignore_range)
    part = tmp_path / "library/new.zim.part"
    part.parent.mkdir()
    part.write_bytes(body[:12345] if not ignore_range else b"wrong-prefix")
    original_size = part.stat().st_size
    engine = execute(tmp_path, [file_task(remote, sha256=hashlib.sha256(body).hexdigest(),
                                         md5=hashlib.md5(body).hexdigest())])
    assert engine.snapshot()["state"] == "done"
    assert remote.requests == [f"bytes={original_size}-"]
    assert (tmp_path / "library/new.zim").read_bytes() == body
    assert not part.exists()
    assert engine.snapshot()["bytes"] == engine.snapshot()["total"] == len(body)


def test_complete_partial_416(tmp_path, http_files):
    remote = http_files()
    (tmp_path / "complete.part").write_bytes(remote.body)
    engine = execute(tmp_path, [file_task(remote, dest="complete")])
    assert engine.snapshot()["state"] == "done"
    assert remote.requests == [f"bytes={len(remote.body)}-"]
    assert (tmp_path / "complete").read_bytes() == remote.body


@pytest.mark.parametrize("failures", [2, 6])
def test_retries_and_exhaustion(tmp_path, http_files, failures):
    remote = http_files(failures=failures)
    engine = execute(tmp_path, [file_task(remote)])
    assert len(remote.requests) == min(failures + 1, 6)
    assert engine.snapshot()["state"] == ("done" if failures == 2 else "error")


def test_incomplete_response_retries_with_range(tmp_path, http_files):
    remote = http_files(b"chunk" * 500_000, truncate=2)
    engine = execute(tmp_path, [file_task(remote)])
    assert engine.snapshot()["state"] == "done"
    assert remote.requests == [None, f"bytes={CHUNK_SIZE}-", f"bytes={2 * CHUNK_SIZE}-"]
    assert (tmp_path / "library/new.zim").read_bytes() == remote.body


@pytest.mark.parametrize("algorithm", ["sha256", "md5"])
def test_checksum_failure_preserves_old_install(tmp_path, http_files, algorithm):
    remote = http_files(b"wrong checksum")
    (tmp_path / "current").write_bytes(b"old content")
    (tmp_path / "obsolete").write_bytes(b"keep until success")
    expected = getattr(hashlib, algorithm)(b"correct checksum").hexdigest()
    engine = execute(tmp_path, [file_task(remote, dest="current", replaces=["obsolete"],
                                         **{algorithm: expected})])
    row = engine.snapshot()["tasks"][0]
    assert row["state"] == "error" and "Checksum mismatch" in row["error"]
    assert len(remote.requests) == 1
    assert not (tmp_path / "current.part").exists()
    assert (tmp_path / "current").read_bytes() == b"old content"
    assert (tmp_path / "obsolete").exists()
    assert not (tmp_path / ".setup/manifest.json").exists()


def test_manifest_skip_version_and_missing_dest(tmp_path, http_files):
    remote = http_files()
    task = file_task(remote, version="release-1")
    assert execute(tmp_path, [task]).snapshot()["state"] == "done"
    record = json.loads((tmp_path / ".setup/manifest.json").read_text())[task.id]
    assert set(record) == {"version", "dest", "size", "sha256", "done_at"}
    assert record["version"] == "release-1" and record["dest"] == task.dest
    assert record["size"] == len(remote.body)
    assert record["sha256"] == hashlib.sha256(remote.body).hexdigest()
    assert isinstance(record["done_at"], float)
    task.size = None
    skipped = execute(tmp_path, [task]).snapshot()
    assert skipped["tasks"][0]["state"] == "skipped"
    assert skipped["bytes"] == skipped["total"] == len(remote.body)
    assert len(remote.requests) == 1
    (tmp_path / task.dest).unlink()
    assert execute(tmp_path, [task]).snapshot()["tasks"][0]["state"] == "done"
    task.version = "release-2"
    assert execute(tmp_path, [task]).snapshot()["tasks"][0]["state"] == "done"
    assert len(remote.requests) == 3


def archive_bytes(format, unsafe=None):
    buffer = io.BytesIO()
    files = [("package/bin/server", b"binary", 0o644),
             ("package/bin/helper", b"helper", 0o654),
             ("package/bin/libreal", b"shared library", 0o644),
             ("package/bin/plain.dylib", b"dylib", 0o644),
             ("package/README", b"outside picked folder", 0o644)]
    if unsafe:
        files.append((unsafe, b"must not escape", 0o644))
    if format == "zip":
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, body, mode in files:
                info = zipfile.ZipInfo(name.replace("/server", "/server.exe"))
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(info, body)
            info = zipfile.ZipInfo("package/bin/link.so")
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "libreal")
    else:
        with tarfile.open(fileobj=buffer, mode=f"w:{format}") as archive:
            root = tarfile.TarInfo("./")
            root.type = tarfile.DIRTYPE
            archive.addfile(root)
            for name, body, mode in files:
                info = tarfile.TarInfo("./" + name if not name.startswith(("/", "..")) else name)
                info.mode, info.size = mode, len(body)
                archive.addfile(info, io.BytesIO(body))
            for name, kind in [("link.so", tarfile.SYMTYPE), ("hardlink.so", tarfile.LNKTYPE)]:
                info = tarfile.TarInfo(f"package/bin/{name}")
                info.type = kind
                info.linkname = "libreal" if kind == tarfile.SYMTYPE else "package/bin/libreal"
                archive.addfile(info)
    return buffer.getvalue()


@pytest.mark.parametrize("format", ["zip", "gz", "xz"])
def test_archive_install_pick_exec_and_dereference(tmp_path, http_files, monkeypatch, format):
    remote = http_files(archive_bytes(format))
    dest = tmp_path / "ai/engine/linux-x64"
    dest.mkdir(parents=True)
    (dest / "old-binary").write_text("old")

    def no_symlinks(*args, **kwargs):
        pytest.fail("exFAT cannot create symlinks, even in staging")

    monkeypatch.setattr(downloads.os, "symlink", no_symlinks)
    task = file_task(remote, id="engine", kind="archive", dest="ai/engine/linux-x64", pick="server")
    engine = execute(tmp_path, [task])
    assert engine.snapshot()["state"] == "done", engine.snapshot()
    assert not (dest / "old-binary").exists() and not (dest / "README").exists()
    binary = dest / ("server.exe" if format == "zip" else "server")
    assert binary.read_bytes() == b"binary"
    for name in [binary.name, "helper", "link.so", "plain.dylib"]:
        assert (dest / name).stat().st_mode & 0o111
    assert (dest / "link.so").read_bytes() == b"shared library"
    assert not any(path.is_symlink() for path in dest.rglob("*"))
    assert not list((tmp_path / ".setup/tmp").iterdir())
    assert not dest.with_name(dest.name + ".new").exists()
    assert not dest.with_name(dest.name + ".old").exists()


def test_archive_failed_swap_restores_old_dest(tmp_path, http_files, monkeypatch):
    remote = http_files(archive_bytes("zip"))
    (tmp_path / "engine").mkdir()
    (tmp_path / "engine/current").write_text("working installation")
    replace = downloads.os.replace

    def failed_swap(source, target):
        if Path(source).name == "engine.new":
            raise OSError("cannot install")
        return replace(source, target)

    monkeypatch.setattr(downloads.os, "replace", failed_swap)
    snapshot = execute(tmp_path, [file_task(remote, kind="archive", dest="engine", pick="server")]).snapshot()
    assert snapshot["state"] == "error"
    assert (tmp_path / "engine/current").read_text() == "working installation"
    assert not (tmp_path / "engine.old").exists()
    assert not (tmp_path / "engine.new").exists()


def test_replaces_protects_dest_ancestors_and_symlinks(tmp_path, http_files, monkeypatch):
    remote = http_files()
    outside = tmp_path.parent / (tmp_path.name + "-personal")
    outside.mkdir()
    personal = outside / "private"
    personal.write_bytes(b"personal data")
    library = tmp_path / "library"
    library.mkdir()
    (library / "old.zim").write_bytes(b"old")
    old_dir = library / "old-folder"
    old_dir.mkdir()
    (old_dir / "link").symlink_to(personal)
    (library / "old-link").symlink_to(outside, target_is_directory=True)
    scandir = downloads.os.scandir

    def safe_scandir(path):
        if not isinstance(path, int):  # rmtree may use a directory fd.
            assert not Path(path).resolve().is_relative_to(outside)
        return scandir(path)

    monkeypatch.setattr(downloads.os, "scandir", safe_scandir)
    task = file_task(remote, replaces=["library/*", "library", "library/old-link/*", ".setup/*"])
    assert execute(tmp_path, [task]).snapshot()["state"] == "done"
    assert (library / "new.zim").read_bytes() == remote.body
    assert not (library / "old.zim").exists() and not old_dir.exists()
    assert (library / "old-link").is_symlink()
    assert personal.read_bytes() == b"personal data"
    assert (tmp_path / ".setup/manifest.json").exists()


def test_parallel_downloads_and_serial_steps(tmp_path, http_files):
    """Steps run one at a time, but a ready step doesn't wait behind one whose downloads are still
    coming (routing must not wait for the Linux ISO)."""
    first, second = http_files(gate=True), http_files(gate=True)
    step_entered, step_release = threading.Event(), threading.Event()
    order = []

    def first_step(log):
        order.append("first")
        step_entered.set()
        assert step_release.wait(2)
        log("built")

    def second_step(log):
        order.append("second")

    third = http_files()
    engine = Engine(tmp_path, workers=2, retry_delay=0.001)
    tasks = [file_task(first, id="a", dest="a"), file_task(second, id="b", dest="b"),
             file_task(third, id="c", dest="c", after=["build-2"]),
             Task("build-1", "Build 1", kind="step", run=first_step, after=["a", "b"]),
             Task("build-2", "Build 2", kind="step", run=second_step)]
    engine.start(tasks)
    try:
        assert first.entered.wait(1) and second.entered.wait(1)
        deadline = time.monotonic() + 1
        while order != ["second"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert order == ["second"]                 # ready step ran while a and b download
        assert not third.entered.is_set()          # both download slots are busy
        with pytest.raises(RuntimeError, match="already running"):
            engine.start([])
        assert not engine.wait(0.01)
        first.release.set()
        second.release.set()
        assert step_entered.wait(1) and third.entered.wait(1)
        assert order == ["second", "first"]
        step_release.set()
        assert engine.wait(2)
    finally:
        first.release.set()
        second.release.set()
        step_release.set()
        engine.cancel()
        engine.wait(2)
    snapshot = engine.snapshot()
    assert snapshot["state"] == "done"
    assert all(row["total"] is None for row in snapshot["tasks"] if row["id"].startswith("build"))
    assert set(json.loads((tmp_path / ".setup/manifest.json").read_text())) == {t.id for t in tasks}


def test_smaller_downloads_start_first(tmp_path, http_files):
    big, small = http_files(b"B" * 5000), http_files(b"s" * 10)
    started = []
    engine = Engine(tmp_path, workers=1, retry_delay=0.001)
    orig = engine._execute

    def spy(i):
        started.append(engine._tasks[i].id)
        return orig(i)
    engine._execute = spy
    engine.start([file_task(big, id="wikipedia", dest="w", size=5000), file_task(small, id="map", dest="m", size=10)])
    assert engine.wait(3)
    assert started == ["map", "wikipedia"]


def test_eta_uses_the_recent_average_not_the_last_seconds(tmp_path):
    engine = Engine(tmp_path)
    engine._transferred = {0: 0}
    t = 1000.0
    engine._average_speed(t)                      # baseline sample
    engine._transferred[0] = 120 * 1_000_000      # 120 MB over 120 s → 1 MB/s
    assert engine._average_speed(t + 120) == pytest.approx(1_000_000)


@pytest.mark.parametrize("workers", [1, 2])
def test_worker_limit(tmp_path, http_files, workers):
    remotes = [http_files(gate=True) for _ in range(workers + 1)]
    engine = Engine(tmp_path, workers=workers, retry_delay=0.001)
    engine.start([file_task(remote, id=f"file-{i}", dest=f"file-{i}") for i, remote in enumerate(remotes)])
    try:
        assert all(remote.entered.wait(1) for remote in remotes[:workers])
        assert not remotes[-1].entered.wait(0.02)
        remotes[0].release.set()
        assert remotes[-1].entered.wait(1)
    finally:
        for remote in remotes:
            remote.release.set()
        assert engine.wait(2)
    assert engine.snapshot()["state"] == "done"


def test_after_failure_propagates_in_reverse_order_and_others_continue(tmp_path, http_files):
    bad = http_files()
    good = http_files()
    ran = []
    tasks = [Task("last", "Last", kind="step", after=["middle"], run=lambda log: ran.append("last")),
             file_task(good, id="middle", dest="middle", after=["bad"]),
             file_task(bad, id="bad", dest="bad", sha256="0" * 64),
             file_task(good, id="good", dest="good")]
    snapshot = execute(tmp_path, tasks).snapshot()
    rows = {row["id"]: row for row in snapshot["tasks"]}
    assert snapshot["state"] == "error" and not ran
    assert rows["middle"]["error"] == "skipped: bad failed"
    assert rows["last"]["error"] == "skipped: middle failed"
    assert rows["good"]["state"] == "done"
    assert len(good.requests) == 1


def test_skipped_dependency_is_satisfied(tmp_path, http_files):
    remote = http_files()
    task = file_task(remote, version="v1")
    execute(tmp_path, [task])
    ran = []
    snapshot = execute(tmp_path, [Task("build", "Build", kind="step", after=[task.id],
                                      run=lambda log: ran.append(True)), task]).snapshot()
    assert snapshot["state"] == "done" and ran == [True]
    assert snapshot["tasks"][1]["state"] == "skipped"


def test_invalid_dependencies_do_not_hang(tmp_path):
    tasks = [Task("a", "A", kind="step", after=["b"], run=lambda log: None),
             Task("b", "B", kind="step", after=["a"], run=lambda log: None),
             Task("c", "C", kind="step", after=["absent"], run=lambda log: None)]
    assert all(row["state"] == "error" for row in execute(tmp_path, tasks).snapshot()["tasks"])


@pytest.mark.parametrize("dest", ["../escape", "/tmp/escape", "a/../escape", "a//escape",
                                  "C:/escape", r"C:\escape", ".setup/manifest.json"])
def test_reject_dest_traversal(tmp_path, http_files, dest):
    remote = http_files()
    snapshot = execute(tmp_path, [file_task(remote, dest=dest)]).snapshot()
    assert snapshot["state"] == "error" and snapshot["tasks"][0]["error"]
    assert not remote.requests


@pytest.mark.parametrize("field,value", [("id", "../escape"), ("replaces", ["../*"]),
                                        ("pick", "../server")])
def test_reject_unsafe_task_paths(tmp_path, http_files, field, value):
    remote = http_files()
    snapshot = execute(tmp_path, [file_task(remote, **{field: value})]).snapshot()
    assert snapshot["state"] == "error" and not remote.requests


@pytest.mark.parametrize("location", ["library", "library/new.zim", "library/new.zim.part", ".setup"])
def test_reject_symlinked_dest_part_and_metadata(tmp_path, http_files, location):
    remote = http_files()
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_text("untouched")
    link = tmp_path / location
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside if location in {"library", ".setup"} else sentinel)
    snapshot = execute(tmp_path, [file_task(remote)]).snapshot()
    assert snapshot["state"] == "error" and not remote.requests
    assert sentinel.read_text() == "untouched"
    assert list(outside.iterdir()) == [sentinel]


@pytest.mark.parametrize("format", ["zip", "gz"])
@pytest.mark.parametrize("entry", ["../../escape", "/tmp/escape", "package/../escape", "C:/escape"])
def test_archive_traversal_preserves_install(tmp_path, http_files, format, entry):
    remote = http_files(archive_bytes(format, unsafe=entry))
    dest = tmp_path / "engine"
    dest.mkdir()
    (dest / "current").write_text("current")
    snapshot = execute(tmp_path, [file_task(remote, kind="archive", dest="engine", pick="server")]).snapshot()
    assert snapshot["state"] == "error"
    assert (dest / "current").read_text() == "current"
    assert not (tmp_path / "engine.new").exists()


@pytest.mark.parametrize("format", ["zip", "gz"])
def test_reject_archive_link_escape(tmp_path, http_files, format):
    buffer = io.BytesIO()
    if format == "zip":
        with zipfile.ZipFile(buffer, "w") as archive:
            info = zipfile.ZipInfo("link")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, "../../personal")
    else:
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            info = tarfile.TarInfo("link")
            info.type, info.linkname = tarfile.SYMTYPE, "../../personal"
            archive.addfile(info)
    remote = http_files(buffer.getvalue())
    assert execute(tmp_path, [file_task(remote, kind="archive", dest="engine")]).snapshot()["state"] == "error"
    assert not (tmp_path / "engine").exists()


def test_space_and_fat32_errors_before_request(tmp_path, http_files, monkeypatch):
    remote = http_files()
    monkeypatch.setattr(downloads.shutil, "disk_usage", lambda root: SimpleNamespace(free=SPACE_MARGIN))
    snapshot = execute(tmp_path, [file_task(remote)]).snapshot()
    assert "free space" in snapshot["tasks"][0]["error"] and not remote.requests
    monkeypatch.setattr(downloads.drives, "list_drives", lambda: [{"mount": str(tmp_path), "fat32": True}])
    snapshot = execute(tmp_path, [file_task(remote, size=2**32)]).snapshot()
    assert snapshot["tasks"][0]["error"] == "FAT32 can't hold files over 4 GB – reformat as exFAT"
    assert not remote.requests


def test_remaining_space_accounts_for_partial(tmp_path, http_files, monkeypatch):
    remote = http_files(b"a" * 1000)
    (tmp_path / "file.part").write_bytes(remote.body[:900])
    monkeypatch.setattr(downloads.shutil, "disk_usage", lambda root: SimpleNamespace(free=SPACE_MARGIN + 100))
    assert execute(tmp_path, [file_task(remote, dest="file")]).snapshot()["state"] == "done"


def test_unknown_length_and_zero_length(tmp_path, http_files):
    for body in [b"unknown length", b""]:
        remote = http_files(body, unknown_length=True)
        snapshot = execute(tmp_path, [file_task(remote, size=None)]).snapshot()
        assert snapshot["state"] == "done"
        assert snapshot["bytes"] == snapshot["total"] == len(body)


def test_cancel_periodic_persistence_and_resume(tmp_path, http_files):
    remote = http_files(b"x" * (3 * CHUNK_SIZE), pause=True)
    task = file_task(remote)
    engine = Engine(tmp_path, retry_delay=0.001)
    engine.start([task])
    try:
        eventually(lambda: engine.snapshot()["bytes"] >= CHUNK_SIZE)
        running = engine.snapshot()
        assert running["speed_bps"] > 0 and running["eta_s"] is not None
        progress = tmp_path / ".setup/progress.json"
        eventually(lambda: json.loads(progress.read_text())["bytes"] >= CHUNK_SIZE)
        engine.cancel()
        remote.release.set()
        assert engine.wait(2)
    finally:
        engine.cancel()
        remote.release.set()
        engine.wait(2)
    snapshot = engine.snapshot()
    assert snapshot["state"] == "cancelled"
    assert snapshot["speed_bps"] == 0
    part = tmp_path / (task.dest + ".part")
    assert 0 < part.stat().st_size < len(remote.body)
    offset = part.stat().st_size
    assert json.loads(progress.read_text()) == snapshot
    assert Engine(tmp_path).snapshot() == snapshot
    engine.start([task])
    assert engine.wait(2) and engine.snapshot()["state"] == "done"
    assert remote.requests[-1] == f"bytes={offset}-"
    assert (tmp_path / task.dest).read_bytes() == remote.body


def test_cancel_interrupts_backoff(tmp_path, http_files):
    remote = http_files(failures=100)
    engine = Engine(tmp_path, retry_delay=10)
    engine.start([file_task(remote)])
    eventually(lambda: remote.requests)
    engine.cancel()
    assert engine.wait(1)
    assert engine.snapshot()["state"] == "cancelled"
    assert len(remote.requests) == 1


def test_step_error_and_cooperative_cancel(tmp_path):
    def bad(log):
        raise RuntimeError("build failed")

    snapshot = execute(tmp_path, [Task("bad", "Bad", kind="step", run=bad)]).snapshot()
    assert snapshot["tasks"][0]["error"] == "build failed"
    entered = threading.Event()

    def work(log):
        entered.set()
        while True:
            log("working")
            time.sleep(0.001)

    engine = Engine(tmp_path)
    engine.start([Task("build", "Build", kind="step", run=work)])
    assert entered.wait(1)
    engine.cancel()
    assert engine.wait(1) and engine.snapshot()["state"] == "cancelled"


def test_snapshot_shape_and_persisted_restart(tmp_path, http_files):
    engine = Engine(tmp_path)
    idle = engine.snapshot()
    assert idle == dict(state="idle", kit=str(tmp_path), bytes=0, total=0,
                        speed_bps=0, eta_s=None, started=None, tasks=[])
    remote = http_files()
    snapshot = execute(tmp_path, [file_task(remote)]).snapshot()
    assert set(snapshot) == {"state", "kit", "bytes", "total", "speed_bps", "eta_s", "started", "tasks"}
    assert set(snapshot["tasks"][0]) == {"id", "title", "state", "bytes", "total", "speed_bps", "error", "message"}
    assert snapshot["speed_bps"] == 0 and snapshot["eta_s"] is None
    assert isinstance(snapshot["started"], float)
    progress = tmp_path / ".setup/progress.json"
    assert json.loads(progress.read_text()) == snapshot
    assert Engine(tmp_path).snapshot() == snapshot
    snapshot["state"] = "running"
    snapshot["tasks"][0]["state"] = "downloading"
    progress.write_text(json.dumps(snapshot))
    interrupted = Engine(tmp_path).snapshot()
    assert interrupted["state"] == "cancelled"
    assert interrupted["tasks"][0]["state"] == "queued"


def test_corrupt_saved_state_and_manifest_are_ignored(tmp_path):
    setup = tmp_path / ".setup"
    setup.mkdir()
    progress = setup / "progress.json"
    progress.write_text(json.dumps(dict(kit=str(tmp_path), state="done", started=0,
                                       tasks=[dict(state="done")])))
    assert Engine(tmp_path).snapshot()["state"] == "idle"
    (setup / "manifest.json").write_text("interrupted json write")
    assert execute(tmp_path, []).snapshot()["state"] == "done"


def test_empty_job_and_duplicate_ids(tmp_path):
    assert execute(tmp_path, []).snapshot()["state"] == "done"
    engine = Engine(tmp_path)
    with pytest.raises(ValueError, match="unique"):
        engine.start([Task("a", "A"), Task("a", "Again")])


def test_archive_pick_relative_path_keeps_the_parent_folder(tmp_path, http_files):
    # python-build-standalone layout: python/bin/python3 (a symlink) → install python/ itself.
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        def add(name, data=b"", mode=0o644, link=None):
            info = tarfile.TarInfo(name)
            if link:
                info.type, info.linkname = tarfile.SYMTYPE, link
            else:
                info.size, info.mode = len(data), mode
            tar.addfile(info, io.BytesIO(data) if not link else None)
        add("python/bin/python3.13", b"interpreter", 0o755)
        add("python/bin/python3", link="python3.13")
        add("python/lib/python3.13/os.py", b"# stdlib")
        add("python/lib/libpython3.13.dylib", b"lib")
    remote = http_files(buf.getvalue())
    task = file_task(remote, id="runtime:macos-arm64", kind="archive", dest="runtime/macos-arm64",
                     pick="bin/python3")
    assert execute(tmp_path, [task]).snapshot()["state"] == "done"
    root = tmp_path / "runtime/macos-arm64"
    assert (root / "bin/python3").read_bytes() == b"interpreter" and (root / "bin/python3").stat().st_mode & 0o111
    assert (root / "lib/python3.13/os.py").is_file()
    assert not (root / "python").exists() and not any(p.is_symlink() for p in root.rglob("*"))


def test_pick_path_must_be_relative(tmp_path):
    for bad in ("../bin/python3", "/bin/python3", "bin/../python3"):
        engine = execute(tmp_path, [Task(id="x", title="x", kind="archive", url="http://127.0.0.1:9/x",
                                         dest="runtime/x", pick=bad)])
        task = engine.snapshot()["tasks"][0]
        assert task["state"] == "error" and "Unsafe" in task["error"]


def test_archive_exclude_skips_case_colliding_members(tmp_path, http_files):
    # Linux Python ships share/terminfo/p/p4 and share/terminfo/P/P4: fatal on NTFS/exFAT/APFS.
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in (("python/bin/python3", b"py"), ("python/share/terminfo/p/p4", b"a"),
                           ("python/share/terminfo/P/P4", b"b")):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
    remote = http_files(buf.getvalue())
    task = file_task(remote, id="runtime:linux-x64", kind="archive", dest="runtime/linux-x64",
                     pick="bin/python3", exclude=["*/share/terminfo/*"])
    assert execute(tmp_path, [task]).snapshot()["state"] == "done"
    root = tmp_path / "runtime/linux-x64"
    assert (root / "bin/python3").is_file() and not (root / "share").exists()


def test_stalling_mirror_keeps_resuming_while_it_makes_progress(tmp_path, http_files):
    # Cut the connection 8 times (more than the 5 retries), each time after sending a chunk.
    body = b"x" * (CHUNK_SIZE * 12)
    remote = http_files(body, truncate=8)
    engine = execute(tmp_path, [file_task(remote, sha256=hashlib.sha256(body).hexdigest())])
    assert engine.snapshot()["state"] == "done", engine.snapshot()
    assert (tmp_path / "library/new.zim").read_bytes() == body


def test_checksum_is_computed_while_downloading_no_read_back(tmp_path, http_files, monkeypatch):
    body = b"0123456789" * 300_000
    remote = http_files(body)
    calls = []
    engine = Engine(tmp_path, retry_delay=0.001)
    orig = engine._hash_file
    monkeypatch.setattr(engine, "_hash_file", lambda *a, **k: (calls.append(a[4]), orig(*a, **k)))
    engine.start([file_task(remote, sha256=hashlib.sha256(body).hexdigest(), md5=hashlib.md5(body).hexdigest())])
    assert engine.wait(3) and engine.snapshot()["state"] == "done"
    assert calls == []          # nothing was re-read from the drive


def test_resume_hashes_the_partial_file_once_and_still_verifies(tmp_path, http_files):
    body = b"abcdefghij" * 300_000
    remote = http_files(body)
    part = tmp_path / "library/new.zim.part"
    part.parent.mkdir()
    part.write_bytes(body[:777_777])
    engine = execute(tmp_path, [file_task(remote, sha256=hashlib.sha256(body).hexdigest())])
    assert engine.snapshot()["state"] == "done"
    assert (tmp_path / "library/new.zim").read_bytes() == body
