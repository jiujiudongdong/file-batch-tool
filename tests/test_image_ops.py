"""core.image_ops 模块自动化测试。"""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from core import image_ops


def _write_img(path: Path, size=(2400, 1600), mode="RGB", color=(10, 20, 30)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "RGBA":
        Image.new("RGBA", size, (10, 20, 30, 128)).save(path)
    else:
        Image.new(mode, size, color).save(path)


def test_compress_resizes(tmp_path: Path) -> None:
    src = tmp_path / "big.png"
    _write_img(src, size=(2400, 1600))
    stats = image_ops.run(tmp_path, action=image_ops.ACTION_COMPRESS, max_size=600)
    assert stats.success == 1
    out = tmp_path / "output" / "big.png"
    with Image.open(out) as img:
        assert max(img.size) <= 600
        # 等比缩放：2400x1600 → 600x400
        assert img.size == (600, 400)


def test_compress_dry_run_does_not_write(tmp_path: Path) -> None:
    src = tmp_path / "x.jpg"
    _write_img(src, size=(1200, 900))
    before = src.stat().st_size
    image_ops.run(tmp_path, action=image_ops.ACTION_COMPRESS, max_size=400, dry_run=True)
    assert src.stat().st_size == before
    assert not (tmp_path / "output").exists()


def test_rgba_to_jpg_becomes_rgb(tmp_path: Path) -> None:
    """RGBA 图片转 JPG 后必须是 RGB 模式（不是 RGBA 也不会报错）。"""
    src = tmp_path / "alpha.png"
    _write_img(src, size=(400, 300), mode="RGBA")

    stats = image_ops.run(tmp_path, action=image_ops.ACTION_CONVERT, to_format="jpg")
    assert stats.success == 1
    out = tmp_path / "output" / "alpha.jpg"
    assert out.exists()

    with Image.open(out) as img:
        assert img.mode == "RGB"  # 关键断言：不能还是 RGBA


def test_convert_preserves_format(tmp_path: Path) -> None:
    """PNG → WEBP。"""
    src = tmp_path / "pic.png"
    _write_img(src, size=(200, 150))
    image_ops.run(tmp_path, action=image_ops.ACTION_CONVERT, to_format="webp")
    out = tmp_path / "output" / "pic.webp"
    assert out.exists()
    with Image.open(out) as img:
        assert img.format == "WEBP"


def test_bogus_image_is_recorded_as_failure(tmp_path: Path) -> None:
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"this is not an image")
    stats = image_ops.run(tmp_path, action=image_ops.ACTION_COMPRESS, max_size=100)
    assert stats.failed == 1
