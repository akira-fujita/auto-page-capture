# Kindle Page Capture

Kindleアプリのページを自動キャプチャしてPDFに変換するmacOSデスクトップツール。

A macOS desktop tool that automatically captures Kindle app pages and converts them to PDF.

## 機能 / Features

- **ウィンドウ自動検出** / **Auto window detection** — Kindleウィンドウを自動で検出・選択 / Automatically detects and selects Kindle windows
- **自動ページ送り** / **Auto page turning** — 指定ページ数を自動でキャプチャ / Captures the specified number of pages automatically
- **キャプチャ設定** / **Capture settings** — キャプチャ間隔・ページ送り方向を調整可能 / Adjustable capture interval and page direction
- **カスタム領域選択** / **Custom region selection** — ドラッグで任意のキャプチャ領域を指定（マルチモニター対応） / Drag to select any screen region (multi-monitor support)
- **章分割** / **Chapter splitting** — サムネイル一覧から章の区切りを設定（NotebookLMでの要約に便利） / Set chapter boundaries from thumbnail preview (useful for summarization with NotebookLM)
- **PDF出力** / **PDF export** — 全ページ結合 or 章ごとに分割してPDF出力 / Export as a single merged PDF or split by chapter
- **既存PDF分割** / **PDF splitting** — 既存のPDFファイルを章ごとに分割（開始ページ指定・サムネイルプレビュー付き） / Split existing PDF files into chapters with start page configuration and thumbnail preview
- **デスクトップ通知** / **Desktop notifications** — キャプチャ完了・PDF出力完了時にmacOS通知 / Notifies on capture and export completion
- **テキスト埋め込み (OCR)** / **Embedded text (OCR)** — macOS Visionで認識したテキストレイヤーをPDFに重ねる（NotebookLMの精度向上） / Overlays a Vision-recognized text layer onto the PDF (improves NotebookLM accuracy)
- **目次から章を自動解析** / **Auto chapter detection from TOC** — 目次ページを `claude` CLI に解析させ、章名とページ番号から章の区切り（開始ページ）を自動入力。キャプチャフローと既存PDF分割の両方で使え、印刷ページと実ページのズレはアンカー1点（印刷p.X = キャプチャ/PDF #Y）で補正。前付け（ローマ数字ページ）は自動的に別扱い。既存PDF分割では解析結果を行ごとに選別でき、「章のみ」ボタンで部見出しや参考文献・索引を一括除外して**章のPDFだけ**を出力できる（NotebookLM へのアップロードに便利） / Parse the table-of-contents pages via the `claude` CLI to auto-fill chapter start pages. Works in both the capture flow and the existing-PDF split flow; a one-point page anchor (printed p.X = capture/PDF #Y) bridges printed vs actual page numbers. Front matter (roman-numeral pages) is handled separately, and in the PDF-split flow you can select rows individually — the "章のみ" (chapters-only) button excludes part dividers and back matter so you export only the chapter PDFs (handy for uploading to NotebookLM)
- **おまかせモード** / **Auto mode** — 最後まで撮影→OCR 付き結合PDF→章の自動判定→分割画面までを一続きで行う / Capture to the end, build an OCR'd PDF, detect chapters and open the split screen in one go
- **章扉から章を検出（目次にページ番号が無い本向け）** / **Chapter-cover detection (for books whose TOC has no page numbers)** — Kindleの画面キャプチャPDFなど、目次にページ番号が印字されていない本では目次解析が使えない。全ページをサムネイル格子（コンタクトシート）にして `claude` CLI に渡し、章扉ページそのものを探して**物理ページを直接**得る。アンカー補正は不要。実行前に確認ダイアログが出る（ページ画像が外部に渡り、Claude の利用枠を消費するため）／進捗表示とキャンセルあり / For books like Kindle screen-capture PDFs whose TOC carries no printed page numbers, TOC analysis cannot work. This mode renders every page into thumbnail contact sheets, sends them to the `claude` CLI, and locates the chapter title pages themselves — yielding physical page numbers directly, with no anchor correction. A confirmation dialog always appears first (page images leave your machine and it consumes your Claude quota); progress and cancel are available

## 必要環境 / Requirements

- macOS
- Python 3.10+
- スクリーン録画権限 / Screen recording permission（システム設定 > プライバシーとセキュリティ > 画面収録 / System Settings > Privacy & Security > Screen Recording）
- アクセシビリティ権限 / Accessibility permission（ページ送りのキー送信に必要 / required to send page-turn keys. システム設定 > プライバシーとセキュリティ > アクセシビリティ / System Settings > Privacy & Security > Accessibility）

## インストール / Installation

```bash
git clone <repository-url>
cd auto-page-capture
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 依存ライブラリ / Dependencies

| パッケージ / Package | 用途 / Purpose |
|---|---|
| PyQt6 | GUI |
| pyautogui | スクリーンショット・キー送信 / Screenshot & key input |
| Pillow | 画像処理 / Image processing |
| img2pdf | PDF生成 / PDF generation |
| pypdf | PDF分割 / PDF splitting |
| reportlab | テキストレイヤー付きPDF生成 / Text-layered PDF generation |
| pyobjc-framework-Quartz | macOSウィンドウ管理 / macOS window management |
| pyobjc-framework-Cocoa | macOSアプリ制御 / macOS app control |
| pyobjc-framework-Vision | macOS OCR / macOS OCR |

> **目次自動解析** は `claude` CLI（Claude Code）がインストール済みで、ネットワーク接続があることを前提とします。従量 API 課金は発生せず、サブスクリプション枠で動作します。

## 使い方 / Usage

### ターミナルから起動 / Launch from terminal

```bash
source venv/bin/activate
python main.py
```

### macOSアプリとして起動 / Launch as macOS app

アイコンクリックで起動できる `.app` バンドルを生成できます。
You can build a `.app` bundle to launch by clicking an icon.

```bash
bash scripts/build_app.sh
```

1. `dist/KindleCapture.app` が生成されます / `dist/KindleCapture.app` will be created
2. Dock にドラッグしてピン留め / Drag to Dock to pin it
3. アイコンをクリックして起動 / Click the icon to launch
4. ソースコードを変更すれば即反映 / Source code changes take effect immediately

**カスタムアイコン / Custom icon:**
`resources/app.png`（1024x1024推奨）または `resources/app.icns` を配置してからビルドしてください。
Place `resources/app.png` (1024x1024 recommended) or `resources/app.icns` before building.

### 基本的な手順 / Basic steps

1. **ウィンドウ選択** / **Select window** — Kindleアプリを開いた状態で起動すると自動選択される / Launch with Kindle open and it auto-selects
2. **キャプチャ設定** / **Configure** — ページ数・送り方向（左/右）・キャプチャ間隔を設定 / Set page count, direction (left/right), and interval
3. **キャプチャ開始** / **Start capture** — 「キャプチャ開始」をクリック / Click the start button
4. **章分割（任意）** / **Split chapters (optional)** — キャプチャ完了後、サムネイルをクリックして章を区切る / After capture, click thumbnails to mark chapter boundaries
5. **PDF出力** / **Export PDF** — 全ページ結合 or 章ごとのPDFを出力 / Export as merged or per-chapter PDFs
   - デフォルトで「テキストを埋め込む (OCR)」オプションが有効（macOS Visionで認識したテキストレイヤーをPDFに追加） / The "テキストを埋め込む (OCR)" option is enabled by default (adds Vision-recognized text layer to PDF)

### おまかせモード / Auto mode

本の最後まで撮影し、章の区切りを自動で判定した分割画面まで進めます。ページ数を数えて入力する必要はありません。
Captures to the end of the book and opens the split screen with chapters already detected. No need to count pages.

1. Kindle で本の1ページ目を開き、アプリの「更新」で対象ウィンドウを選ぶ / Open page 1 of the book in Kindle and select its window
2. ページ送り方向を設定し、「おまかせモード」にチェックを入れて「キャプチャ開始」 / Set the page direction, check "おまかせモード" and start
3. 同じ画面が3回続いたら撮影が止まり、OCR 付きの `merged.pdf` を作る（キャンセル可） / Capture stops when the same screen repeats 3 times; an OCR'd `merged.pdf` is built (cancellable)
4. 分割画面と解析画面が開き、章を自動判定する。まず OCR の文字から「第N章」などの見出しを探し（手元で完結・無料）、見つからなければ Claude で章扉を探す（「Claude で章扉を探す」がオンのとき。ページ画像が Claude に送られる） / Chapters are detected: first from OCR'd headings (local, free), then by chapter-cover detection via Claude if allowed (page images are sent to Claude)
5. 表で区切りを確かめ（「章のみ」も使える）、「この内容で章を設定」→「PDFを分割」 / Review the table, then apply and split

> 章扉検出で章番号を読み違えることがあるため、出力前に必ず区切りを確認する作りにしています。
> Chapter-cover detection can misread chapter numbers, so the boundaries are always reviewed before export.

### 既存PDFの分割 / Splitting existing PDFs

1. **ツール > 既存PDFを分割...** をクリック / Click **Tools > "既存PDFを分割..."**
2. PDFファイルを選択 / Select a PDF file
3. 章ごとに名前と開始ページを設定 / Set chapter names and start pages
4. 出力先フォルダを指定して「分割実行」 / Choose output folder and click "分割実行"

> 出力先の下に `YYYY-MM-DD_HHMMSS_<元PDF名>/` というサブフォルダが毎回作られ、章ファイルはその中に保存されます（既存ファイルとの衝突を防ぐため）。
> A subfolder `YYYY-MM-DD_HHMMSS_<source-pdf-name>/` is created under the output folder for each split run; chapter files are saved inside it (to avoid overwriting existing files).

### 注意事項 / Notes

- キャプチャ中は対象ウィンドウを動かさないでください / Do not move the target window during capture
- 他のウィンドウを前面に出さないでください / Do not bring other windows to the foreground
- 撮影のたびに対象ウィンドウの位置を取り直します。開始時にウィンドウが見つからない場合は、Kindle で本を開いてから「更新」を押して選び直してください / The target window's position is re-read before every shot. If it cannot be found at start, open the book in Kindle, press "更新" and reselect it
- カスタム領域で撮るときも、ページ送りのキーを送る対象ウィンドウ（Kindle）の選択が必要です / Even in custom-region mode, a target window (Kindle) must be selected to receive page-turn keys
- 撮影とキー送信の前に、対象アプリと対象ウィンドウ（同じアプリの別ウィンドウではないこと）が前面にあるかを確かめます。前面に戻せないときは撮影もキー送信もせず、続けるか終えるかを尋ねます / Before each shot and key press, the app checks that the target app and window (not another window of the same app) are frontmost. If it cannot be brought back, nothing is captured or sent and you are asked whether to continue
- 同じ画面が3回続くと、本の最後に達したかページ送りが効いていないとみなして止めます。重なった分は PDF の対象から外しますが、画像ファイルは `images/` に残ります。ページ数は多めに指定して構いません / Capture stops when the same screen appears 3 times in a row (end of book or page turn not working). The repeats are left out of the PDF but the image files stay in `images/`, so you can set a generous page count
- Retina ディスプレイでは物理解像度のまま保存します（OCR の精度を上げるため。画像の容量は等倍表示の約4倍） / On Retina displays images are saved at physical resolution (better OCR; files are about 4x larger)
- 元画像を残さない設定でも、どの PDF にも入らないページ（章別 PDF だけを出し、前付けが章に含まれない場合など）があれば元画像は削除しません / Even with "keep images" off, source images are not deleted if some pages are not in any exported PDF

## プロジェクト構成 / Project Structure

```
auto-page-capture/
├── main.py                          # エントリーポイント / Entry point
├── scripts/
│   └── build_app.sh                 # .app ビルドスクリプト / .app build script
├── resources/                       # アプリアイコン / App icon (app.png or app.icns)
├── src/
│   ├── capture/
│   │   ├── window_manager.py        # macOSウィンドウ管理 / Window management
│   │   ├── screenshot.py            # スクリーンショット / Screenshot capture
│   │   ├── page_compare.py          # 同じ画面かの判定 / Same-page detection
│   │   └── page_navigator.py        # ページ送り / Page navigation
│   ├── export/
│   │   ├── file_manager.py          # ファイル管理 / File management
│   │   ├── pdf_generator.py         # PDF生成 / PDF generation
│   │   ├── pdf_splitter.py          # PDF分割 / PDF splitting
│   │   ├── ocr_engine.py            # macOS Vision OCR / OCR engine
│   │   ├── toc_analyzer.py          # 目次解析（claude CLI） / TOC analysis
│   │   ├── page_sheet.py            # ページのサムネイル格子画像 / Page contact sheets
│   │   └── chapter_cover_detector.py # 章扉検出（claude CLI） / Chapter-cover detection
│   ├── ui/
│   │   ├── main_window.py           # メインウィンドウ / Main window
│   │   ├── chapter_dialog.py        # 章分割ダイアログ / Chapter splitting dialog
│   │   ├── pdf_split_dialog.py      # PDF分割ダイアログ / PDF split dialog
│   │   ├── toc_analyze_dialog.py    # 目次解析ダイアログ（キャプチャ） / TOC analysis (capture)
│   │   ├── pdf_toc_analyze_dialog.py # 目次解析・章扉検出ダイアログ（既存PDF） / TOC + cover detection (existing PDF)
│   │   └── region_selector.py       # 領域選択オーバーレイ / Region selection overlay
│   └── utils/
│       └── notification.py          # デスクトップ通知 / Desktop notifications
└── tests/                           # テスト / Tests
```

## テスト / Tests

```bash
pytest
```

## ライセンス / License

MIT
