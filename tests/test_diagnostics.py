import json

from survival import diagnostics
from survival.platform_info import Layout


def test_diagnostics_from_a_kit_on_disk(tmp_path, monkeypatch):
    kit = tmp_path / "SurvivalDrive"
    (kit / ".setup").mkdir(parents=True)
    (kit / "logs").mkdir()
    (kit / "config.json").write_text(json.dumps({"place": {"display_name": "Lisboa"}, "country": "PT",
                                                 "lang": "pt", "region": {"extract": "Portugal"}, "selected": ["a", "b"]}))
    (kit / ".setup" / "progress.json").write_text(json.dumps({"state": "error", "bytes": 10**9, "total": 2 * 10**9, "tasks": [
        {"id": "linux:mint", "state": "error", "bytes": 5, "total": 10, "error": "The read operation timed out"},
        {"id": "routing", "state": "building", "bytes": 0, "total": None, "message": "Building routing tiles"},
        {"id": "map-extract", "state": "done", "bytes": 1, "total": 1}]}))
    (kit / ".setup" / "setup.log").write_text("line one\n[routing] Building routing tiles\n")
    (kit / "logs" / "app.log").write_text(f"started from {tmp_path.home()}/somewhere\n")
    monkeypatch.setattr(diagnostics, "_kit_drive", lambda kit: ({}, {}))
    text = diagnostics.render(diagnostics.collect(Layout(kit)))
    assert "Lisboa (PT, pt)" in text and "map Portugal" in text
    assert "NEEDS ATTENTION: linux:mint" in text and "timed out" in text
    assert "In progress: routing (building) – Building routing tiles" in text   # steps show no GB
    assert "Completed: 1" in text and "[routing] Building routing tiles" in text
    assert str(tmp_path.home()) not in text and "~/somewhere" in text           # home folder redacted


def test_diagnostics_without_a_kit(tmp_path):
    text = diagnostics.render(diagnostics.collect(Layout(tmp_path)))
    assert "No kit yet" in text and "No job has run" in text
