"""PDF -> per-page text + images.

Every page is rendered as an image because vendor drawings (GA, schematics, rating plates)
usually have little or no usable text layer. Large landscape sheets are also split into two
zoomed halves so small notes and dimensions stay readable to the model.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

import pymupdf

MAX_SIDE = 1568          # longest image side sent to the model
MAX_TEXT_CHARS = 8000    # text-layer characters sent per page


@dataclass
class PageData:
    number: int                    # 1-based
    text: str
    width_pt: float
    height_pt: float
    image_path: str                # full-page PNG saved for the UI
    pdf_path: str
    page_index: int

    @property
    def is_drawing_like(self) -> bool:
        landscape = self.width_pt > self.height_pt * 1.15
        big = max(self.width_pt, self.height_pt) > 1000  # bigger than A4 (842 pt)
        sparse = len(self.text.strip()) < 1500
        return (landscape or big) and sparse


def _render(page: pymupdf.Page, clip: pymupdf.Rect | None = None) -> bytes:
    rect = clip or page.rect
    zoom = MAX_SIDE / max(rect.width, rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    return pix.tobytes("png")


def load_pdf(pdf_path: str, pages_dir: str, prefix: str = "page") -> list[PageData]:
    out_dir = Path(pages_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages: list[PageData] = []
    with pymupdf.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            n = i + 1
            text = page.get_text("text") or ""
            img_path = out_dir / f"{prefix}-{n}.png"
            pd = PageData(
                number=n,
                text=text[:MAX_TEXT_CHARS],
                width_pt=page.rect.width,
                height_pt=page.rect.height,
                image_path=str(img_path),
                pdf_path=pdf_path,
                page_index=i,
            )
            pages.append(pd)
    return pages


def render_page_images(page: PageData, split_drawing: bool = True) -> list[str]:
    """Render one page on demand so large submissions do not retain all images in memory."""
    with pymupdf.open(page.pdf_path) as doc:
        source = doc.load_page(page.page_index)
        full = _render(source)
        Path(page.image_path).write_bytes(full)
        images = [base64.b64encode(full).decode()]
        del full

        if split_drawing and page.is_drawing_like:
            rect = source.rect
            overlap = rect.width * 0.04
            halves = [
                pymupdf.Rect(rect.x0, rect.y0, rect.x0 + rect.width / 2 + overlap, rect.y1),
                pymupdf.Rect(rect.x0 + rect.width / 2 - overlap, rect.y0, rect.x1, rect.y1),
            ] if rect.width >= rect.height else [
                pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y0 + rect.height / 2 + overlap),
                pymupdf.Rect(rect.x0, rect.y0 + rect.height / 2 - overlap, rect.x1, rect.y1),
            ]
            for clip in halves:
                images.append(base64.b64encode(_render(source, clip)).decode())
        return images
