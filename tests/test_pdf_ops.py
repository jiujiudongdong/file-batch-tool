"""core.pdf_ops 模块自动化测试。"""
from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from core import pdf_ops


def _make_pdf(path: Path, pages: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    with path.open("wb") as fh:
        w.write(fh)


def test_merge_two_pdfs_sum_pages(tmp_path: Path) -> None:
    """2 页 + 3 页 = 5 页。"""
    a = tmp_path / "a.pdf"
    b = tmp_path / "b.pdf"
    _make_pdf(a, 2)
    _make_pdf(b, 3)

    out = tmp_path / "merged.pdf"
    stats = pdf_ops.merge([a, b], out)
    assert stats.success == 2 and stats.failed == 0
    assert out.exists()

    reader = PdfReader(str(out))
    assert len(reader.pages) == 5


def test_merge_requires_two_inputs(tmp_path: Path) -> None:
    a = tmp_path / "a.pdf"
    _make_pdf(a, 1)
    stats = pdf_ops.merge([a], tmp_path / "out.pdf")
    assert stats.failed == 1


def test_merge_skips_corrupt_file_continues(tmp_path: Path) -> None:
    a = tmp_path / "a.pdf"
    bad = tmp_path / "corrupt.pdf"
    _make_pdf(a, 1)
    bad.write_bytes(b"not a pdf")
    stats = pdf_ops.merge([a, bad], tmp_path / "out.pdf")
    assert stats.success == 1 and stats.failed == 1
    out = tmp_path / "out.pdf"
    reader = PdfReader(str(out))
    assert len(reader.pages) == 1


def test_split_pages(tmp_path: Path) -> None:
    """5 页 PDF 拆成 1-3 和 5 两段。"""
    src = tmp_path / "full.pdf"
    _make_pdf(src, 5)
    out_dir = tmp_path / "split_out"

    stats = pdf_ops.split(src, "1-3,5", out_dir)
    assert stats.success == 2 and stats.failed == 0

    seg1 = out_dir / "full_p1-3.pdf"
    seg2 = out_dir / "full_p5.pdf"
    assert seg1.exists() and seg2.exists()
    assert len(PdfReader(str(seg1)).pages) == 3
    assert len(PdfReader(str(seg2)).pages) == 1


def test_split_out_of_range_is_failure(tmp_path: Path) -> None:
    src = tmp_path / "full.pdf"
    _make_pdf(src, 2)
    stats = pdf_ops.split(src, "99", tmp_path / "split_out")
    assert stats.failed == 1
    assert stats.success == 0


def test_merge_dry_run_does_not_write(tmp_path: Path) -> None:
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    _make_pdf(a, 1)
    _make_pdf(b, 1)
    out = tmp_path / "merged.pdf"
    pdf_ops.merge([a, b], out, dry_run=True)
    assert not out.exists()


def test_split_dry_run_does_not_write(tmp_path: Path) -> None:
    src = tmp_path / "full.pdf"
    _make_pdf(src, 3)
    pdf_ops.split(src, "1-2", tmp_path / "split_out", dry_run=True)
    assert not (tmp_path / "split_out").exists()
