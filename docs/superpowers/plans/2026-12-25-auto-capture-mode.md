# おまかせモード Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 最後まで自動で撮影し、OCR 付き結合 PDF を作って、章を自動判定した「既存PDFを分割」画面まで進める。

**Architecture:** 撮影ループ(MainWindow)は既存の「同じ画面3回で停止」に任せ、上限 9999 で回す。完了後は ChapterDialog の代わりに merged.pdf を作り、PdfSplitDialog → PdfTocAnalyzeDialog を自動判定つきで開く。判定はテキスト検出 → (許可時)章扉検出の順。

**Tech Stack:** Python 3.11, PyQt6, reportlab, pypdf, pytest

**Spec:** `docs/superpowers/specs/2026-12-25-auto-capture-mode-design.md`

## Global Constraints

- おまかせモードの既定はオフ。オフなら今の流れ(ページ数指定 → ChapterDialog)は変えない
- 上限ページ数は 9999(`MainWindow.AUTO_MAX_PAGES`)
- 「見つからなければ Claude で章扉を探す」の既定はオン。チェックが同意の代わりで、自動実行時は確認ダイアログを出さない
- テキスト検出が `source="toc"` を返したら章扉検出に進まない
- merged.pdf が作れなかったら元画像を消さない。PDF の対象外の画像が images にあれば消さない
- テストは `arch -arm64 venv/bin/python -m pytest`(tdd-guard 下では my-skills から `-o tdd_guard_project_root` 付きで回す)

## Review Focus

- 1枚も撮れずに止まった → 結合 PDF も分割画面も出さない(Task 5 のテスト)
- OCR 中にキャンセル → 途中の PDF を残さず、画像は残し、分割画面に進まない(Task 1, 5)
- テキストも章扉も見つからない/Claude 不許可 → 1回だけ案内を出し、手動入力できる状態で残る(Task 3)
- 重複停止で PDF から外した画像がある状態で「画像を残さない」 → 画像を消さない(Task 2, 5)
- テキスト検出が目次の印字ページだけ → アンカー確認を促し、Claude には送らない(Task 3)

---

### Task 1: PdfGenerator の進捗通知と途中キャンセル

**Files:** Modify `src/export/pdf_generator.py` / Test `tests/test_pdf_generator.py`

**Interfaces:**
- Produces: `class GenerationCancelled(Exception)`、`PdfGenerator.generate(image_paths, output_path, ocr=False, ocr_engine=None, on_page: Callable[[int, int], None] | None = None) -> None`。`on_page(done, total)` を各ページの後に呼ぶ(OCR あり・なし両方)。`on_page` が例外を投げたら中断し、`output_path` は作らない(`.part` に書いてから `os.replace`)

- [ ] テスト `test_on_page_reports_progress`: 3枚で `[(1,3),(2,3),(3,3)]` を受け取る(ocr=True, FakeOcrEngine)
- [ ] テスト `test_cancel_leaves_no_output`: 2ページ目で `GenerationCancelled` を投げると例外が伝わり、`output_path` も `.part` も残らない
- [ ] 失敗を確認 → 実装 → 全テスト通過

### Task 2: 対象外画像の判定を FileManager に寄せる

**Files:** Modify `src/export/file_manager.py`, `src/ui/chapter_dialog.py` / Test `tests/test_file_manager.py`

**Interfaces:**
- Produces: `FileManager.images_not_in(output_dir: Path, paths: list[Path]) -> list[Path]`(images/*.png のうち paths に無いもの、名前順)。ChapterDialog の `_images_not_in_list` はこれを使う

- [ ] テスト `test_images_not_in_lists_extra_images`: 4枚中2枚を渡すと残り2枚を返す。images が無ければ `[]`
- [ ] 実装し、既存の chapter_dialog テストが通ることを確認

### Task 3: PdfTocAnalyzeDialog の自動判定

**Files:** Modify `src/ui/pdf_toc_analyze_dialog.py` / Test `tests/test_pdf_toc_analyze_dialog.py`

**Interfaces:**
- Produces: `run_auto_detect(allow_cover: bool) -> str`(戻り値 `"text"|"toc"|"cover"|"none"`)、`start_auto_detect(allow_cover: bool) -> None`(`QTimer.singleShot(0, ...)` で `run_auto_detect` を予約)。`_run_text_detect(quiet: bool = False) -> str`、`_run_cover_detect(confirm: bool = True) -> None` に引数を足す(既定は今の挙動)

- [ ] テスト `test_auto_detect_uses_text_first`: テキスト検出で見つかれば `"text"`、章扉検出は呼ばれない
- [ ] テスト `test_auto_detect_falls_back_to_cover_without_confirm`: テキスト層なし・allow=True → `QMessageBox.question` を呼ばずに章扉検出し `"cover"`
- [ ] テスト `test_auto_detect_without_cover_permission_reports_once`: テキストなし・allow=False → `"none"`、information が1回
- [ ] テスト `test_auto_detect_toc_only_does_not_send_to_claude`: source="toc" → `"toc"`、章扉検出は呼ばれない
- [ ] 実装 → 全テスト通過

### Task 4: PdfSplitDialog の出力先と自動判定

**Files:** Modify `src/ui/pdf_split_dialog.py` / Test `tests/test_pdf_split_dialog.py`

**Interfaces:**
- Consumes: Task 3 の `start_auto_detect`
- Produces: `PdfSplitDialog(pdf_path, parent=None, output_dir: Path | None = None, auto_detect: bool = False, allow_cover_detect: bool = False)`。`output_dir` は出力先欄の既定値。`auto_detect=True` なら構築後に `_open_toc_analyze(auto=True)` を `QTimer.singleShot(0)` で予約し、解析ダイアログの `start_auto_detect(allow_cover_detect)` を呼んでから `exec()`

- [ ] テスト `test_output_dir_defaults_to_given_dir`
- [ ] テスト `test_auto_open_starts_detection_with_permission`: `_open_toc_analyze(auto=True)` が Fake の `start_auto_detect(True)` を呼び、selected_ranges を行に反映する
- [ ] 実装 → 全テスト通過

### Task 5: MainWindow のおまかせモード

**Files:** Modify `src/ui/main_window.py` / Test `tests/test_capture_flow.py`

**Interfaces:**
- Consumes: Task 1〜4
- Produces: `auto_mode_check`、`claude_cover_check`、`status_label`、`AUTO_MAX_PAGES = 9999`、`_run_auto_pipeline()`、`_generate_merged_with_progress(path: Path) -> bool`

- [ ] テスト `test_auto_mode_disables_page_count`: オンで page_spin 無効・claude_cover_check 有効、オフで逆
- [ ] テスト `test_auto_mode_runs_until_repeats_then_opens_split_dialog`: 撮影 A,B,C,C,C → 3枚で merged.pdf を生成(PdfGenerator を差し替え、ocr=True)し、PdfSplitDialog を `output_dir=出力フォルダ, auto_detect=True, allow_cover_detect=True` で開く。ChapterDialog は開かない
- [ ] テスト `test_auto_mode_generation_cancel_keeps_images_and_skips_split`
- [ ] テスト `test_auto_mode_no_pages_does_nothing`: 1枚目で撮影失敗 → PdfGenerator も PdfSplitDialog も呼ばれない
- [ ] テスト `test_auto_mode_keeps_excluded_images_even_when_not_keeping`
- [ ] 実装 → 全テスト通過 → README に使い方を追記
