"""core.organize 模块自动化测试。"""
from __future__ import annotations

from pathlib import Path

import pytest

from core import organize


def test_organize_by_ext(tmp_path: Path, make_files) -> None:
    """按扩展名归档：txt 进 txt/、jpg 进 jpg/。"""
    make_files(["a.txt", "b.txt", "c.jpg", "d.png"])
    stats = organize.run(tmp_path, by=organize.BY_EXT)
    assert stats.success == 4 and stats.failed == 0
    assert (tmp_path / "txt" / "a.txt").exists()
    assert (tmp_path / "txt" / "b.txt").exists()
    assert (tmp_path / "jpg" / "c.jpg").exists()
    assert (tmp_path / "png" / "d.png").exists()


def test_organize_by_date_month(tmp_path: Path, make_files, monkeypatch) -> None:
    """按日期按月归档。"""
    from datetime import datetime

    make_files(["a.txt", "b.txt"])
    fixed = datetime(2023, 7, 4).timestamp()

    original_stat = Path.stat

    class _FakeStat:
        def __init__(self, st):
            self._st = st

        @property
        def st_mtime(self):
            return fixed

        def __getattr__(self, name):
            return getattr(self._st, name)

    monkeypatch.setattr(Path, "stat", lambda s, *a, **kw: _FakeStat(original_stat(s, *a, **kw)))

    stats = organize.run(tmp_path, by=organize.BY_DATE, granularity=organize.GRANULARITY_MONTH)
    assert stats.success == 2
    assert (tmp_path / "2023" / "07" / "a.txt").exists()


def test_organize_dry_run_does_not_move(tmp_path: Path, make_files) -> None:
    """干跑不移动任何文件，也不创建子目录。"""
    originals = make_files(["a.txt", "b.jpg"])
    expected = {p.name for p in originals}

    organize.run(tmp_path, by=organize.BY_EXT, dry_run=True)

    remaining = {p.name for p in tmp_path.iterdir() if p.is_file()}
    assert remaining == expected
    # 干跑不应创建 txt/、jpg/ 子目录
    assert not (tmp_path / "txt").exists() and not (tmp_path / "jpg").exists()


def test_target_already_exists_is_skipped(tmp_path: Path, make_files) -> None:
    make_files(["a.txt", "b.txt"])
    (tmp_path / "txt").mkdir()
    (tmp_path / "txt" / "a.txt").write_text("pre")
    stats = organize.run(tmp_path, by=organize.BY_EXT)
    # a.txt 冲突被跳过，b.txt 成功
    assert stats.success == 1
    assert stats.skipped == 1
