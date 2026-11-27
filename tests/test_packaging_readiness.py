from __future__ import annotations

import sys
from pathlib import Path

from app.backups.scheduler import WindowsBackupScheduler
from app.config import AppSettings
from app.utils import paths

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_paths_resolve_bundle_and_portable_data_dir(tmp_path, monkeypatch):
    bundle_dir = tmp_path / "bundle"
    (bundle_dir / "assets").mkdir(parents=True)
    (bundle_dir / "assets" / "app.qss").write_text("/* qss */", encoding="utf-8")
    exe_dir = tmp_path / "portable_exe"
    exe_dir.mkdir()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "TecnocityAdmin.exe"))
    monkeypatch.delenv("TECNOCITY_DATA_DIR", raising=False)
    monkeypatch.delenv("TECNOCITY_LOGS_DIR", raising=False)
    monkeypatch.delenv("TECNOCITY_ASSETS_DIR", raising=False)

    settings = AppSettings.load()

    assert paths.is_frozen() is True
    assert settings.project_root == bundle_dir
    assert settings.assets_dir == bundle_dir / "assets"
    assert settings.data_dir == exe_dir / "data"
    assert settings.logs_dir == exe_dir / "logs"


def test_frozen_paths_fall_back_to_localappdata_when_exe_dir_not_writable(tmp_path, monkeypatch):
    bundle_dir = tmp_path / "bundle"
    (bundle_dir / "assets").mkdir(parents=True)
    exe_dir = tmp_path / "program_files"
    exe_dir.mkdir()
    local_app_data = tmp_path / "LocalAppData"

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "TecnocityAdmin.exe"))
    monkeypatch.setattr(paths, "_is_writable_dir", lambda _path: False)
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    assert paths.app_data_root() == local_app_data / "TecnocityAdmin"


def test_scheduler_builds_frozen_executable_command(tmp_path, monkeypatch):
    exe = tmp_path / "TecnocityAdmin.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))

    scheduler = WindowsBackupScheduler(project_root=tmp_path, task_name="Tecnocity Test")
    ok, command = scheduler._scheduled_command()

    assert ok is True
    assert command == f'"{exe.resolve()}" --backup-now'


def test_pyinstaller_spec_exists_and_targets_run_py():
    spec = (ROOT / "tecnocity_admin.spec").read_text(encoding="utf-8")
    assert '["run.py"]' in spec
    assert 'name="TecnocityAdmin"' in spec
    assert "console=False" in spec
    assert "app.qss" in spec
