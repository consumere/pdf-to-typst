"""Generate Typst markup from analyzed PDF content."""

from __future__ import annotations

import os

from .analyzer import reading_order
from .models import (
    DocumentContent,
    ImageBlock,
    TextBlock,
    TextSpan,
)

# Characters that must be escaped in Typst
_TYPST_SPECIAL = set("\\#*_`$<>@~^")

# Icon/symbol fonts that should be skipped (produce invisible chars in Typst)
_ICON_FONTS = {"FontAwesome6Free-Solid", "FontAwesome6Free-Regular", "FontAwesome6Free",
               "FontAwesome6Brands-Regul", "FontAwesome6Brands-Regular", "FontAwesome5Free-Solid"}


def escape_typst(text: str) -> str:
    """Escape Typst special characters in text."""
    out = []
    for ch in text:
        if ch in _TYPST_SPECIAL:
            out.append("\\")
        out.append(ch)
    return "".join(out)


# Map common PDF fonts to Typst-friendly names
_FONT_MAP = {
    "Charter-Roman": "Charter",
    "Charter-Bold": "Charter",
    "Charter-Italic": "Charter",
    "Charter-BoldItalic": "Charter",
    "Lato-Regular": "Lato",
    "Lato-Bold": "Lato",
    "LucidaGrande": "Lucida Grande",
    "LucidaGrande-Bold": "Lucida Grande",
    "Menlo-Regular": "Menlo",
    "Menlo-Bold": "Menlo",
    "Helvetica": "Helvetica",
    "Helvetica-Bold": "Helvetica",
    "Arial": "Arial",
    "Arial-Bold": "Arial",
    "TimesNewRomanPSMT": "Times New Roman",
    ".SFNS-Regular_wdth_opsz1": "SF Pro",
}


def _map_font(pdf_font: str) -> str:
    """Map a PDF font name to a Typst-usable name."""
    if pdf_font in _FONT_MAP:
        return _FONT_MAP[pdf_font]
    for suffix in ("-Regular", "-Roman", "-Bold", "-Italic", "-BoldItalic"):
        if pdf_font.endswith(suffix):
            return pdf_font[: -len(suffix)]
    return pdf_font


def _is_icon_font(font: str) -> bool:
    """Check if a font is an icon font (FontAwesome etc.)."""
    return font in _ICON_FONTS or "fontawesome" in font.lower()


def _color_to_typst(r: int, g: int, b: int) -> str | None:
    """Return Typst color expression, or None if black."""
    if r == 0 and g == 0 and b == 0:
        return None
    # Skip near-white colors (invisible on white background)
    if r > 240 and g > 240 and b > 240:
        return None
    return f'rgb("#{r:02x}{g:02x}{b:02x}")'


def _generate_span(span: TextSpan, dominant_size: float, dominant_font: str) -> str:
    """Generate Typst markup for a single text span."""
    # Skip icon font spans entirely
    if _is_icon_font(span.font):
        return ""

    text = escape_typst(span.text)
    if not text.strip():
        return text

    result = text

    # Bold
    if span.bold and result.strip():
        result = f"*{result}*"

    # Italic
    if span.italic and result.strip():
        result = f"_{result}_"

    # Monospace
    if span.monospace and result.strip():
        result = f"`{span.text}`"

    # Link
    if span.link_uri:
        result = f'#link("{span.link_uri}")[{result}]'

    # Non-default color (skip near-invisible colors)
    color_expr = _color_to_typst(*span.color)

    # Non-default size or font
    mapped_font = _map_font(span.font)
    mapped_dominant = _map_font(dominant_font)
    size_diff = abs(span.size - dominant_size) > 0.5
    font_diff = mapped_font != mapped_dominant
    has_color = color_expr is not None

    if size_diff or font_diff or has_color:
        attrs = []
        if size_diff:
            attrs.append(f"{span.size}pt")
        if font_diff:
            attrs.append(f'font: "{mapped_font}"')
        if has_color:
            attrs.append(f"fill: {color_expr}")
        result = f"#text({', '.join(attrs)})[{result}]"

    return result


def _generate_text_block(
    block: TextBlock, dominant_size: float, dominant_font: str
) -> str:
    """Generate Typst markup for a text block."""
    spans_text = "".join(
        _generate_span(s, dominant_size, dominant_font) for s in block.spans
    )
    # Typst greedily parses `](` or `][` as a second argument list on the preceding
    # #text()[...] call, entering code mode where inner `#text(...)` is invalid.
    # Use markup-level Unicode escapes instead of literal chars — `\u{XXXX}` is a
    # markup escape (not a `#expr`) so Typst won't extend the function call.
    spans_text = spans_text.replace("](", r"]\u{0028}").replace("][", r"]\u{005B}")

    # Skip blocks that produce no visible output
    if not spans_text.strip():
        return ""

    if block.block_type == "heading":
        max_size = max(s.size for s in block.spans)
        if max_size >= dominant_size * 1.8:
            return f"== {spans_text}"
        elif max_size >= dominant_size * 1.4:
            return f"=== {spans_text}"
        else:
            return f"==== {spans_text}"

    if block.block_type == "list_item":
        return f"- {spans_text}"

    return spans_text


def _generate_image(
    img: ImageBlock, output_dir: str, page_width: float, margins: tuple[float, float]
) -> str:
    """Generate Typst markup for an image."""
    rel_path = os.path.relpath(img.image_path, output_dir)
    content_width = page_width - margins[0] - margins[1]

    # Small images (icons/avatars): inline
    if img.width < 80 and img.height < 80:
        return f'#box(image("{rel_path}", width: {img.width:.1f}pt, height: {img.height:.1f}pt))'

    # Large images
    if img.width > content_width * 0.7:
        return f'#image("{rel_path}", width: 100%)'
    else:
        return f'#image("{rel_path}", width: {img.width:.1f}pt)'


def generate_typst(doc: DocumentContent, output_path: str) -> str:
    """Generate complete Typst document from analyzed content."""
    output_dir = os.path.dirname(os.path.abspath(output_path))
    lines: list[str] = []

    if not doc.pages:
        return ""

    first = doc.pages[0]
    mapped_font = _map_font(doc.dominant_font)
    left_margin, top_margin, right_margin, bottom_margin = _detect_margins(doc)

    # Preamble
    lines.append(f'#set page(width: {first.width:.1f}pt, height: {first.height:.1f}pt, margin: (')
    lines.append(f'  top: {top_margin:.1f}pt,')
    lines.append(f'  bottom: {bottom_margin:.1f}pt,')
    lines.append(f'  left: {left_margin:.1f}pt,')
    lines.append(f'  right: {right_margin:.1f}pt,')
    lines.append(f'))')
    lines.append(f'#set text(font: "{mapped_font}", size: {doc.dominant_font_size}pt)')
    lines.append(f"#set par(leading: 0.4em, spacing: 0pt)")
    lines.append("")

    margins_lr = (left_margin, right_margin)

    for i, page in enumerate(doc.pages):
        if i > 0:
            lines.append("#pagebreak()")

        elements = reading_order(page)
        prev_bottom: float | None = None
        for elem in elements:
            if prev_bottom is not None:
                gap = elem.bbox[1] - prev_bottom
                # Scale down gap to account for Typst's own text height & leading
                adjusted_gap = max(gap * 0.75 - 2, 0)
                if adjusted_gap > 1:
                    lines.append(f"#v({adjusted_gap:.1f}pt)")

            if isinstance(elem, TextBlock):
                markup = _generate_text_block(elem, doc.dominant_font_size, doc.dominant_font)
                if markup:
                    lines.append(markup)
                prev_bottom = elem.bbox[3]
            elif isinstance(elem, ImageBlock):
                lines.append(
                    _generate_image(elem, output_dir, page.width, margins_lr)
                )
                prev_bottom = elem.bbox[3]

    return "\n".join(lines)


def _detect_margins(doc: DocumentContent) -> tuple[float, float, float, float]:
    """Detect page margins from content bounding boxes."""
    if not doc.pages:
        return (30.0, 30.0, 30.0, 30.0)

    min_x = float("inf")
    min_y = float("inf")
    max_x = 0.0
    max_y = 0.0

    for page in doc.pages:
        for block in page.text_blocks:
            min_x = min(min_x, block.bbox[0])
            min_y = min(min_y, block.bbox[1])
            max_x = max(max_x, block.bbox[2])
            max_y = max(max_y, block.bbox[3])
        for img in page.images:
            min_x = min(min_x, img.bbox[0])
            min_y = min(min_y, img.bbox[1])
            max_x = max(max_x, img.bbox[2])
            max_y = max(max_y, img.bbox[3])

    if min_x == float("inf"):
        return (30.0, 30.0, 30.0, 30.0)

    first = doc.pages[0]
    left = max(min_x - 2, 10)
    top = max(min_y - 2, 10)
    right = max(first.width - max_x - 2, 10)
    bottom = max(first.height - max_y - 2, 10)

    return (left, top, right, bottom)
