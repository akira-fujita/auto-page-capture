# tests/test_screenshot.py
import pytest
import tempfile
import os
from pathlib import Path
from PIL import Image
from src.capture.screenshot import Screenshot


def test_capture_region_returns_image():
    """指定領域のスクリーンショットがPIL Imageで返される"""
    ss = Screenshot()
    # 小さい領域でテスト
    image = ss.capture_region(0, 0, 100, 100)
    assert isinstance(image, Image.Image)
    # Retina では物理解像度(2倍など)で返る
    assert image.width >= 100 and image.width == image.height


def test_save_image_creates_file():
    """画像がファイルとして保存される"""
    ss = Screenshot()
    image = ss.capture_region(0, 0, 100, 100)

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "test.png"
        ss.save_image(image, path)
        assert path.exists()
        # 保存した画像が読み込める
        saved = Image.open(path)
        assert saved.size == image.size


def test_capture_region_keeps_retina_resolution(monkeypatch):
    """Retinaで撮った物理解像度の画像を、論理サイズへ縮小せずに返す"""
    import subprocess
    calls = []

    def fake_run(cmd, *args, **kwargs):
        calls.append(cmd)
        Image.new("RGB", (200, 300)).save(cmd[-1], "PNG")  # 2倍の物理解像度
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    image = Screenshot().capture_region(10, 20, 100, 150)

    assert calls[0][0].endswith("screencapture")
    assert "10,20,100,150" in calls[0]
    assert image.size == (200, 300)


def test_capture_region_raises_when_screencapture_fails(monkeypatch):
    """screencapture が失敗したら、画面収録の権限を案内する例外を出す"""
    import subprocess

    def fake_run(cmd, *args, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, b"", b"could not create image from rect")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="画面収録"):
        Screenshot().capture_region(0, 0, 100, 100)


def test_retina_capture_records_dpi_so_pdf_keeps_logical_size(monkeypatch, tmp_path):
    """2倍で撮れた画像には 144dpi を記録し、保存後も残る(PDFのページを論理サイズにするため)"""
    import subprocess

    def fake_run(cmd, *args, **kwargs):
        Image.new("RGB", (200, 300)).save(cmd[-1], "PNG")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ss = Screenshot()
    image = ss.capture_region(0, 0, 100, 150)
    path = tmp_path / "p.png"
    ss.save_image(image, path)
    dpi = Image.open(path).info.get("dpi")
    assert dpi is not None and round(dpi[0]) == 144
