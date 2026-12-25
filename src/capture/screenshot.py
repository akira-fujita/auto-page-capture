"""スクリーンショット撮影機能"""

import os
import subprocess
import tempfile
from pathlib import Path
from PIL import Image

SCREENCAPTURE = "/usr/sbin/screencapture"


class Screenshot:
    """スクリーンショットの撮影と保存を行うクラス"""

    def capture_region(self, x: int, y: int, width: int, height: int) -> Image.Image:
        """指定領域のスクリーンショットを撮影

        座標は画面の論理座標(ポイント)で指定する。macOS の screencapture を
        直接呼ぶので、Retina では物理解像度(例: 2倍)の画像がそのまま返る。
        Pillow の ImageGrab は論理サイズへ縮小してしまい、OCR の精度が落ちる。
        """
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            result = subprocess.run(
                [SCREENCAPTURE, "-x", "-R", f"{x},{y},{width},{height}", tmp],
                capture_output=True,
            )
            if result.returncode != 0 or os.path.getsize(tmp) == 0:
                detail = (result.stderr or b"").decode(errors="replace").strip()
                raise RuntimeError(
                    "スクリーンショットを撮れませんでした。"
                    "システム設定 > プライバシーとセキュリティ > 画面収録 で"
                    f"このアプリ(ターミナル)を許可してください。({detail})"
                )
            with Image.open(tmp) as im:
                im.load()
                image = im.copy()
            # Retina(2倍など)で撮れたら dpi を記録する。PDF化のときに
            # ページを論理サイズ(72dpi 換算)に保つため
            scale = image.width / width if width else 1
            if scale > 1:
                image.info["dpi"] = (72 * scale, 72 * scale)
            return image
        finally:
            os.unlink(tmp)

    def save_image(self, image: Image.Image, path: Path) -> None:
        """画像をファイルに保存"""
        path.parent.mkdir(parents=True, exist_ok=True)
        dpi = image.info.get("dpi")
        if dpi:
            image.save(path, "PNG", dpi=dpi)
        else:
            image.save(path, "PNG")
