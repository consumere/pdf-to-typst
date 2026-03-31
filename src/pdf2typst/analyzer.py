"""Analyze extracted PDF content: classify blocks, order elements, associate links."""

from __future__ import annotations

from .models import (
    DocumentContent,
    ImageBlock,
    LinkAnnotation,
    PageContent,
    TextBlock,
    TextSpan,
)


def _rects_overlap(a: tuple[float, ...], b: tuple[float, ...], tolerance: float = 2.0) -> bool:
    """Check if two bounding boxes overlap (with tolerance)."""
    return not (
        a[2] < b[0] - tolerance
        or a[0] > b[2] + tolerance
        or a[3] < b[1] - tolerance
        or a[1] > b[3] + tolerance
    )


def _span_bbox(span: TextSpan, block_bbox: tuple[float, ...]) -> tuple[float, float, float, float]:
    """Estimate span bounding box from origin, font size, and text length."""
    x0 = span.origin[0]
    y1 = span.origin[1]
    y0 = y1 - span.size
    # Estimate width: use average char width of ~0.5 * font size
    x1 = x0 + len(span.text) * span.size * 0.5
    # Clamp to block bounds
    y0 = max(y0, block_bbox[1] - 2)
    y1 = min(y1 + 2, block_bbox[3] + 2)
    return (x0, y0, x1, y1)


def classify_blocks(page: PageContent, dominant_size: float) -> None:
    """Classify text blocks as heading, body, or list_item."""
    for block in page.text_blocks:
        if not block.spans:
            continue

        avg_size = max(s.size for s in block.spans)
        text = "".join(s.text for s in block.spans).strip()

        # List detection
        if text and (
            text[0] in "•·‣▪▸-–—"
            or (len(text) > 2 and text[0].isdigit() and text[1] in ".)/")
        ):
            block.block_type = "list_item"
        # Heading detection
        elif avg_size >= dominant_size * 1.3:
            block.block_type = "heading"
        elif avg_size >= dominant_size * 1.1 and all(s.bold for s in block.spans if s.text.strip()):
            block.block_type = "heading"
        else:
            block.block_type = "body"


def associate_links(page: PageContent) -> None:
    """Associate link URIs with overlapping text spans using precise span-level matching."""
    if not page.links:
        return

    for block in page.text_blocks:
        for span in block.spans:
            if not span.text.strip():
                continue
            sbbox = _span_bbox(span, block.bbox)
            for link in page.links:
                if _rects_overlap(sbbox, link.bbox, tolerance=3.0):
                    span.link_uri = link.uri
                    break


def _merge_paragraph_blocks(page: PageContent, dominant_size: float) -> None:
    """Merge consecutive body text blocks that form a single paragraph.

    Lines within a paragraph typically have small vertical gaps (~line height),
    while paragraph breaks have larger gaps (>1.5x line height).
    """
    if len(page.text_blocks) < 2:
        return

    merged: list[TextBlock] = []
    i = 0
    while i < len(page.text_blocks):
        current = page.text_blocks[i]
        # Only merge body blocks
        if current.block_type != "body":
            merged.append(current)
            i += 1
            continue

        # Try to merge subsequent body blocks that are close
        while i + 1 < len(page.text_blocks):
            nxt = page.text_blocks[i + 1]
            if nxt.block_type != "body":
                break

            # Vertical gap between bottom of current and top of next
            gap = nxt.bbox[1] - current.bbox[3]
            # Line height threshold: ~1.5x the dominant font size
            threshold = dominant_size * 1.2

            # Also check horizontal alignment (same left edge roughly)
            x_aligned = abs(current.bbox[0] - nxt.bbox[0]) < 5

            if gap < threshold and gap >= 0 and x_aligned:
                # Add space between merged lines if last span doesn't end with space
                joined_spans = list(current.spans)
                if joined_spans and not joined_spans[-1].text.endswith(" "):
                    last = joined_spans[-1]
                    joined_spans[-1] = TextSpan(
                        text=last.text + " ",
                        font=last.font,
                        size=last.size,
                        color=last.color,
                        bold=last.bold,
                        italic=last.italic,
                        monospace=last.monospace,
                        flags=last.flags,
                        origin=last.origin,
                        link_uri=last.link_uri,
                    )
                # Merge: combine spans, expand bbox
                current = TextBlock(
                    spans=joined_spans + list(nxt.spans),
                    bbox=(
                        min(current.bbox[0], nxt.bbox[0]),
                        current.bbox[1],
                        max(current.bbox[2], nxt.bbox[2]),
                        nxt.bbox[3],
                    ),
                    block_type="body",
                )
                i += 1
            else:
                break

        merged.append(current)
        i += 1

    page.text_blocks = merged


def reading_order(page: PageContent) -> list[TextBlock | ImageBlock]:
    """Sort all page elements in reading order (top-to-bottom, left-to-right)."""
    elements: list[tuple[float, float, TextBlock | ImageBlock]] = []

    for block in page.text_blocks:
        elements.append((block.bbox[1], block.bbox[0], block))
    for img in page.images:
        elements.append((img.bbox[1], img.bbox[0], img))

    elements.sort(key=lambda e: (e[0], e[1]))
    return [e[2] for e in elements]


def analyze_document(doc: DocumentContent) -> DocumentContent:
    """Run full analysis on extracted document."""
    for page in doc.pages:
        classify_blocks(page, doc.dominant_font_size)
        associate_links(page)
        _merge_paragraph_blocks(page, doc.dominant_font_size)
    return doc
