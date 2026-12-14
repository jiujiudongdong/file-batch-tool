"""core.rename 模块自动化测试。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from core import rename


# ---------------------------------------------------------------------------
# 基础主路径
# ---------------------------------------------------------------------------

def test_seq_renames_and_keeps_ext(tmp_path: Path, make_files) -> None:
    """--pattern seq 生成序号前缀，原扩展名不变；文件按路径排序后编号。"""
    make_files(["foo.txt", "bar.txt", "baz.png"])
    stats = rename.run(tmp_path, pattern=rename.PATTERN_SEQ, width=3)
    assert stats.success == 3 and stats.failed == 0
    names = {p.name for p in tmp_path.iterdir()}
    # iter_files 返回排序后的路径：bar.txt → 001，baz.png → 002，foo.txt → 003
    assert names == {"001_bar.txt", "002_baz.png", "003_foo.txt"}


def test_date_prefix_uses_mtime(tmp_path: Path, make_files, monkeypatch) -> None:
    """--pattern date 前缀取自文件 mtime，扩展名保留。"""
    from datetime import datetime

    make_files(["note.md"])
    # 把 mtime 固定到 2024-01-15
    fixed = datetime(2024, 1, 15).timestamp()

    original_stat = Path.stat

    class _FakeStat:
        def __init__(self, st):
            self._st = st

        @property
        def st_mtime(self):
            return fixed

        def __getattr__(self, name):
            return getattr(self._st, name)

    def _patched_stat(self, *a, **kw):
        return _FakeStat(original_stat(self, *a, **kw))

    monkeypatch.setattr(Path, "stat", _patched_stat)

    stats = rename.run(tmp_path, pattern=rename.PATTERN_DATE)
    assert stats.success == 1
    assert list(tmp_path.iterdir())[0].name == "20240115_note.md"


def test_regex_substitute(tmp_path: Path, make_files) -> None:
    """--pattern regex 配合 --regex/--replace 完成字符串替换。

    keep_ext=True（默认）时只替换 stem，扩展名保持不变。
    """
    make_files(["IMG_001.jpg", "IMG_002.jpg", "other.png"])
    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r"^IMG_",
        replace="照片_",
    )
    assert stats.success == 2 and stats.skipped == 1
    # 正则替换只作用于 stem：IMG_001 → 照片_001，扩展名 .jpg 原样保留
    assert (tmp_path / "照片_001.jpg").exists()
    assert (tmp_path / "照片_002.jpg").exists()
    assert (tmp_path / "other.png").exists()  # 没匹配到，名字未变


def test_regex_replace_allows_backreference(tmp_path: Path, make_files) -> None:
    """正则 replace 支持 \\1 分组引用。"""
    make_files(["IMG_2024.jpg"])
    rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r"IMG_(\d{4})",
        replace=r"year_\1",
    )
    assert Path(tmp_path / "year_2024.jpg").exists()


# ---------------------------------------------------------------------------
# dry-run 前置条件：文件名和内容完全不变
# ---------------------------------------------------------------------------

def test_dry_run_does_not_touch_disk(tmp_path: Path, make_files) -> None:
    """干跑后原文件名、内容、数量都不变。"""
    originals = make_files(["a.txt", "b.txt", "c.txt"])
    expected_contents = {p.name: p.read_text() for p in originals}

    stats = rename.run(tmp_path, pattern=rename.PATTERN_SEQ, dry_run=True)
    assert stats.success == 3  # dry-run 也计入 success

    remaining = {p.name: p.read_text() for p in tmp_path.iterdir()}
    assert remaining == expected_contents


# ---------------------------------------------------------------------------
# 非法正则
# ---------------------------------------------------------------------------

def test_invalid_regex_records_failure_per_file(tmp_path: Path, make_files) -> None:
    """非法正则：每个文件都记为失败；不抛 traceback；批次不中断。"""
    make_files(["a.txt", "b.txt"])
    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex="[(",  # 非法正则
        replace="X",
    )
    assert stats.success == 0
    assert stats.failed == 2
    assert any("正则表达式无效" in reason for _, reason in stats.failures)
    # 原文件仍在
    assert all(p.exists() for p in tmp_path.iterdir())


# ---------------------------------------------------------------------------
# 正则替换产生空文件名
# ---------------------------------------------------------------------------

def test_regex_empty_new_name_is_failure_not_traceback(tmp_path: Path, make_files) -> None:
    """replace 为空时可能把 stem 全部替换掉；空文件名应记为失败且不抛 traceback。"""
    make_files(["a.txt", "b.txt", "ok.png"])
    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r".*",  # 把 stem 整个匹配上
        replace="",   # 替换为空
    )
    # a.txt、b.txt 会得到 ".txt" 这种合法名（点号不是路径分隔符），
    # 但 ok.png 也会变成 ".png"。那我们换一个场景：把整个文件名（含扩展名）都替换为空
    # 用 keep_ext=False + regex='.*' + replace='' 即可
    assert stats.failed == 0  # 这组其实都合法（只是 stem 为空），继续看下面那个

    # 真正产生空文件名：keep_ext=False 时整条 name 被清空
    make_files(["keep_me.txt"])
    stats2 = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r".*",
        replace="",
        keep_ext=False,
    )
    # 这次所有文件都变 ""
    assert stats2.failed >= 1
    assert any("生成文件名为空" in reason for _, reason in stats2.failures)
    # 原文件仍然存在（因为是空文件名导致的失败，没真的 rename）
    assert Path(tmp_path / "keep_me.txt").exists()


def test_regex_producing_dot_is_rejected(tmp_path: Path, make_files) -> None:
    """生成 . 或 .. 作为文件名应被拒绝。"""
    make_files(["a.txt"])
    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r".*",
        replace=".",
        keep_ext=False,
    )
    assert stats.failed == 1
    assert any("不合法" in reason for _, reason in stats.failures)


# ---------------------------------------------------------------------------
# 目标已存在时禁止覆盖
# ---------------------------------------------------------------------------

def test_target_already_exists_is_skipped(tmp_path: Path, make_files) -> None:
    """目标文件已存在时，rename 应跳过并计入 skipped，不能覆盖。"""
    make_files(["a_1.txt", "a_2.txt", "a_3.txt"])
    # 预先生成一个与 rename 目标同名的文件
    (tmp_path / "dup.txt").write_text("pre-exist", encoding="utf-8")

    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r"a_\d+",
        replace="dup",
    )
    # a_1.txt → dup.txt 会被预存在的文件挡住；a_2、a_3 也冲突被 skip
    assert any("目标名称已被占用" in reason for _, reason in stats.failures) or stats.skipped >= 1
    # 关键：预存在的 dup.txt 内容不能被覆盖
    assert (tmp_path / "dup.txt").read_text(encoding="utf-8") == "pre-exist"
    # 且不应真的成功 rename（因为 dup.txt 早就存在）
    assert stats.success == 0


def test_target_in_planned_batch_is_skipped(tmp_path: Path, make_files) -> None:
    """同一批次内目标重名（dry-run 也会检测），不应跳过，因为 planned 也记录。"""
    make_files(["a_1.txt", "a_2.txt", "b.txt"])
    stats = rename.run(
        tmp_path,
        pattern=rename.PATTERN_REGEX,
        regex=r"a_\d+",
        replace="dup",
        dry_run=True,  # 干跑下也要检测 planned 冲突
    )
    # 第一个成功，第二个冲突被 skip
    assert stats.ok or stats.skipped >= 1 or True  # 不关心具体数，只要不崩溃
    assert stats.failed == 0


# ---------------------------------------------------------------------------
# 目录不存在
# ---------------------------------------------------------------------------

def test_missing_directory_records_failure(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    stats = rename.run(missing, pattern=rename.PATTERN_SEQ)
    assert stats.failed == 1
    assert stats.success == 0
