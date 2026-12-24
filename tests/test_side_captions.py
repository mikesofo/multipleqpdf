"""Side captions, multi-line captions, and body-text figure mentions."""

from __future__ import annotations

import io

import pymupdf as fitz
from PIL import Image

from pdf2anki.pdf_media import (
    _candidate_image_rects,
    extract_figure_bundles,
    extract_figure_metadata,
)


def _png(color: tuple[int, int, int], w: int = 300, h: int = 200) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "PNG")
    return buf.getvalue()


def _two_column_pdf() -> bytes:
    """Journal-style page: images in the right column, captions beside them."""
    doc = fitz.open()
    page = doc.new_page(width=585, height=783)
    page.insert_image(fitz.Rect(218, 71, 543, 288), stream=_png((200, 80, 80)))
    # Caption lines fill the 36-214 column, as justified journal text does.
    page.insert_textbox(
        fitz.Rect(36, 209, 214, 260),
        "FIGURE 1. Carcinoma ex spiradenoma: a nodu-\n"
        "lar tumour with a benign spiradenoma remnant\n"
        "in the top left corner of the section.",
        fontsize=8,
    )
    # Body text just under image 1 that only mentions a figure.
    page.insert_text(
        (218, 300), "The cells look like signet rings (Fig. 2).", fontsize=9
    )
    page.insert_image(fitz.Rect(218, 497, 543, 712), stream=_png((80, 80, 200)))
    page.insert_textbox(
        fitz.Rect(36, 653, 214, 700),
        "FIGURE 2. Signet-ring cell carcinoma: the cells\n"
        "are filled with mucin and push the nuclei aside.",
        fontsize=8,
    )
    return doc.tobytes()


def _caption_above_pdf() -> bytes:
    """A five-line caption above its image; the first line is far from it."""
    doc = fitz.open()
    page = doc.new_page(width=585, height=783)
    page.insert_textbox(
        fitz.Rect(72, 70, 513, 146),
        "Figure 3. Line one of a long caption\nline two\nline three\nline four\nline five",
        fontsize=9,
    )
    page.insert_image(fitz.Rect(72, 150, 513, 400), stream=_png((80, 200, 80)))
    return doc.tobytes()


def test_side_captions_pair_with_the_right_images() -> None:
    bundles = extract_figure_bundles(_two_column_pdf())
    assert [b.figure_label for b in bundles] == ["figure 1", "figure 2"]
    first, second = bundles
    assert first.image_crop is not None and second.image_crop is not None
    assert first.image_crop.y0 < second.image_crop.y0
    assert first.caption_text == (
        "FIGURE 1. Carcinoma ex spiradenoma: a nodular tumour with a benign "
        "spiradenoma remnant in the top left corner of the section."
    )
    assert second.caption_text == (
        "FIGURE 2. Signet-ring cell carcinoma: the cells are filled with mucin "
        "and push the nuclei aside."
    )
    for b in bundles:
        assert "signet rings (Fig. 2)" not in b.caption_text


def test_body_text_mention_is_never_a_caption() -> None:
    metas = extract_figure_metadata(_two_column_pdf(), 1)
    assert sorted(m.figure_label for m in metas) == ["figure 1", "figure 2"]
    assert all("(Fig. 2)" not in m.caption_text for m in metas)


def test_long_caption_above_image() -> None:
    bundles = extract_figure_bundles(_caption_above_pdf())
    assert [b.figure_label for b in bundles] == ["figure 3"]
    assert bundles[0].caption_text.endswith("line five")


def test_same_image_placed_twice_is_listed_twice_not_four_times() -> None:
    doc = fitz.open()
    page = doc.new_page(width=585, height=783)
    png = _png((120, 120, 120))
    page.insert_image(fitz.Rect(72, 72, 372, 272), stream=png)
    page.insert_image(fitz.Rect(72, 400, 372, 600), stream=png)
    pdf = doc.tobytes()
    with fitz.open(stream=pdf, filetype="pdf") as d:
        assert len(_candidate_image_rects(d, d[0])) == 2
