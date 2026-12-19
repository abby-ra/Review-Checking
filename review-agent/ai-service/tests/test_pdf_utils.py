import base64
from pathlib import Path

from app.pdf_utils import load_pdf, render_page_images

SAMPLE = Path(__file__).parent / "sample" / "sample_cb_submission.pdf"


def test_pdf_pages_render_only_when_requested(tmp_path):
    pages = load_pdf(str(SAMPLE), str(tmp_path))
    drawing_page = pages[8]

    assert len(pages) == 25
    assert not Path(drawing_page.image_path).exists()
    assert not hasattr(drawing_page, "images_b64")

    images = render_page_images(drawing_page)

    assert len(images) == 3
    assert Path(drawing_page.image_path).is_file()
    assert base64.b64decode(images[0]).startswith(b"\x89PNG\r\n\x1a\n")


def test_text_page_rendering_does_not_add_drawing_tiles(tmp_path):
    pages = load_pdf(str(SAMPLE), str(tmp_path))
    text_page = next(page for page in pages if len(page.text.strip()) >= 200)

    images = render_page_images(text_page, split_drawing=False)

    assert len(images) == 1
    assert Path(text_page.image_path).is_file()
