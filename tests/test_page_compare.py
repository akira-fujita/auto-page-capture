# tests/test_page_compare.py
"""同じページかどうかの判定"""

from PIL import Image, ImageDraw

from src.capture.page_compare import is_same_page


def _page(text_rows: int, size=(400, 600)) -> Image.Image:
    im = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(im)
    for i in range(text_rows):
        draw.rectangle((20, 20 + i * 30, 380, 35 + i * 30), fill="black")
    return im


def test_identical_images_are_same_page():
    assert is_same_page(_page(10), _page(10)) is True


def test_different_pages_are_not_same():
    assert is_same_page(_page(10), _page(14)) is False


def test_different_sizes_are_not_same():
    assert is_same_page(_page(10), _page(10, size=(500, 600))) is False


def test_small_local_change_is_not_same_page():
    """白地の多いページでも、一部に違いがあれば別ページとみなす"""
    a = Image.new("RGB", (1600, 2400), "white")
    b = a.copy()
    ImageDraw.Draw(b).rectangle((800, 1200, 850, 1250), fill="black")
    assert is_same_page(a, b) is False
