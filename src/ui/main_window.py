# src/ui/main_window.py
"""メイン画面UI"""

from pathlib import Path
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QSpinBox, QSlider,
    QRadioButton, QButtonGroup, QCheckBox, QLineEdit,
    QFileDialog, QProgressBar, QMessageBox, QGroupBox, QProgressDialog,
    QApplication,
)
from PyQt6.QtCore import Qt, QTimer, QRect
from src.capture.window_manager import WindowManager, WindowInfo
from src.capture.screenshot import Screenshot
from src.capture.page_navigator import PageNavigator, Direction
from src.capture.page_compare import is_same_page
from src.export.file_manager import FileManager
from src.export.pdf_generator import PdfGenerator, GenerationCancelled


class MainWindow(QMainWindow):
    """メインウィンドウ"""

    # 直前と同じ画面がこの回数続いたら止める(=同じ画面が3回並んだら)
    MAX_SAME_REPEATS = 2
    # おまかせモードの撮影上限。実際は同じ画面が続いたところで止まる
    AUTO_MAX_PAGES = 9999

    def __init__(self):
        super().__init__()
        self.window_manager = WindowManager()
        self.screenshot = Screenshot()
        self.page_navigator = PageNavigator()
        self.file_manager = FileManager()
        self.pdf_generator = PdfGenerator()

        self.windows: list[WindowInfo] = []
        self.captured_images: list[Path] = []
        self.is_capturing = False
        self.current_page = 0
        self.total_pages = 0
        self.output_dir: Path | None = None
        self.custom_region: QRect | None = None  # カスタム領域
        # キャプチャ実行ごとの番号。古いタイマーの発火を見分けるのに使う
        self._session = 0

        self._init_ui()
        self._refresh_windows()

    def _init_ui(self):
        """UIを初期化"""
        self.setWindowTitle("Kindle Page Capture")
        self.setMinimumWidth(450)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # ウィンドウ選択
        window_group = QGroupBox("対象ウィンドウ")
        window_layout = QHBoxLayout(window_group)
        self.window_combo = QComboBox()
        self.window_combo.setMinimumWidth(250)
        self.refresh_btn = QPushButton("更新")
        self.refresh_btn.clicked.connect(self._refresh_windows)
        window_layout.addWidget(self.window_combo)
        window_layout.addWidget(self.refresh_btn)
        layout.addWidget(window_group)

        # キャプチャ領域
        area_group = QGroupBox("キャプチャ領域")
        area_layout = QVBoxLayout(area_group)

        # 領域選択ラジオボタン
        self.area_group = QButtonGroup()
        self.window_area_radio = QRadioButton("ウィンドウ全体（タイトルバー除く）")
        self.custom_area_radio = QRadioButton("カスタム領域")
        self.window_area_radio.setChecked(True)
        self.area_group.addButton(self.window_area_radio)
        self.area_group.addButton(self.custom_area_radio)
        area_layout.addWidget(self.window_area_radio)

        # カスタム領域選択行
        custom_layout = QHBoxLayout()
        custom_layout.addWidget(self.custom_area_radio)
        self.select_region_btn = QPushButton("領域を選択...")
        self.select_region_btn.clicked.connect(self._select_region)
        self.select_region_btn.setEnabled(False)
        custom_layout.addWidget(self.select_region_btn)
        self.region_info_label = QLabel("")
        self.region_info_label.setStyleSheet("color: #666;")
        custom_layout.addWidget(self.region_info_label)
        custom_layout.addStretch()
        area_layout.addLayout(custom_layout)

        # ラジオボタン変更時の処理
        self.custom_area_radio.toggled.connect(self._on_area_mode_changed)

        layout.addWidget(area_group)

        # キャプチャ設定
        settings_group = QGroupBox("キャプチャ設定")
        settings_layout = QVBoxLayout(settings_group)

        # ページ数
        page_layout = QHBoxLayout()
        page_layout.addWidget(QLabel("ページ数:"))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, 9999)
        self.page_spin.setValue(10)
        page_layout.addWidget(self.page_spin)
        page_layout.addWidget(QLabel("ページ"))
        page_layout.addStretch()
        settings_layout.addLayout(page_layout)

        # おまかせモード: 最後まで撮影 → 結合PDF → 章を判定した分割画面
        self.auto_mode_check = QCheckBox("おまかせモード（最後まで撮影して章を判定）")
        self.auto_mode_check.setToolTip(
            "本の最後まで撮影し、同じ画面が続いたら止めます。\n"
            "続けて OCR 付きの結合PDFを作り、章を自動判定した分割画面を開きます。"
        )
        self.auto_mode_check.toggled.connect(self._on_auto_mode_toggled)
        settings_layout.addWidget(self.auto_mode_check)
        self.claude_cover_check = QCheckBox(
            "文字から章が見つからなければ Claude で章扉を探す（ページ画像を Claude に送ります）"
        )
        self.claude_cover_check.setChecked(True)
        self.claude_cover_check.setEnabled(False)
        settings_layout.addWidget(self.claude_cover_check)

        # ページ送り方向
        direction_layout = QHBoxLayout()
        direction_layout.addWidget(QLabel("ページ送り方向:"))
        self.direction_group = QButtonGroup()
        self.right_radio = QRadioButton("→ 右")
        self.left_radio = QRadioButton("← 左")
        self.up_radio = QRadioButton("↑ 上")
        self.down_radio = QRadioButton("↓ 下")
        self.right_radio.setChecked(True)
        self.direction_group.addButton(self.right_radio)
        self.direction_group.addButton(self.left_radio)
        self.direction_group.addButton(self.up_radio)
        self.direction_group.addButton(self.down_radio)
        direction_layout.addWidget(self.right_radio)
        direction_layout.addWidget(self.left_radio)
        direction_layout.addWidget(self.up_radio)
        direction_layout.addWidget(self.down_radio)
        direction_layout.addStretch()
        settings_layout.addLayout(direction_layout)

        # キャプチャ間隔
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("キャプチャ間隔:"))
        self.interval_slider = QSlider(Qt.Orientation.Horizontal)
        self.interval_slider.setRange(5, 30)  # 0.5秒〜3.0秒
        self.interval_slider.setValue(10)  # 1.0秒
        self.interval_slider.valueChanged.connect(self._update_interval_label)
        self.interval_label = QLabel("1.0秒")
        interval_layout.addWidget(self.interval_slider)
        interval_layout.addWidget(self.interval_label)
        settings_layout.addLayout(interval_layout)

        layout.addWidget(settings_group)

        # 出力設定
        output_group = QGroupBox("出力設定")
        output_layout = QVBoxLayout(output_group)

        self.keep_images_check = QCheckBox("元の画像ファイルも保存する")
        self.keep_images_check.setChecked(True)
        output_layout.addWidget(self.keep_images_check)

        path_layout = QHBoxLayout()
        path_layout.addWidget(QLabel("保存先:"))
        self.path_edit = QLineEdit(str(Path.home() / "Desktop" / "captures"))
        browse_btn = QPushButton("参照...")
        browse_btn.clicked.connect(self._browse_directory)
        path_layout.addWidget(self.path_edit)
        path_layout.addWidget(browse_btn)
        output_layout.addLayout(path_layout)

        layout.addWidget(output_group)

        # ツール
        tool_group = QGroupBox("ツール")
        tool_layout = QHBoxLayout(tool_group)
        pdf_split_btn = QPushButton("既存PDFを分割...")
        pdf_split_btn.clicked.connect(self._open_pdf_split)
        tool_layout.addWidget(pdf_split_btn)
        layout.addWidget(tool_group)

        # ボタン
        button_layout = QHBoxLayout()
        self.start_btn = QPushButton("キャプチャ開始")
        self.start_btn.clicked.connect(self._toggle_capture)
        self.finish_btn = QPushButton("ここまでで完了")
        self.finish_btn.clicked.connect(self._finish_early)
        self.finish_btn.setEnabled(False)
        button_layout.addWidget(self.start_btn)
        button_layout.addWidget(self.finish_btn)
        layout.addLayout(button_layout)

        # プログレスバー
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("")
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)

        # 注意事項
        self.warning_label = QLabel(
            "⚠️ キャプチャ中の注意:\n"
            "• 対象ウィンドウを動かさないでください\n"
            "• 他のウィンドウを前面に出さないでください"
        )
        self.warning_label.setStyleSheet("color: #666; font-size: 11px;")
        self.warning_label.setVisible(False)
        layout.addWidget(self.warning_label)

        layout.addStretch()

    def _refresh_windows(self):
        """ウィンドウ一覧を更新"""
        self.windows = self.window_manager.get_window_list()
        self.window_combo.clear()
        kindle_index = -1
        for i, w in enumerate(self.windows):
            display = f"{w['owner']} - {w['name']}"
            self.window_combo.addItem(display)
            if kindle_index < 0 and "Kindle" in w['owner']:
                kindle_index = i
        if kindle_index >= 0:
            self.window_combo.setCurrentIndex(kindle_index)

    def _update_interval_label(self, value: int):
        """間隔ラベルを更新"""
        seconds = value / 10
        self.interval_label.setText(f"{seconds:.1f}秒")

    def _browse_directory(self):
        """保存先ディレクトリを選択"""
        path = QFileDialog.getExistingDirectory(self, "保存先を選択")
        if path:
            self.path_edit.setText(path)

    def _on_area_mode_changed(self, checked: bool):
        """領域モードが変更された"""
        self.select_region_btn.setEnabled(checked)
        if not checked:
            self.custom_region = None
            self.region_info_label.setText("")

    def _select_region(self):
        """領域選択オーバーレイを表示"""
        from src.ui.region_selector import RegionSelector

        self.hide()  # メインウィンドウを一時的に隠す
        QTimer.singleShot(200, self._show_region_selector)

    def _show_region_selector(self):
        """領域セレクターを表示"""
        from src.ui.region_selector import RegionSelector

        self.region_selector = RegionSelector()
        self.region_selector.region_selected.connect(self._on_region_selected)
        self.region_selector.selection_cancelled.connect(self._on_region_cancelled)
        self.region_selector.show()

    def _on_region_selected(self, rect: QRect):
        """領域が選択された"""
        self.custom_region = rect
        self.region_info_label.setText(f"{rect.width()} x {rect.height()} px")
        self.show()
        self.activateWindow()

    def _on_region_cancelled(self):
        """領域選択がキャンセルされた"""
        self.show()
        self.activateWindow()

    def _get_selected_direction(self) -> Direction:
        """選択中のページ送り方向を返す"""
        if self.left_radio.isChecked():
            return Direction.LEFT
        if self.up_radio.isChecked():
            return Direction.UP
        if self.down_radio.isChecked():
            return Direction.DOWN
        return Direction.RIGHT

    def _toggle_capture(self):
        """キャプチャ開始/停止を切り替え"""
        if not self.is_capturing:
            self._start_capture()

    def _start_capture(self):
        """キャプチャを開始"""
        # カスタム領域モードで領域未選択の場合
        if self.custom_area_radio.isChecked() and not self.custom_region:
            QMessageBox.warning(self, "エラー", "キャプチャ領域を選択してください")
            return

        # ウィンドウモードでウィンドウ未選択の場合
        if self.window_area_radio.isChecked() and not self.windows:
            QMessageBox.warning(self, "エラー", "ウィンドウが選択されていません")
            return

        idx = self.window_combo.currentIndex()
        # カスタム領域でもページ送りのキーは対象ウィンドウへ送るので、選択は必須
        if not (0 <= idx < len(self.windows)):
            QMessageBox.warning(
                self, "エラー", "ページ送りのキーを送る対象ウィンドウを選んでください"
            )
            return

        # 一覧を更新した後に本を開いた・ウィンドウを動かした場合に備えて取り直す
        if self._refresh_target_window() is None:
            QMessageBox.warning(
                self, "エラー",
                "対象ウィンドウが見つかりません。\n"
                "Kindle で本を開いてから「更新」を押し、選び直してください。"
            )
            return

        self.is_capturing = True
        self._session += 1
        self.current_page = 0
        self.total_pages = (
            self.AUTO_MAX_PAGES if self.auto_mode_check.isChecked() else self.page_spin.value()
        )
        self.captured_images = []
        self._repeat_anchor = None
        self._repeat_count = 0

        # 方向を設定
        self.page_navigator.set_direction(self._get_selected_direction())

        # 出力ディレクトリを作成
        self.file_manager.base_path = Path(self.path_edit.text())
        self.output_dir = self.file_manager.create_output_directory("kindle_capture")

        # UI更新(実行中は対象ウィンドウを切り替えさせない)
        self._set_settings_locked(True)
        self.start_btn.setEnabled(False)
        self.finish_btn.setEnabled(True)
        if self.auto_mode_check.isChecked():
            # 終わりが分からないので、割合でなく撮れた枚数を出す
            self.progress_bar.setRange(0, 0)
            self.status_label.setText("0 ページ撮影済み")
            self.status_label.setVisible(True)
        else:
            self.progress_bar.setRange(0, self.total_pages)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.warning_label.setVisible(True)

        # 対象ウィンドウをフォアグラウンドに
        self._bring_target_to_front()

        # 少し待ってからキャプチャ開始
        self._schedule(500, self._capture_page)

    def _schedule(self, ms: int, callback):
        """今回のキャプチャ実行に紐づけてコールバックを予約する

        途中終了や再開始の後に古い予約が発火しても、何もしない。
        """
        session = self._session

        def fire():
            if self.is_capturing and session == self._session:
                callback()

        QTimer.singleShot(ms, fire)

    def _capture_page(self):
        """1ページをキャプチャ"""
        if not self.is_capturing:
            # 途中終了済み。完了処理は _finish_early が済ませている
            return
        if self.current_page >= self.total_pages:
            self._finish_capture()
            return
        # 他のアプリや通知が重なった画面を撮らないよう、前面を確かめてから撮る
        self._run_when_target_front(self._capture_current_page)

    def _capture_current_page(self):
        """対象が前面にある前提で、いまの画面を1枚撮って保存する"""
        # 対象ウィンドウを取り直す(撮影の直前に最新の座標を使うため)
        window = self._refresh_target_window()
        if window is None:
            self._stop_with_message(
                "対象ウィンドウが見つからなくなったため、ここまでで止めました。"
            )
            return

        # キャプチャ領域を決定
        if self.custom_area_radio.isChecked() and self.custom_region:
            # カスタム領域を使用
            x = self.custom_region.x()
            y = self.custom_region.y()
            width = self.custom_region.width()
            height = self.custom_region.height()
        else:
            # ウィンドウのコンテンツ領域を使用
            bounds = self.window_manager.get_content_bounds(window["bounds"])
            x = bounds["x"]
            y = bounds["y"]
            width = bounds["width"]
            height = bounds["height"]

        # スクリーンショット撮影・保存
        # (Qt のスロットで例外が漏れるとアプリごと落ち、撮れた分も失うため捕まえる)
        try:
            image = self.screenshot.capture_region(x, y, width, height)
            path = self.file_manager.get_image_path(self.output_dir, self.current_page + 1)
            self.screenshot.save_image(image, path)
        except Exception as e:
            self._stop_with_message(f"撮影・保存に失敗したため止めました。\n{e}")
            return
        self.captured_images.append(path)

        self.current_page += 1
        self.progress_bar.setValue(self.current_page)
        self.status_label.setText(f"{self.current_page} ページ撮影済み")

        # 本の最後に達した・ページ送りが効いていない、を見つける
        # 比べる相手は「同じ画面が続き始めた最初の1枚」。直前の1枚と比べると、
        # 少しずつ変わる画面を同じと見なし続けてしまう
        if self._repeat_anchor is not None and is_same_page(self._repeat_anchor, image):
            self._repeat_count += 1
        else:
            self._repeat_count = 0
            self._repeat_anchor = image
        if self._repeat_count >= self.MAX_SAME_REPEATS:
            repeats = self._repeat_count
            del self.captured_images[-repeats:]
            self._stop_at_end_of_book(
                f"同じ画面が{repeats + 1}回続いたため止めました。"
                "本の最後に達したか、ページ送りが効いていません。\n"
                f"重なった{repeats}枚はPDFの対象から外しました"
                "(画像ファイルは images フォルダに残っています)。"
            )
            return

        if self.current_page < self.total_pages:
            # 対象ウィンドウをフォアグラウンドに戻す
            self._bring_target_to_front()
            # フォーカス移動を待ってからページ送り
            self._schedule(200, self._navigate_and_schedule_next)
        else:
            self._finish_capture()

    def _set_settings_locked(self, locked: bool):
        """キャプチャ中に対象ウィンドウ・撮影領域を変えられないようにする"""
        for widget in (
            self.window_combo, self.refresh_btn,
            self.window_area_radio, self.custom_area_radio, self.auto_mode_check,
        ):
            widget.setEnabled(not locked)
        auto = self.auto_mode_check.isChecked()
        self.page_spin.setEnabled(not locked and not auto)
        self.claude_cover_check.setEnabled(not locked and auto)
        # 領域選択ボタンは「カスタム領域」が選ばれているときだけ使える
        self.select_region_btn.setEnabled(
            not locked and self.custom_area_radio.isChecked()
        )

    def _refresh_target_window(self) -> WindowInfo | None:
        """選択中のウィンドウをIDで取り直し、一覧の情報も最新にする"""
        idx = self.window_combo.currentIndex()
        if not (0 <= idx < len(self.windows)):
            return None
        latest = self.window_manager.get_window_by_id(self.windows[idx]["id"])
        if latest is not None:
            self.windows[idx] = latest
        return latest

    def _stop_with_message(self, message: str):
        """キャプチャを止め、理由を伝えてから撮れた分で完了処理をする"""
        self.is_capturing = False
        QMessageBox.warning(self, "キャプチャを停止しました", message)
        self._finish_capture()

    def _stop_at_end_of_book(self, message: str):
        """同じ画面が続いて止まったとき。おまかせモードではこれが普通の終わり方なので、
        OK 待ちの警告を出さずにそのまま先へ進む"""
        if self.auto_mode_check.isChecked():
            self.is_capturing = False
            self._finish_capture()
        else:
            self._stop_with_message(message)

    def _bring_target_to_front(self):
        """対象ウィンドウをフォアグラウンドに移動"""
        idx = self.window_combo.currentIndex()
        if idx >= 0 and idx < len(self.windows):
            self.window_manager.bring_to_front(self.windows[idx]["pid"])

    def _target_is_front(self) -> bool:
        """対象アプリが前面にあり、そのアプリの一番手前が対象ウィンドウか"""
        idx = self.window_combo.currentIndex()
        if not (0 <= idx < len(self.windows)):
            return False
        target = self.windows[idx]
        if self.window_manager.frontmost_pid() != target["pid"]:
            return False
        # 同じアプリの別ウィンドウ(Kindle の別の本など)が手前なら送らない
        return self.window_manager.frontmost_window_id(target["pid"]) == target["id"]

    def _run_when_target_front(self, action, retried: bool = False):
        """対象アプリが前面にあるときだけ action を実行する

        前面でなければ1回だけ前面化し直して確かめる。それでも戻らなければ、
        撮影もキー送信もせずに続けるか終えるかを尋ねる(別アプリへキーを送らないため)。
        """
        if self._target_is_front():
            action()
            return
        if not retried:
            self._bring_target_to_front()
            self._schedule(300, lambda: self._run_when_target_front(action, retried=True))
            return
        answer = QMessageBox.question(
            self,
            "対象ウィンドウが前面にありません",
            "対象のウィンドウを前面に出せませんでした。\n"
            "Kindle を前面に戻して続けますか？\n"
            "「いいえ」を選ぶと、撮れた分で終えます。",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._bring_target_to_front()
            self._schedule(500, lambda: self._run_when_target_front(action, retried=True))
        else:
            self.is_capturing = False
            self._finish_capture()

    def _navigate_and_schedule_next(self):
        """ページ送りして次のキャプチャをスケジュール"""
        if not self.is_capturing:
            return
        self._run_when_target_front(self._press_next_and_schedule)

    def _press_next_and_schedule(self):
        """次ページのキーを送り、待ち時間の後に撮影を予約する"""
        try:
            self.page_navigator.next_page()
        except Exception as e:
            self._stop_with_message(f"ページ送りに失敗したため止めました。\n{e}")
            return
        interval_ms = self.interval_slider.value() * 100
        self._schedule(interval_ms, self._capture_page)

    def _finish_capture(self):
        """キャプチャ完了処理"""
        self.is_capturing = False
        auto = self.auto_mode_check.isChecked() and bool(self.captured_images)
        if not auto:
            # おまかせモードは結合PDFと分割画面が終わるまでロックしたままにする
            self._set_settings_locked(False)
            self.start_btn.setEnabled(True)
        self.finish_btn.setEnabled(False)
        self.warning_label.setVisible(False)
        self.progress_bar.setVisible(False)
        self.status_label.setVisible(False)

        if self.captured_images:
            # デスクトップ通知
            from src.utils.notification import send_notification
            send_notification(
                "Kindle Page Capture",
                f"キャプチャ完了: {len(self.captured_images)}ページ"
            )

            if auto:
                try:
                    self._run_auto_pipeline(
                        list(self.captured_images), self.output_dir,
                        self.claude_cover_check.isChecked(),
                        self.keep_images_check.isChecked(),
                    )
                finally:
                    self._set_settings_locked(False)
                    self.start_btn.setEnabled(True)
                return

            # 章分割ダイアログを表示
            from src.ui.chapter_dialog import ChapterDialog
            dialog = ChapterDialog(
                self.captured_images,
                self.output_dir,
                self.keep_images_check.isChecked(),
                self
            )
            dialog.exec()

    def _on_auto_mode_toggled(self, checked: bool):
        """おまかせモードではページ数を使わない。Claude の設定はおまかせモード専用"""
        self.page_spin.setEnabled(not checked)
        self.claude_cover_check.setEnabled(checked)

    def _run_auto_pipeline(
        self, images: list[Path], output_dir: Path, allow_cover: bool, keep_images: bool
    ):
        """撮れた画像から OCR 付き結合PDFを作り、章を自動判定する分割画面を開く

        途中で設定が変わっても影響を受けないよう、使う値は引数で固定して受け取る。
        """
        merged_path = output_dir / "merged.pdf"
        if not self._generate_merged_with_progress(images, merged_path):
            return  # 画像は残っているので、既存PDFの分割や再実行で続きができる

        # PDFの対象外(重複で外した分など)の画像がある間は消さない
        if not keep_images and not self.file_manager.images_not_in(output_dir, images):
            self.file_manager.cleanup_images(output_dir)

        from src.ui.pdf_split_dialog import PdfSplitDialog
        dialog = PdfSplitDialog(
            merged_path,
            self,
            output_dir=output_dir,
            auto_detect=True,
            allow_cover_detect=allow_cover,
        )
        dialog.exec()

    def _generate_merged_with_progress(self, images: list[Path], path: Path) -> bool:
        """進捗ダイアログを出しながら OCR 付き結合PDFを作る。できたら True"""
        total = len(images)
        progress = QProgressDialog(
            "文字を読み取って結合PDFを作っています…", "キャンセル", 0, total, self
        )
        progress.setWindowTitle("結合PDFを作成")
        # 作成中にメイン画面を操作させない(再開始などで出力先が入れ替わるのを防ぐ)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        # 最後のページで自動的に閉じると、直前のキャンセルを取りこぼすので自分で閉じる
        progress.setAutoReset(False)
        progress.setAutoClose(False)

        def on_page(done: int, _total: int):
            progress.setValue(done)
            progress.setLabelText(f"文字を読み取って結合PDFを作っています… {done} / {total}")
            QApplication.processEvents()
            if progress.wasCanceled():
                raise GenerationCancelled()

        try:
            self.pdf_generator.generate(images, path, ocr=True, on_page=on_page)
        except GenerationCancelled:
            QMessageBox.information(
                self, "中止しました",
                "結合PDFの作成をやめました。撮影した画像は残っています。\n"
                f"{path.parent / 'images'}",
            )
            return False
        except Exception as e:
            QMessageBox.critical(
                self, "エラー",
                f"結合PDFを作れませんでした。撮影した画像は残っています。\n{e}",
            )
            return False
        finally:
            progress.close()
        return True

    def _finish_early(self):
        """キャプチャをここまでで完了"""
        self.is_capturing = False
        self._finish_capture()

    def _open_pdf_split(self):
        """既存PDFを開いて分割ダイアログを表示"""
        pdf_path, _ = QFileDialog.getOpenFileName(
            self, "分割するPDFを選択", "", "PDF Files (*.pdf)"
        )
        if pdf_path:
            from src.ui.pdf_split_dialog import PdfSplitDialog
            dialog = PdfSplitDialog(Path(pdf_path), self)
            dialog.exec()
