# tests/test_chapter_dialog.py
import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image
from PyQt6.QtWidgets import QApplication

from src.ui.chapter_dialog import ChapterDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


@pytest.fixture
def image_paths():
    with tempfile.TemporaryDirectory() as tmpdir:
        paths = []
        for i in range(2):
            p = Path(tmpdir) / f"page_{i}.png"
            Image.new("RGB", (50, 50), "white").save(p, "PNG")
            paths.append(p)
        yield paths


def test_ocr_checkbox_default_on_and_forwarded(qapp, image_paths, monkeypatch):
    with tempfile.TemporaryDirectory() as outdir:
        dialog = ChapterDialog(image_paths, Path(outdir), keep_images=True)
        assert dialog.ocr_check.isChecked() is True

        calls = []
        monkeypatch.setattr(
            dialog.pdf_generator,
            "generate",
            lambda paths, out, ocr=False, ocr_engine=None: calls.append(ocr),
        )
        dialog.merge_check.setChecked(True)
        dialog.chapter_pdf_check.setChecked(False)
        # 通知/メッセージボックスを抑止
        monkeypatch.setattr("src.ui.chapter_dialog.QMessageBox.information", lambda *a, **k: None)
        monkeypatch.setattr("src.utils.notification.send_notification", lambda *a, **k: None)
        # Finderを実際に開かない / ダイアログを閉じない (ヘッドレス化)
        popen_calls = []
        monkeypatch.setattr(
            "src.ui.chapter_dialog.subprocess.Popen",
            lambda *a, **k: popen_calls.append((a, k)),
        )
        monkeypatch.setattr(dialog, "accept", lambda: None)

        dialog._export_pdfs()
        assert calls == [True]
        # Popenはスタブ済み(実際にFinderを開いていない)で、open呼び出しが
        # スタブを経由していることを確認
        assert len(popen_calls) == 1
        (popen_args, _popen_kwargs) = popen_calls[0]
        assert popen_args[0][0] == "open"


from src.export.toc_analyzer import ChapterRange


def test_apply_toc_ranges_replaces_chapters(qapp, image_paths):
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as outdir:
        dialog = ChapterDialog(image_paths, Path(outdir), keep_images=True)
        ranges = [
            ChapterRange("はじめに", 0, 0),
            ChapterRange("本編", 1, 1),
        ]
        dialog._apply_toc_ranges(ranges)
        assert [c.name for c in dialog.chapters] == ["はじめに", "本編"]
        assert dialog.chapters[0].start == 0 and dialog.chapters[0].end == 0
        assert dialog.chapters[1].start == 1 and dialog.chapters[1].end == 1
        # 章リスト表示も更新される
        assert dialog.chapter_list.count() == 2


def test_chapter_only_export_keeps_images_not_covered_by_any_chapter(qapp, monkeypatch, tmp_path):
    """章別PDFだけを出すとき、どの章にも入らないページがあれば元画像を消さない"""
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    paths = []
    for i in range(5):
        p = images_dir / f"page_{i + 1:03d}.png"
        Image.new("RGB", (50, 50), "white").save(p, "PNG")
        paths.append(p)

    dialog = ChapterDialog(paths, tmp_path, keep_images=False)
    dialog._apply_toc_ranges([ChapterRange("第1章", 2, 4)])  # 1〜2枚目はどの章にも入らない
    dialog.merge_check.setChecked(False)
    dialog.chapter_pdf_check.setChecked(True)
    monkeypatch.setattr(dialog.pdf_generator, "generate", lambda *a, **k: None)
    messages = []
    monkeypatch.setattr(
        "src.ui.chapter_dialog.QMessageBox.information",
        lambda _parent, _title, text: messages.append(text),
    )
    monkeypatch.setattr("src.utils.notification.send_notification", lambda *a, **k: None)
    monkeypatch.setattr("src.ui.chapter_dialog.subprocess.Popen", lambda *a, **k: None)
    monkeypatch.setattr(dialog, "accept", lambda: None)

    dialog._export_pdfs()

    assert all(p.exists() for p in paths)
    assert "1, 2" in messages[0]


def test_merged_export_still_cleans_images_when_not_keeping(qapp, monkeypatch, tmp_path):
    """全ページ結合PDFを出すときは、従来どおり元画像を削除する"""
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    paths = []
    for i in range(3):
        p = images_dir / f"page_{i + 1:03d}.png"
        Image.new("RGB", (50, 50), "white").save(p, "PNG")
        paths.append(p)

    dialog = ChapterDialog(paths, tmp_path, keep_images=False)
    dialog.merge_check.setChecked(True)
    monkeypatch.setattr(dialog.pdf_generator, "generate", lambda *a, **k: None)
    monkeypatch.setattr("src.utils.notification.send_notification", lambda *a, **k: None)
    monkeypatch.setattr("src.ui.chapter_dialog.subprocess.Popen", lambda *a, **k: None)
    monkeypatch.setattr(dialog, "accept", lambda: None)

    dialog._export_pdfs()

    assert not images_dir.exists()


def test_merged_export_keeps_images_excluded_from_pdf(qapp, monkeypatch, tmp_path):
    """PDFの対象から外した画像(重複停止の分など)が images にあれば、結合PDFでも消さない"""
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    paths = []
    for i in range(4):
        p = images_dir / f"page_{i + 1:03d}.png"
        Image.new("RGB", (50, 50), "white").save(p, "PNG")
        paths.append(p)

    dialog = ChapterDialog(paths[:2], tmp_path, keep_images=False)  # 3,4枚目は対象外
    dialog.merge_check.setChecked(True)
    monkeypatch.setattr(dialog.pdf_generator, "generate", lambda *a, **k: None)
    monkeypatch.setattr("src.utils.notification.send_notification", lambda *a, **k: None)
    monkeypatch.setattr("src.ui.chapter_dialog.subprocess.Popen", lambda *a, **k: None)
    monkeypatch.setattr(dialog, "accept", lambda: None)

    dialog._export_pdfs()

    assert all(p.exists() for p in paths)
