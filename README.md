# pdf2typst

Convert PDF files to [Typst](https://typst.app) documents.

Extracts text (with fonts, sizes, colors, bold/italic), images, and links from PDFs and generates `.typ` files that compile to visually similar output.

## Installation

Requires [pixi](https://pixi.sh):

```bash
pixi install
```

## Usage

```bash
pixi run pdf2typst input.pdf -o output.typ
```

If `-o` is omitted, the output file uses the input filename with a `.typ` extension.

### Compile the output

```bash
typst compile output.typ
```

## How it works

The tool runs a 4-stage pipeline:

1. **Extract** -- Parses the PDF with [pymupdf](https://pymupdf.readthedocs.io/) to get text blocks (with font, size, color, position), images, and link annotations
2. **Analyze** -- Classifies content (headings, body text, list items), detects reading order, merges paragraph lines, and associates links with text
3. **Generate** -- Produces Typst markup with page dimensions, margins, fonts, and spacing derived from the PDF. Uses flow-based layout with explicit vertical spacing to match the original layout
4. **Output** -- Writes the `.typ` file and extracted images to an `images/` directory

### Features

- Preserves text formatting: bold, italic, monospace, font size, color
- Extracts and embeds images at correct sizes
- Converts PDF links to Typst `#link()` calls
- Detects page margins from content bounds
- Deduplicates overlapping text (common in web-to-PDF conversions)
- Merges continuation lines into paragraphs
- Handles icon fonts (FontAwesome etc.) gracefully

## Project structure

```
src/pdf2typst/
  cli.py          # CLI entry point
  models.py       # Data classes for extracted content
  extractor.py    # PDF extraction via pymupdf
  analyzer.py     # Content classification and layout analysis
  generator.py    # Typst markup generation
```

## Limitations

- Font substitution: if the original PDF uses fonts not available on the system, Typst will fall back to defaults
- Complex multi-column layouts may not be perfectly reproduced
- Mathematical formulas are extracted as text, not as Typst math
- Form fields and annotations (other than links) are not converted
