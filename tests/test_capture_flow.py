# tests/test_capture_flow.py
"""キャプチャループ(撮影→ページ送り→完了)の挙動テスト"""

from unittest.mock import patch

import pytest
from PIL import Image
from PyQt6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

TARGET = {
    "id": 42, "name": "本", "owner": "Kindle", "pid": 12345,
    "bounds": {"x": 0, "y": 0, "width": 400, "height": 600},
}


@pytest.fixture
def capture_env(tmp_path):
    """外部依存(画面・キー送信・ダイアログ)を差し替えた MainWindow"""
    with patch("src.ui.main_window.WindowManager") as wm_cls, \
         patch("src.ui.main_window.Screenshot") as ss_cls, \
         patch("src.ui.main_window.PageNavigator") as nav_cls, \
         patch("src.ui.chapter_dialog.ChapterDialog") as dialog_cls, \
         patch("src.utils.notification.send_notification"), \
         patch("src.ui.main_window.QTimer.singleShot"):
        wm = wm_cls.return_value
        wm.get_window_list.return_value = [TARGET]
        wm.get_window_by_id.return_value = TARGET
        wm.get_content_bounds.side_effect = lambda b: b
        wm.frontmost_pid.return_value = TARGET["pid"]
        wm.frontmost_window_id.return_value = TARGET["id"]

        ss = ss_cls.return_value
        counter = {"n": 0}

        def fake_capture(*_args):
            counter["n"] += 1
            return Image.new("RGB", (40, 60), color=(counter["n"] * 20 % 256, 0, 0))

        ss.capture_region.side_effect = fake_capture
        ss.save_image.side_effect = lambda image, path: image.save(path, "PNG")

        from src.ui.main_window import MainWindow
        window = MainWindow()
        window.path_edit.setText(str(tmp_path))
        yield {
            "window": window, "wm": wm, "ss": ss,
            "nav": nav_cls.return_value, "dialog_cls": dialog_cls,
        }
        window.close()


def test_finish_early_then_stale_timer_opens_dialog_once(capture_env):
    """途中終了後に予約済みの撮影タイマーが発火しても、完了処理は1回だけ"""
    window = capture_env["window"]
    window.page_spin.setValue(10)
    window._start_capture()
    window._capture_page()  # 1ページ目
    window._finish_early()
    window._capture_page()  # 途中終了前に予約されていたタイマーの発火

    assert capture_env["dialog_cls"].call_count == 1


def test_stale_timer_after_restart_does_nothing(capture_env):
    """途中終了→再開始の後、前回の予約が発火しても撮影は増えない"""
    from src.ui.main_window import QTimer
    window = capture_env["window"]
    window._start_capture()
    stale_callback = QTimer.singleShot.call_args[0][1]
    window._finish_early()
    window._start_capture()
    before = capture_env["ss"].capture_region.call_count
    stale_callback()
    assert capture_env["ss"].capture_region.call_count == before


def test_capture_uses_latest_window_bounds(capture_env):
    """一覧更新の後にウィンドウが動いても、撮影時点の座標で撮る"""
    moved = {**TARGET, "bounds": {"x": 300, "y": 50, "width": 500, "height": 700}}
    capture_env["wm"].get_window_by_id.return_value = moved
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    capture_env["ss"].capture_region.assert_called_with(300, 50, 500, 700)


def test_start_aborts_when_target_window_is_gone(capture_env):
    """開始時に対象ウィンドウが無くなっていたら、撮影もキー送信も始めない"""
    capture_env["wm"].get_window_by_id.return_value = None
    window = capture_env["window"]
    window._start_capture()
    assert window.is_capturing is False
    capture_env["ss"].capture_region.assert_not_called()


def test_window_gone_mid_capture_stops_and_keeps_pages(capture_env):
    """撮影中に対象ウィンドウが消えたら止め、撮れた分で完了処理をする"""
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    capture_env["wm"].get_window_by_id.return_value = None
    window._capture_page()
    assert window.is_capturing is False
    assert len(window.captured_images) == 1
    assert capture_env["dialog_cls"].call_count == 1


def test_stops_when_same_page_repeats_and_drops_repeats_from_pdf(capture_env):
    """同じ画面が3回続いたら止める。重複分はPDF対象から外すが、画像ファイルは残す"""
    capture_env["ss"].capture_region.side_effect = None
    pages = [Image.new("RGB", (40, 60), c) for c in ("red", "green", "blue", "blue", "blue")]
    capture_env["ss"].capture_region.side_effect = pages
    window = capture_env["window"]
    window.page_spin.setValue(10)
    window._start_capture()
    for _ in range(5):
        window._capture_page()

    assert window.is_capturing is False
    assert len(window.captured_images) == 3  # red, green, blue
    saved = sorted((window.output_dir / "images").glob("*.png"))
    assert len(saved) == 5  # ファイルは消さない
    assert capture_env["dialog_cls"].call_count == 1


def _fire_last_scheduled():
    """最後に予約されたコールバックを発火させる(QTimer.singleShot はパッチ済み)"""
    from src.ui.main_window import QTimer
    QTimer.singleShot.call_args[0][1]()


def test_no_key_press_when_target_is_not_front(capture_env):
    """キー送信前に対象が前面でなく、前面化し直しても戻らなければ、キーを送らず止める"""
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()  # 1ページ目は撮れる
    capture_env["wm"].frontmost_pid.return_value = 999  # 別アプリが前面に
    window._navigate_and_schedule_next()
    _fire_last_scheduled()  # 前面化し直した後の再確認
    # conftest により QMessageBox.question は「いいえ」を返す

    capture_env["nav"].next_page.assert_not_called()
    assert window.is_capturing is False
    assert capture_env["dialog_cls"].call_count == 1


def test_no_capture_when_target_is_not_front(capture_env):
    """撮影前に対象が前面でなければ撮らない"""
    capture_env["wm"].frontmost_pid.return_value = 999
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    _fire_last_scheduled()

    capture_env["ss"].capture_region.assert_not_called()
    assert window.is_capturing is False


def test_resumes_when_target_comes_back_to_front(capture_env):
    """前面化し直して対象が前面に戻れば、そのまま続ける"""
    wm = capture_env["wm"]
    wm.frontmost_pid.side_effect = [999, TARGET["pid"]]
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    _fire_last_scheduled()

    assert capture_env["ss"].capture_region.call_count == 1
    assert window.is_capturing is True


def test_window_selection_locked_during_capture(capture_env):
    """キャプチャ中は対象ウィンドウを切り替えられない"""
    window = capture_env["window"]
    window._start_capture()
    assert window.window_combo.isEnabled() is False
    window._finish_early()
    assert window.window_combo.isEnabled() is True


def test_capture_error_stops_without_crashing(capture_env):
    """撮影に失敗しても例外を漏らさず止め、撮れた分で完了処理をする"""
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    capture_env["ss"].capture_region.side_effect = RuntimeError("画面収録の権限がありません")
    window._capture_page()

    assert window.is_capturing is False
    assert len(window.captured_images) == 1
    assert capture_env["dialog_cls"].call_count == 1


def test_refresh_button_locked_during_capture(capture_env):
    """キャプチャ中はウィンドウ一覧の更新もできない"""
    window = capture_env["window"]
    window._start_capture()
    assert window.refresh_btn.isEnabled() is False
    window._finish_early()
    assert window.refresh_btn.isEnabled() is True


def test_no_key_press_when_another_window_of_same_app_is_front(capture_env):
    """同じアプリ(Kindle)の別ウィンドウが前面なら、キーを送らない"""
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    capture_env["wm"].frontmost_window_id.return_value = 777  # 別の本
    window._navigate_and_schedule_next()
    _fire_last_scheduled()

    capture_env["nav"].next_page.assert_not_called()
    assert window.is_capturing is False


def test_custom_region_requires_target_window(capture_env):
    """カスタム領域でも、キーを送る対象ウィンドウが無ければ始めない"""
    from PyQt6.QtCore import QRect
    window = capture_env["window"]
    window.windows = []
    window.window_combo.clear()
    window.custom_area_radio.setChecked(True)
    window.custom_region = QRect(0, 0, 100, 100)
    window._start_capture()
    assert window.is_capturing is False
    capture_env["ss"].capture_region.assert_not_called()


def test_page_turn_error_stops_without_crashing(capture_env):
    """キー送信で例外が出ても漏らさず止め、撮れた分で完了処理をする"""
    window = capture_env["window"]
    window._start_capture()
    window._capture_page()
    capture_env["nav"].next_page.side_effect = RuntimeError("FailSafeException")
    window._navigate_and_schedule_next()

    assert window.is_capturing is False
    assert capture_env["dialog_cls"].call_count == 1


def test_area_mode_locked_during_capture(capture_env):
    """キャプチャ中は撮影領域の設定を変えられない"""
    window = capture_env["window"]
    window._start_capture()
    assert window.window_area_radio.isEnabled() is False
    assert window.custom_area_radio.isEnabled() is False
    assert window.select_region_btn.isEnabled() is False
    window._finish_early()
    assert window.window_area_radio.isEnabled() is True
    assert window.custom_area_radio.isEnabled() is True


def test_gradual_change_is_not_treated_as_repeats(capture_env):
    """1枚ずつは差が小さくても、最初の画面から変わっていれば重複とみなさない"""
    pages = [Image.new("RGB", (40, 60), (v, v, v)) for v in (0, 255, 240, 225)]
    capture_env["ss"].capture_region.side_effect = pages
    window = capture_env["window"]
    window.page_spin.setValue(10)
    window._start_capture()
    for _ in range(4):
        window._capture_page()

    assert window.is_capturing is True
    assert len(window.captured_images) == 4
