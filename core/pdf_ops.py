"""PDF 处理模块：多文件合并与单个文件按页码范围拆分。

依赖 pypdf。
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from . import Stats

logger = logging.getLogger(__name__)

# 支持 "3"、"1-5" 两种页码写法
_RANGE_PATTERN = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$")


def parse_ranges(spec: str, total_pages: int) -> list[tuple[int, int]]:
    """解析页码描述串。

    Args:
        spec: 形如 "1-3,5,7-9" 的页码描述。
        total_pages: PDF 总页数，用于校验上界。

    Returns:
        (起始页, 结束页) 列表，页码从 1 开始，闭区间。

    Raises:
        ValueError: 格式非法、页码越界或没有解析到任何页码。
    """
    ranges: list[tuple[int, int]] = []

    for chunk in spec.split(","):
        text = chunk.strip()
        if not text:
            continue

        matched = _RANGE_PATTERN.match(text)
        if not matched:
            raise ValueError(f"页码格式无效：{text}")

        start = int(matched.group(1))
        end = int(matched.group(2)) if matched.group(2) else start

        if start < 1 or end < start:
            raise ValueError(f"页码范围无效：{text}")
        if end > total_pages:
            raise ValueError(f"页码超出范围：{text}（该文件共 {total_pages} 页）")

        ranges.append((start, end))

    if not ranges:
        raise ValueError("未解析到任何有效页码")

    return ranges


def merge(inputs: list[Path], output: Path, dry_run: bool = False) -> Stats:
    """把多个 PDF 按传入顺序合并成一个文件。

    单个文件读取失败只记入失败列表，不影响其余文件的合并。
    """
    stats = Stats()

    if len(inputs) < 2:
        logger.error("合并至少需要 2 个 PDF 文件")
        stats.fail(output, "输入文件少于 2 个")
        return stats

    writer = PdfWriter()
    merged = 0

    for path in inputs:
        try:
            reader = PdfReader(str(path))
            for page in reader.pages:
                writer.add_page(page)
            merged += 1
            logger.info("已加入：%s（%d 页）", path, len(reader.pages))
            stats.ok(path)
        except Exception as exc:  # 单个文件异常不能中断整体任务
            logger.error("读取 PDF 失败：%s（%s）", path, exc)
            stats.fail(path, str(exc))

    if merged == 0:
        logger.error("没有任何 PDF 被成功读取，跳过写出：%s", output)
        return stats

    try:
        if dry_run:
            logger.info("[干跑] 合并 %d 个 PDF -> %s", merged, output)
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("wb") as fh:
                writer.write(fh)
            logger.info("合并完成：%s", output)
    except Exception as exc:
        logger.error("写出合并结果失败：%s（%s）", output, exc)
        stats.fail(output, str(exc))

    return stats


def split(
    input_file: Path,
    pages: str,
    output_dir: Path,
    dry_run: bool = False,
) -> Stats:
    """按页码范围把单个 PDF 拆分成多个文件。

    每一段页码生成一个独立 PDF，命名形如 原名_p1-3.pdf。
    """
    stats = Stats()

    try:
        reader = PdfReader(str(input_file))
        total_pages = len(reader.pages)
    except Exception as exc:
        logger.error("读取 PDF 失败：%s（%s）", input_file, exc)
        stats.fail(input_file, str(exc))
        return stats

    try:
        ranges = parse_ranges(pages, total_pages)
    except ValueError as exc:
        logger.error("%s", exc)
        stats.fail(input_file, str(exc))
        return stats

    for start, end in ranges:
        tag = f"p{start}" if start == end else f"p{start}-{end}"
        dst = output_dir / f"{input_file.stem}_{tag}.pdf"

        if dst.exists():
            logger.warning("跳过（输出文件已存在）：%s", dst)
            stats.skip(dst, "输出文件已存在")
            continue

        try:
            if dry_run:
                logger.info("[干跑] 拆分：%s 第 %d-%d 页 -> %s", input_file, start, end, dst)
            else:
                writer = PdfWriter()
                for index in range(start - 1, end):
                    writer.add_page(reader.pages[index])
                output_dir.mkdir(parents=True, exist_ok=True)
                with dst.open("wb") as fh:
                    writer.write(fh)
                logger.info("拆分：%s 第 %d-%d 页 -> %s", input_file, start, end, dst)
            stats.ok(dst)
        except Exception as exc:
            logger.error("拆分失败：%s 第 %d-%d 页（%s）", input_file, start, end, exc)
            stats.fail(dst, str(exc))

    return stats
