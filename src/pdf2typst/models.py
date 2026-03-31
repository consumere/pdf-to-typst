"""Data models for extracted PDF content."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TextSpan:
    text: str
    font: str
    size: float
    color: tuple[int, int, int]  # RGB
    bold: bool
    italic: bool
    monospace: bool
    flags: int
    origin: tuple[float, float] = (0.0, 0.0)  # x, y baseline
    link_uri: str | None = None


@dataclass
class TextBlock:
    spans: list[TextSpan]
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1
    block_type: str = "body"  # heading, body, list_item


@dataclass
class ImageBlock:
    image_path: str
    bbox: tuple[float, float, float, float]
    width: float
    height: float
    xref: int = 0


@dataclass
class LinkAnnotation:
    uri: str
    bbox: tuple[float, float, float, float]


@dataclass
class PageContent:
    page_num: int
    width: float
    height: float
    text_blocks: list[TextBlock] = field(default_factory=list)
    images: list[ImageBlock] = field(default_factory=list)
    links: list[LinkAnnotation] = field(default_factory=list)


@dataclass
class DocumentContent:
    pages: list[PageContent] = field(default_factory=list)
    dominant_font_size: float = 12.0
    dominant_font: str = ""
