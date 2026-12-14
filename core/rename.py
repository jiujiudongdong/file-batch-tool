"""批量重命名模块。

支持三种命名规则：
    seq    序号前缀，例如 001_原名.jpg
    date   日期前缀，例如 20261214_原名.jpg
    regex  正则替换，例如把 "IMG_" 替换成 "照片_"
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from . import Stats, iter_files

logger = logging.getLogger(__name__)

PATTERN_SEQ = "seq"
PATTERN_DATE = "date"
PATTERN_REGEX = "regex"


def _seq_name(path: Path, index: int, start: int, width: int) -> str:
    """生成序号前缀文件名，扩展名原样保留。"""
    seq = str(start + index).zfill(max(width, 1))
    return f"{seq}_{path.stem}{path.suffix}"


def _date_name(path: Path, date_format: str) -> str:
    """生成日期前缀文件名，日期取自文件的修改时间，扩展名原样保留。"""
    mtime = datetime.fromtimestamp(path.stat().st_mtime)
    return f"{mtime.strftime(date_format)}_{path.stem}{path.suffix}"


def _regex_name(path: Path, pattern: re.Pattern[str], replace: str, keep_ext: bool) -> str:
    """按正则替换生成新文件名。

    Args:
        path: 原始文件路径。
        pattern: 已编译的正则表达式。
        replace: 替换后的内容，支持 \\1 这类分组引用。
        keep_ext: 为 True 时只替换主文件名，扩展名保持不变；
            为 False 时对整个文件名（含扩展名）替换，此时扩展名可能被改掉。
    """
    if keep_ext:
        return f"{pattern.sub(replace, path.stem)}{path.suffix}"
    return pattern.sub(replace, path.name)


# Windows 与 *nix 共通的非法字符集合
_INVALID_FILENAME_CHARS = '<>:"/\\|?*'


def _validate_new_name(new_name: str) -> str | None:
    """校验重命名结果的合法性，返回中文错误原因；合法时返回 None。

    校验规则：
    - 空字符串或纯空白 → 失败
    - "."、".." → 失败
    - 包含路径分隔符 → 失败
    - 包含操作系统保留字符 → 失败
    """
    stripped = new_name.strip()
    if not stripped:
        return "生成文件名为空"
    if stripped in (".", ".."):
        return f"生成文件名不合法：{stripped}"
    for sep in ("\\", "/"):
        if sep in new_name:
            return f"生成文件名包含路径分隔符：{sep}"
    # 文件名本身不允许包含路径分隔符以外的非法字符，with_name 会抛 ValueError，
    # 这里提前把常见非法字符挑出来，给出更友好的中文提示。
    bad = [ch for ch in _INVALID_FILENAME_CHARS if ch in new_name]
    if bad:
        return f"生成文件名包含非法字符：{''.join(bad)}"
    return None


def run(
    source: Path,
    pattern: str = PATTERN_SEQ,
    start: int = 1,
    width: int = 3,
    date_format: str = "%Y%m%d",
    regex: str | None = None,
    replace: str = "",
    keep_ext: bool = True,
    exts: list[str] | None = None,
    recursive: bool = False,
    dry_run: bool = False,
) -> Stats:
    """执行批量重命名。

    Args:
        source: 待处理目录。
        pattern: 命名规则，seq / date / regex 三选一。
        start: 序号起始值，仅 seq 规则有效。
        width: 序号补零后的宽度，仅 seq 规则有效。
        date_format: 日期格式串，仅 date 规则有效。
        regex: 待匹配的正则表达式，仅 regex 规则有效。
        replace: 正则替换内容，仅 regex 规则有效。
        keep_ext: 是否保留原扩展名。
        exts: 扩展名白名单，为空表示处理全部文件。
        recursive: 是否递归处理子目录。
        dry_run: 干跑模式，只打印计划不改动文件。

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

    if not files:
        logger.warning("目录中没有符合条件的文件：%s", source)
        return stats

    compiled: re.Pattern[str] | None = None
    if pattern == PATTERN_REGEX:
        if not regex:
            logger.error("regex 规则需要同时提供 --regex 参数")
            stats.fail(source, "缺少 --regex 参数")
            return stats
        try:
            compiled = re.compile(regex)
        except re.error as exc:
            # 非法正则按单个文件失败处理：继续遍历列表，仅把所有文件都记为失败
            # （而不是像之前那样直接 return，导致整个批次静默终止）
            logger.error("正则表达式无效：%s", exc)
            for path in files:
                stats.fail(path, f"正则表达式无效：{exc}")
            return stats

    # 同一批次内已占用的目标路径，避免两个文件改成同一个名字
    planned: set[Path] = set()

    for index, path in enumerate(files):
        try:
            if pattern == PATTERN_SEQ:
                new_name = _seq_name(path, index, start, width)
            elif pattern == PATTERN_DATE:
                new_name = _date_name(path, date_format)
            else:
                assert compiled is not None
                new_name = _regex_name(path, compiled, replace, keep_ext)
        except OSError as exc:
            logger.error("读取文件信息失败：%s（%s）", path, exc)
            stats.fail(path, f"读取文件信息失败：{exc}")
            continue

        # 先做业务级合法性校验（dry-run 和真实执行共用）
        err = _validate_new_name(new_name)
        if err:
            logger.error("生成的文件名不合法：%s -> %s（%s）", path.name, repr(new_name), err)
            stats.fail(path, err)
            continue

        # with_name 仍可能抛 ValueError（例如 Windows 上的保留名 PRN.txt），
        # 兜底捕获，按单文件失败继续处理。
        try:
            target = path.with_name(new_name)
        except ValueError as exc:
            logger.error("计算目标路径失败：%s -> %s（%s）", path.name, repr(new_name), exc)
            stats.fail(path, f"目标文件名无效：{exc}")
            continue

        if target == path:
            logger.info("跳过（文件名未变化）：%s", path.name)
            stats.skip(path, "文件名未变化")
            continue
        if target in planned or target.exists():
            logger.warning("跳过（目标名称已被占用）：%s -> %s", path.name, target.name)
            stats.skip(path, "目标名称已被占用")
            continue

        planned.add(target)
        try:
            if dry_run:
                logger.info("[干跑] 重命名：%s -> %s", path.name, target.name)
            else:
                path.rename(target)
                logger.info("重命名：%s -> %s", path.name, target.name)
            stats.ok(target)
        except (OSError, ValueError) as exc:
            logger.error("重命名失败：%s -> %s（%s）", path, target, exc)
            stats.fail(path, str(exc))

    return stats
