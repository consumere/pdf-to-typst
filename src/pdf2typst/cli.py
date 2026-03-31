"""CLI entry point for pdf2typst."""

from __future__ import annotations

import argparse
import os
import sys

from .analyzer import analyze_document
from .extractor import extract_document
from .generator import generate_typst


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="pdf2typst",
        description="Convert PDF files to Typst documents.",
    )
    parser.add_argument("input", help="Input PDF file path")
    parser.add_argument(
        "-o",
        "--output",
        help="Output .typ file path (default: input stem + .typ)",
    )

    args = parser.parse_args(argv)

    if not os.path.isfile(args.input):
        print(f"Error: '{args.input}' not found.", file=sys.stderr)
        sys.exit(1)

    # Resolve output path
    if args.output:
        output_path = args.output
    else:
        stem = os.path.splitext(args.input)[0]
        output_path = stem + ".typ"

    output_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(output_dir, exist_ok=True)

    print(f"Extracting: {args.input}")
    doc = extract_document(args.input, output_dir)

    print(f"Analyzing: {len(doc.pages)} pages, dominant font: {doc.dominant_font} @ {doc.dominant_font_size}pt")
    doc = analyze_document(doc)

    print(f"Generating: {output_path}")
    typst_source = generate_typst(doc, output_path)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(typst_source)

    print(f"Done. Output: {output_path}")
    print(f"Compile with: typst compile {output_path}")
