"""file-batch-tool 命令行入口。

子命令：
    rename    批量重命名（序号 / 日期 / 正则）
    organize  按扩展名或修改日期归档
    image     图片批量压缩 / 批量格式转换
    pdf       PDF 合并 / 按页码范围拆分

所有子命令都支持 --dry-run：只打印将要执行的操作，不改动任何文件。
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from core import Stats, organize, rename

logger = logging.getLogger(__name__)

# 把标准日志级别翻译成中文，保证控制台输出全中文
_LEVEL_NAMES_CN = {
    "DEBUG": "调试",
    "INFO": "信息",
    "WARNING": "警告",
    "ERROR": "错误",
    "CRITICAL": "严重",
}


class CnFormatter(logging.Formatter):
    """将日志级别名称替换为中文的 Formatter。"""

    def format(self, record: logging.LogRecord) -> str:
        record.levelname = _LEVEL_NAMES_CN.get(record.levelname, record.levelname)
        return super().format(record)


def setup_logging(verbose: bool = False) -> None:
    """初始化日志：输出到标准输出，带时间戳和中文级别。"""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CnFormatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        handlers=[handler],
        force=True,
    )


def print_report(stats: Stats, dry_run: bool) -> None:
    """命令结束时统一打印统计和失败明细。"""
    prefix = "干跑结果" if dry_run else "执行结果"
    logger.info(
        "%s：成功 %d 个｜失败 %d 个｜跳过 %d 个",
        prefix, stats.success, stats.failed, stats.skipped,
    )
    if stats.failures:
        logger.warning("失败明细（共 %d 条）：", len(stats.failures))
        for target, reason in stats.failures:
            logger.warning("  - %s：%s", target, reason)


def cmd_rename(args: argparse.Namespace) -> int:
    """处理 rename 子命令。"""
    if args.pattern == rename.PATTERN_REGEX and not args.regex:
        logger.error("--pattern regex 需要同时提供 --regex 参数")
        return 2

    stats = rename.run(
        source=args.source,
        pattern=args.pattern,
        start=args.start,
        width=args.width,
        date_format=args.date_format,
        regex=args.regex,
        replace=args.replace,
        keep_ext=args.keep_ext,
        exts=args.ext,
        recursive=args.recursive,
        dry_run=args.dry_run,
    )
    print_report(stats, args.dry_run)
    return 0 if stats.failed == 0 else 1


def cmd_organize(args: argparse.Namespace) -> int:
    """处理 organize 子命令。"""
    stats = organize.run(
        source=args.source,
        by=args.by,
        granularity=args.granularity,
        target=args.target,
        exts=args.ext,
        recursive=args.recursive,
        dry_run=args.dry_run,
    )
    print_report(stats, args.dry_run)
    return 0 if stats.failed == 0 else 1


def cmd_image(args: argparse.Namespace) -> int:
    """处理 image 子命令，Pillow 缺失时给出明确提示。"""
    try:
        from core import image_ops
    except ImportError as exc:
        logger.error("缺少依赖 Pillow，请先执行 pip install -r requirements.txt（%s）", exc)
        return 2

    if args.action == image_ops.ACTION_COMPRESS and args.max_size is None and args.quality is None:
        logger.error("compress 至少需要指定 --max-size 或 --quality 之一")
        return 2
    if args.action == image_ops.ACTION_CONVERT and not args.to:
        logger.error("convert 需要指定 --to，例如 --to jpg")
        return 2

    stats = image_ops.run(
        source=args.source,
        action=args.action,
        output=args.output,
        max_size=args.max_size,
        quality=args.quality,
        to_format=args.to,
        exts=args.ext,
        recursive=args.recursive,
        dry_run=args.dry_run,
    )
    print_report(stats, args.dry_run)
    return 0 if stats.failed == 0 else 1


def cmd_pdf(args: argparse.Namespace) -> int:
    """处理 pdf 子命令，pypdf 缺失时给出明确提示。"""
    try:
        from core import pdf_ops
    except ImportError as exc:
        logger.error("缺少依赖 pypdf，请先执行 pip install -r requirements.txt（%s）", exc)
        return 2

    if args.action == "merge":
        if not args.inputs:
            logger.error("merge 需要 --inputs 指定至少 2 个 PDF 文件")
            return 2
        if not args.output:
            logger.error("merge 需要 --output 指定合并后的文件路径")
            return 2
        stats = pdf_ops.merge(args.inputs, args.output, dry_run=args.dry_run)
    else:
        if not args.input:
            logger.error("split 需要 --input 指定待拆分的 PDF 文件")
            return 2
        if not args.pages:
            logger.error("split 需要 --pages 指定页码范围，例如 1-3,5")
            return 2
        output_dir = args.output_dir or args.input.parent / "split"
        stats = pdf_ops.split(args.input, args.pages, output_dir, dry_run=args.dry_run)

    print_report(stats, args.dry_run)
    return 0 if stats.failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    """构建 argparse 解析器，包含四个子命令。"""
    parser = argparse.ArgumentParser(
        prog="file-batch-tool",
        description="命令行批量文件处理工具：重命名、归档、图片处理、PDF 处理",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="输出调试级别日志")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="{rename,organize,image,pdf}")

    # ---------- rename ----------
    p_rename = subparsers.add_parser("rename", help="批量重命名")
    p_rename.add_argument("--source", type=Path, required=True, help="待处理目录")
    p_rename.add_argument(
        "--pattern", choices=["seq", "date", "regex"], default="seq",
        help="命名规则：seq 序号前缀、date 日期前缀、regex 正则替换",
    )
    p_rename.add_argument("--start", type=int, default=1, help="序号起始值，默认 1")
    p_rename.add_argument("--width", type=int, default=3, help="序号补零宽度，默认 3")
    p_rename.add_argument("--date-format", default="%Y%m%d", help="日期格式，默认 %%Y%%m%%d")
    p_rename.add_argument("--regex", help="正则匹配串，配合 --pattern regex 使用")
    p_rename.add_argument("--replace", default="", help="正则替换串，默认为空（即删除匹配内容）")
    p_rename.add_argument(
        "--keep-ext", action=argparse.BooleanOptionalAction, default=True,
        help="是否保留原扩展名，默认保留；--no-keep-ext 时对完整文件名做替换",
    )
    p_rename.add_argument("--ext", nargs="+", metavar=".EXT", help="只处理指定扩展名，可写多个")
    p_rename.add_argument("--recursive", action="store_true", help="递归处理子目录")
    p_rename.add_argument("--dry-run", action="store_true", help="干跑模式，只打印不执行")
    p_rename.set_defaults(func=cmd_rename)

    # ---------- organize ----------
    p_org = subparsers.add_parser("organize", help="按扩展名或修改日期归档")
    p_org.add_argument("--source", type=Path, required=True, help="待整理目录")
    p_org.add_argument("--by", choices=["ext", "date"], default="ext", help="归档维度，默认 ext")
    p_org.add_argument(
        "--granularity", choices=["year", "month"], default="month",
        help="按日期归档时的分层方式：year 按年、month 按年/月，默认 month",
    )
    p_org.add_argument("--target", type=Path, help="归档根目录，默认使用 --source 自身")
    p_org.add_argument("--ext", nargs="+", metavar=".EXT", help="只处理指定扩展名，可写多个")
    p_org.add_argument("--recursive", action="store_true", help="递归处理子目录")
    p_org.add_argument("--dry-run", action="store_true", help="干跑模式，只打印不执行")
    p_org.set_defaults(func=cmd_organize)

    # ---------- image ----------
    p_img = subparsers.add_parser("image", help="图片批量压缩或格式转换")
    p_img.add_argument("--source", type=Path, required=True, help="待处理图片目录")
    p_img.add_argument("--action", choices=["compress", "convert"], required=True, help="compress 压缩、convert 转换格式")
    p_img.add_argument("--output", type=Path, help="输出目录，默认 <source>/output")
    p_img.add_argument("--max-size", type=int, help="压缩后最大边长（像素），等比缩放")
    p_img.add_argument("--quality", type=int, help="编码质量 1-100，默认 85，仅 JPEG/WEBP 生效")
    p_img.add_argument("--to", help="转换后的目标格式，例如 jpg、png、webp，仅 convert 使用")
    p_img.add_argument("--ext", nargs="+", metavar=".EXT", help="只处理指定扩展名，默认常见图片格式")
    p_img.add_argument("--recursive", action="store_true", help="递归处理子目录")
    p_img.add_argument("--dry-run", action="store_true", help="干跑模式，只打印不执行")
    p_img.set_defaults(func=cmd_image)

    # ---------- pdf ----------
    p_pdf = subparsers.add_parser("pdf", help="PDF 合并或按页码拆分")
    p_pdf.add_argument("--action", choices=["merge", "split"], required=True, help="merge 合并、split 拆分")
    p_pdf.add_argument("--inputs", nargs="+", type=Path, metavar="PDF", help="待合并的 PDF 列表，按顺序合并")
    p_pdf.add_argument("--output", type=Path, help="合并后的输出文件路径")
    p_pdf.add_argument("--input", type=Path, help="待拆分的单个 PDF 文件")
    p_pdf.add_argument("--pages", help="要拆出的页码范围，例如 1-3,5,7-9")
    p_pdf.add_argument("--output-dir", type=Path, help="拆分结果输出目录，默认 <input 所在目录>/split")
    p_pdf.add_argument("--dry-run", action="store_true", help="干跑模式，只打印不执行")
    p_pdf.set_defaults(func=cmd_pdf)

    return parser


def main(argv: list[str] | None = None) -> int:
    """命令行主入口，返回进程退出码。"""
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose)

    logger.info("开始执行子命令：%s", args.command)
    try:
        code = args.func(args)
    except KeyboardInterrupt:
        logger.warning("收到中断信号，已停止后续处理")
        return 130
    logger.info("子命令执行结束，退出码 %d", code)
    return code


if __name__ == "__main__":
    sys.exit(main())
