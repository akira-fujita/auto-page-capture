# src/capture/page_compare.py
"""2枚のキャプチャが同じページかどうかを判定する"""

from PIL import Image, ImageChops

# 画素ごとの差の最大値(0-255)。これ以下なら同じ画面とみなす。
# 同じページを撮り直した画像はほぼ完全に一致する。一方、文字や図が1つでも
# 違えば、その部分の差は大きく出る。平均で比べると白地の多いページで局所的な
# 違いが薄まり、別ページを同じと誤判定するため、最大値で比べる。
_TOLERANCE = 16


def is_same_page(a: Image.Image, b: Image.Image) -> bool:
    """全画素の差の最大値で、同じ画面かどうかを返す

    ページ送りが効かなかった・本の最後に達した、を見つけるのに使う。
    """
    if a.size != b.size:
        return False
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    return max(high for _low, high in diff.getextrema()) <= _TOLERANCE
