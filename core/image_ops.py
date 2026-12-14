"""图片处理模块：批量压缩与批量格式转换。

依赖 Pillow。压缩支持两种手段：限制最大边长、指定编码质量，
两者可以单独使用，也可以同时使用。
"""
from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from . import Stats, iter_files

logger = logging.getLogger(__name__)

ACTION_COMPRESS = "compress"
ACTION_CONVERT = "convert"

IMAGE_EXTS = [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff"]
DEFAULT_QUALITY = 85
DEFAULT_OUTPUT_DIR = "output"

# 需要先铺白底才能存成 JPEG 的色彩模式
_ALPHA_MODES = ("RGBA", "LA", "P")


def _flatten(img: Image.Image) -> Image.Image:
    """把带透明通道的图片合成到白色背景上，避免转 JPEG 时变黑底。"""
    rgba = img.convert("RGBA")
    background = Image.new("RGB", rgba.size, (255, 255, 255))
    background.paste(rgba, mask=rgba.split()[3])
    return background


def _save_image(img: Image.Image, dst: Path, quality: int) -> None:
    """按目标扩展名选择合适的参数保存图片。

    JPEG/WEBP 使用质量参数重新编码；PNG 用 optimize 尽量减少体积；
    其他格式按 Pillow 默认参数保存。
    """
    fmt = Image.registered_extensions().get(dst.suffix.lower(), "JPEG")

    if fmt == "JPEG":
        if img.mode in _ALPHA_MODES:
            img = _flatten(img)
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(dst, fmt, quality=quality, optimize=True)
    elif fmt == "WEBP":
        img.save(dst, fmt, quality=quality, method=6)
    elif fmt == "PNG":
        img.save(dst, fmt, optimize=True)
    else:
        img.save(dst, fmt)


def compress_one(
    src: Path,
    dst: Path,
    max_size: int | None = None,
    quality: int = DEFAULT_QUALITY,
) -> None:
    """压缩单张图片：先按最大边长等比缩放，再按质量重新编码。

    Args:
        src: 原始图片路径。
        dst: 输出图片路径，扩展名决定保存格式。
        max_size: 最大边长（像素），长边超过该值时等比缩小。
        quality: 编码质量，1-100，仅对 JPEG/WEBP 生效。
    """
    with Image.open(src) as img:
        img.load()
        if max_size and max(img.size) > max_size:
            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        _save_image(img, dst, quality)


def convert_one(src: Path, dst: Path, quality: int = DEFAULT_QUALITY) -> None:
    """把单张图片转换成 dst 扩展名对应的格式。"""
    with Image.open(src) as img:
        img.load()
        _save_image(img, dst, quality)


def run(
    source: Path,
    action: str,
    output: Path | None = None,
    max_size: int | None = None,
    quality: int | None = None,
    to_format: str | None = None,
    exts: list[str] | None = None,
    recursive: bool = False,
    dry_run: bool = False,
) -> Stats:
    """执行批量图片处理。

    Args:
        source: 待处理的图片目录。
        action: compress 压缩、convert 格式转换。
        output: 输出目录，默认为 source/output。
        max_size: 压缩时的最大边长。
        quality: 编码质量，None 表示使用默认值 85。
        to_format: 转换后的目标格式，例如 jpg、png、webp。
        exts: 扩展名白名单，默认只处理常见图片格式。
        recursive: 是否递归处理子目录。
        dry_run: 干跑模式，只打印计划不生成文件。

    Returns:
        本次执行的统计结果。
    """
    stats = Stats()

    try:
        files = iter_files(source, recursive=recursive, exts=exts or IMAGE_EXTS)
    except (FileNotFoundError, NotADirectoryError) as exc:
        logger.error("%s", exc)
        stats.fail(source, str(exc))
        return stats

    if not files:
        logger.warning("目录中没有可处理的图片：%s", source)
        return stats

    if action == ACTION_CONVERT and not to_format:
        logger.error("convert 模式必须通过 --to 指定目标格式")
        stats.fail(source, "缺少 --to 参数")
        return stats

    out_dir = output if output is not None else source / DEFAULT_OUTPUT_DIR
    real_quality = quality if quality is not None else DEFAULT_QUALITY
    target_suffix = f".{to_format.lower().lstrip('.')}" if to_format else ""

    for src in files:
        suffix = src.suffix if action == ACTION_COMPRESS else target_suffix
        dst = out_dir / f"{src.stem}{suffix}"

        if dst == src:
            logger.info("跳过（输出路径与源文件相同）：%s", src)
            stats.skip(src, "输出路径与源文件相同")
            continue
        if dst.exists():
            logger.warning("跳过（输出文件已存在）：%s", dst)
            stats.skip(dst, "输出文件已存在")
            continue

        try:
            if dry_run:
                if action == ACTION_COMPRESS:
                    logger.info(
                        "[干跑] 压缩：%s -> %s（最大边长=%s，质量=%d）",
                        src, dst, max_size or "不限", real_quality,
                    )
                else:
                    logger.info("[干跑] 转换格式：%s -> %s", src, dst)
            else:
                out_dir.mkdir(parents=True, exist_ok=True)
                if action == ACTION_COMPRESS:
                    compress_one(src, dst, max_size=max_size, quality=real_quality)
                    logger.info("压缩：%s -> %s", src, dst)
                else:
                    convert_one(src, dst, quality=real_quality)
                    logger.info("转换格式：%s -> %s", src, dst)
            stats.ok(dst)
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            logger.error("处理图片失败：%s（%s）", src, exc)
            stats.fail(src, str(exc))

    return stats
