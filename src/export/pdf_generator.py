# src/export/pdf_generator.py
"""PDF生成機能"""

import os
import tempfile
from pathlib import Path
from typing import Callable
import img2pdf
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

_CJK_FONT = "HeiseiKakuGo-W5"
_font_registered = False


def _ensure_font():
    """日本語出力用CIDフォントを一度だけ登録"""
    global _font_registered
    if not _font_registered:
        pdfmetrics.registerFont(UnicodeCIDFont(_CJK_FONT))
        _font_registered = True


class GenerationCancelled(Exception):
    """PDF生成を途中でやめた(on_page から投げる)"""


class PdfGenerator:
    """画像からPDFを生成するクラス"""

    def generate(
        self,
        image_paths: list[Path],
        output_path: Path,
        ocr: bool = False,
        ocr_engine=None,
        on_page: Callable[[int, int], None] | None = None,
    ) -> None:
        """画像リストからPDFを生成。

        ocr=Trueのとき、各ページに見えないテキストレイヤーを重ねた
        検索可能PDFを生成する。ocr=Falseのときは従来通りの画像PDF。
        on_page(済んだ枚数, 全体) は各ページの後に呼ぶ。ここで例外
        (GenerationCancelled など)を投げると中断し、output_path は作らない。
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        # 書きかけのPDFを本来の名前で残さないよう、別名に書いてから置き換える
        fd, part_name = tempfile.mkstemp(
            dir=output_path.parent, prefix=f".{output_path.name}.", suffix=".part"
        )
        os.close(fd)
        part_path = Path(part_name)
        try:
            if not ocr:
                total = len(image_paths)
                for i in range(total):
                    if on_page:
                        on_page(i + 1, total)
                paths_str = [str(p) for p in image_paths]
                with open(part_path, "wb") as f:
                    f.write(img2pdf.convert(paths_str))
            else:
                if ocr_engine is None:
                    from src.export.ocr_engine import VisionOcrEngine
                    ocr_engine = VisionOcrEngine()
                self._generate_with_ocr(image_paths, part_path, ocr_engine, on_page)
            os.replace(part_path, output_path)
        except BaseException:
            if part_path.exists():
                part_path.unlink()
            raise

    def _generate_with_ocr(self, image_paths, output_path, ocr_engine, on_page=None) -> None:
        _ensure_font()
        c = canvas.Canvas(str(output_path))
        total = len(image_paths)
        for index, image_path in enumerate(image_paths):
            with Image.open(image_path) as im:
                px_w, px_h = im.size
                dpi = im.info.get("dpi")
            # dpi があれば(Retina の撮影画像)72dpi 換算の論理サイズにする。
            # 無ければ従来どおり 1px = 1pt
            scale = 72 / float(dpi[0]) if dpi and dpi[0] else 1.0
            width, height = px_w * scale, px_h * scale
            c.setPageSize((width, height))
            c.drawImage(str(image_path), 0, 0, width=width, height=height)

            for box in ocr_engine.recognize(image_path):
                # Vision の boundingBox は正規化(0..1)・左下原点。reportlab の
                # canvas も左下原点なので、Y反転なしで座標がそのまま対応する。
                # テキストは不可視(render mode 3)で描画するため、正確な
                # ベースライン位置はテキスト選択時のハイライト形状に影響する
                # だけで、抽出されるテキスト自体には影響しない。
                x = box.x * width
                y = box.y * height
                font_size = max(box.h * height, 1.0)
                text_obj = c.beginText(x, y)
                text_obj.setFont(_CJK_FONT, font_size)
                text_obj.setTextRenderMode(3)  # 不可視(見た目は画像のまま)
                text_obj.textOut(box.text)
                c.drawText(text_obj)

            c.showPage()
            if on_page:
                on_page(index + 1, total)
        c.save()
