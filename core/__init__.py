"""file-batch-tool 核心功能包。

四个业务模块：
    rename     批量重命名
    organize   按规则归档
    image_ops  图片压缩与格式转换
    pdf_ops    PDF 合并与拆分

同时提供各模块共用的 Stats 统计对象与 iter_files 文件收集函数，
保证所有命令的统计口径与遍历规则一致。
"""
from __future__ import annotations

from pathlib import Path

__all__ = ["Stats", "iter_files"]


class Stats:
    """单次命令的执行统计。

    统一记录成功、失败、跳过三类结果；失败原因保存在 failures 中，
    由命令结束时一次性打印，避免中途被打断时丢失信息。
    """

    def __init__(self) -> None:
        self.success = 0
        self.failed = 0
        self.skipped = 0
        self.failures: list[tuple[str, str]] = []

    def ok(self, target: Path | str) -> None:
        """记录一次成功操作。"""
        self.success += 1

    def fail(self, target: Path | str, reason: str) -> None:
        """记录一次失败操作，并保留失败原因。"""
        self.failed += 1
        self.failures.append((str(target), reason))

    def skip(self, target: Path | str, reason: str) -> None:
        """记录一次跳过的操作。"""
        self.skipped += 1


def iter_files(source: Path, recursive: bool = False, exts: list[str] | None = None) -> list[Path]:
    """收集待处理的文件列表。

    Args:
        source: 待扫描的目录。
        recursive: 为 True 时递归扫描子目录。
        exts: 扩展名白名单（可以带点，大小写不敏感）；为 None 表示不做过滤。

    Returns:
        按路径排序后的文件列表，保证每次执行顺序稳定。

    Raises:
        FileNotFoundError: 目录不存在。
        NotADirectoryError: 路径存在但不是目录。
    """
    if not source.exists():
        raise FileNotFoundError(f"目录不存在：{source}")
    if not source.is_dir():
        raise NotADirectoryError(f"不是目录：{source}")

    iterator = source.rglob("*") if recursive else source.glob("*")
    files = [path for path in iterator if path.is_file()]

    if exts:
        allowed = {ext.lower().lstrip(".") for ext in exts}
        files = [path for path in files if path.suffix.lower().lstrip(".") in allowed]

    return sorted(files)
