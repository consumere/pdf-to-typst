"""Extract structured content from PDF files using pymupdf."""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

import fitz

from .models import (
    DocumentContent,
    ImageBlock,
    LinkAnnotation,
    PageContent,
    TextBlock,
    TextSpan,
)


def _color_int_to_rgb(color: int) -> tuple[int, int, int]:
    """Convert pymupdf integer color to RGB tuple."""
    r = (color >> 16) & 0xFF
    g = (color >> 8) & 0xFF
    b = color & 0xFF
    return (r, g, b)


def _parse_font_flags(flags: int) -> tuple[bool, bool, bool]:
    """Parse pymupdf font flags into (bold, italic, monospace)."""
    italic = bool(flags & 2)
    monospace = bool(flags & 8)
    bold = bool(flags & 16)
    return bold, italic, monospace


def extract_page(
    doc: fitz.Document, page: fitz.Page, page_num: int, images_dir: str
) -> PageContent:
    """Extract all content from a single page."""
    rect = page.rect
    pc = PageContent(
        page_num=page_num,
        width=rect.width,
        height=rect.height,
    )

    # Extract text blocks
    data = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    for block in data["blocks"]:
        if block["type"] != 0:
            continue
        spans = []
        seen_lines: set[str] = set()  # dedup overlapping lines
        for line in block["lines"]:
            # Create a key from line content + approximate y position
            line_text = "".join(s["text"] for s in line["spans"])
            line_y = round(line["bbox"][1], 0)
            dedup_key = f"{line_text}@{line_y}"
            if dedup_key in seen_lines:
                continue
            seen_lines.add(dedup_key)

            # Add space before first span if previous line didn't end with space
            line_spans = [s for s in line["spans"] if s["text"]]
            for si, span in enumerate(line_spans):
                text = span["text"]
                if not text:
                    continue
                # Insert space at line boundary (first span of a new line)
                if si == 0 and spans and not spans[-1].text.endswith(" "):
                    text = " " + text
                bold, italic, mono = _parse_font_flags(span["flags"])
                spans.append(
                    TextSpan(
                        text=text,
                        font=span["font"],
                        size=round(span["size"], 2),
                        color=_color_int_to_rgb(span["color"]),
                        bold=bold,
                        italic=italic,
                        monospace=mono,
                        flags=span["flags"],
                        origin=(span["origin"][0], span["origin"][1]),
                    )
                )
        if spans:
            pc.text_blocks.append(
                TextBlock(spans=spans, bbox=tuple(block["bbox"]))
            )

    # Extract links
    for link in page.get_links():
        if link.get("uri"):
            pc.links.append(
                LinkAnnotation(uri=link["uri"], bbox=tuple(link["from"]))
            )

    # Extract images
    seen_xrefs: dict[int, str] = {}
    for img_info in page.get_images(full=True):
        xref = img_info[0]

        # Get display rectangles for this image on this page
        rects = page.get_image_rects(xref)
        if not rects:
            continue

        # Extract image file once per xref across the document
        if xref not in seen_xrefs:
            try:
                img_data = doc.extract_image(xref)
            except Exception:
                continue
            if not img_data or not img_data.get("image"):
                continue
            ext = img_data.get("ext", "png")
            img_path = os.path.join(images_dir, f"img_{xref}.{ext}")
            os.makedirs(images_dir, exist_ok=True)
            with open(img_path, "wb") as f:
                f.write(img_data["image"])
            seen_xrefs[xref] = img_path

        img_path = seen_xrefs[xref]
        for rect in rects:
            r = fitz.Rect(rect)
            pc.images.append(
                ImageBlock(
                    image_path=img_path,
                    bbox=(r.x0, r.y0, r.x1, r.y1),
                    width=r.width,
                    height=r.height,
                    xref=xref,
                )
            )

    return pc


def extract_document(pdf_path: str, output_dir: str) -> DocumentContent:
    """Extract all content from a PDF document."""
    doc = fitz.open(pdf_path)
    images_dir = os.path.join(output_dir, "images")

    content = DocumentContent()

    # Track all xrefs globally for dedup
    global_xrefs: dict[int, str] = {}

    for page_num in range(len(doc)):
        page = doc[page_num]
        pc = extract_page(doc, page, page_num, images_dir)
        content.pages.append(pc)

    # Compute dominant font size and font
    size_counter: Counter[float] = Counter()
    font_counter: Counter[str] = Counter()
    for page in content.pages:
        for block in page.text_blocks:
            for span in block.spans:
                char_count = len(span.text.strip())
                if char_count > 0:
                    size_counter[span.size] += char_count
                    font_counter[span.font] += char_count

    if size_counter:
        content.dominant_font_size = size_counter.most_common(1)[0][0]
    if font_counter:
        content.dominant_font = font_counter.most_common(1)[0][0]

    doc.close()
    return content
