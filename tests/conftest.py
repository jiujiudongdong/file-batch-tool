"""pytest 共享 fixtures。"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _quiet_logging() -> None:
    """默认把核心模块日志调到 WARNING，避免测试输出被淹没。"""
    logging.getLogger("core").setLevel(logging.WARNING)


@pytest.fixture
def make_files(tmp_path: Path):
    """在 tmp_path 下创建若干文本文件的工厂。

    用法：
        make_files(["a.txt", "b.jpg", "子目录/c.txt"])
    """

    def _make(names: list[str]) -> list[Path]:
        created: list[Path] = []
        for name in names:
            p = tmp_path / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(name, encoding="utf-8")
            created.append(p)
        return created

    return _make
