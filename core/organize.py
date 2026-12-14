"""按规则归档模块。

支持两种归档维度：
    ext   按扩展名归类，生成 jpg/、pdf/ 这样的子目录
    date  按文件修改日期归类，可按年（2026/）或年/月（2026/12/）分层
"""
from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

from . import Stats, iter_files

logger = logging.getLogger(__name__)

BY_EXT = "ext"
BY_DATE = "date"
GRANULARITY_YEAR = "year"
GRANULARITY_MONTH = "month"

# 没有扩展名的文件统一归到该目录
NO_EXT_DIR = "no_ext"


def _target_subdir(path: Path, by: str, granularity: str) -> Path:
    """计算单个文件应归档到的相对子目录。

    Args:
        path: 待归档文件。
        by: 归档维度，ext 或 date。
        granularity: date 维度下的分层方式，year 或 month。

    Returns:
        相对于归档根目录的子目录路径。
    """
    if by == BY_EXT:
        return Path(path.suffix.lower().lstrip(".") or NO_EXT_DIR)

    mtime = datetime.fromtimestamp(path.stat().st_mtime)
    year = mtime.strftime("%Y")
    if granularity == GRANULARITY_MONTH:
        return Path(year) / mtime.strftime("%m")
    return Path(year)


def run(
    source: Path,
    by: str = BY_EXT,
    granularity: str = GRANULARITY_MONTH,
    target: Path | None = None,
    exts: list[str] | None = None,
    recursive: bool = False,
    dry_run: bool = False,
) -> Stats:
    """执行归档，把文件移动到规则计算出的子目录中。

    Args:
        source: 待整理的目录。
        by: 归档维度，ext 按扩展名、date 按修改日期。
        granularity: date 维度下的分层方式，year 或 month。
        target: 归档根目录，默认为 source 自身。
        exts: 扩展名白名单，为空表示处理全部文件。
        recursive: 是否递归处理子目录。
        dry_run: 干跑模式，只打印计划不移动文件。

    Returns:
        本次执行的统计结果。
    """
    stats = Stats()

    try:
        files = iter_files(source, recursive=recursive, exts=exts)
    except (FileNotFoundError, NotADirectoryError) as exc:
        logger.error("%s", exc)
        stats.fail(source, str(exc))
        return stats

    archive_root = target if target is not None else source

    # 归档目录本身也在扫描范围内时，跳过其中的文件，避免被反复搬进更深一层的目录
    if target is not None and target != source:
        files = [path for path in files if target not in path.parents]

    if not files:
        logger.warning("目录中没有可归档的文件：%s", source)
        return stats

    for src in files:
        try:
            sub_dir = _target_subdir(src, by, granularity)
        except OSError as exc:
            logger.error("读取文件信息失败：%s（%s）", src, exc)
            stats.fail(src, f"读取文件信息失败：{exc}")
            continue

        dst = archive_root / sub_dir / src.name
        if dst == src:
            logger.info("跳过（已在目标目录）：%s", src)
            stats.skip(src, "已在目标目录")
            continue
        if dst.exists():
            logger.warning("跳过（目标文件已存在）：%s -> %s", src, dst)
            stats.skip(src, "目标文件已存在")
            continue

        try:
            if dry_run:
                # 干跑不创建任何目录，只打印计划
                logger.info("[干跑] 归档：%s -> %s", src, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                logger.info("归档：%s -> %s", src, dst)
            stats.ok(dst)
        except (OSError, shutil.Error) as exc:
            logger.error("归档失败：%s -> %s（%s）", src, dst, exc)
            stats.fail(src, str(exc))

    return stats
