#!/usr/bin/env python3
"""Convert a PDF layout to an XSLT stylesheet that produces XSL-FO.

Each page is embedded as editable SVG. Text stays text; vector paths and
embedded images retain their positions. Optional JSON bindings replace selected
text fragments with xsl:value-of expressions. Requires PyMuPDF.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import pymupdf
except ImportError:
    raise SystemExit("Install the dependency: python -m pip install -r requirements.txt")


XSL = "http://www.w3.org/1999/XSL/Transform"
FO = "http://www.w3.org/1999/XSL/Format"
SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
XML = "http://www.w3.org/XML/1998/namespace"
NAMESPACES = {"xsl": XSL, "fo": FO, "svg": SVG, "xlink": XLINK}
for prefix, uri in NAMESPACES.items():
    ET.register_namespace(prefix, uri)


def element(parent: ET.Element, namespace: str, name: str, **attrs: str) -> ET.Element:
    return ET.SubElement(parent, f"{{{namespace}}}{name}", attrs)


def points(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") + "pt"


def read_bindings(path: Path | None) -> dict:
    config = json.loads(path.read_text(encoding="utf-8")) if path else {}
    if not isinstance(config, dict):
        raise ValueError("Bindings must be a JSON object.")
    unknown = config.keys() - {"namespaces", "fields", "source_sha256", "font_map"}
    if unknown:
        raise ValueError(f"Unknown bindings options: {', '.join(sorted(unknown))}")
    for key in ("namespaces", "font_map"):
        if not isinstance(config.get(key, {}), dict):
            raise ValueError(f"'{key}' must be a JSON object.")
        if not all(isinstance(k, str) and isinstance(v, str) and k and v
                   for k, v in config.get(key, {}).items()):
            raise ValueError(f"'{key}' requires nonempty string keys and values.")
    for prefix, uri in config.get("namespaces", {}).items():
        if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", prefix)
                or prefix.lower().startswith("xml") or re.fullmatch(r"ns\d+", prefix)
                or prefix in NAMESPACES
                or uri in {XSL, FO, SVG, XLINK, XML}):
            raise ValueError(f"Invalid or reserved XML namespace prefix/URI: {prefix}")
    if not isinstance(config.get("fields", []), list):
        raise ValueError("'fields' must be a JSON array.")
    return config


def extract_page(page: pymupdf.Page) -> tuple[ET.Element, list[dict]]:
    # text_as_path=False is essential: outlined glyphs cannot become XSLT fields.
    svg = ET.fromstring(page.get_svg_image(text_as_path=False))
    svg.set("width", points(page.rect.width))
    svg.set("height", points(page.rect.height))
    fragments = []

    def visit(node: ET.Element, inherited: dict, transforms: list[str]) -> None:
        style = {**inherited}
        for attr in ("font-family", "font-size", "font-weight", "font-style", "fill"):
            if attr in node.attrib:
                style[attr] = node.attrib[attr]
        transforms = transforms + ([node.attrib["transform"]] if "transform" in node.attrib else [])
        if node.tag in {f"{{{SVG}}}text", f"{{{SVG}}}tspan"}:
            # MuPDF emits leaf tspans. Reject mixed content rather than silently
            # omitting an unbindable part of a future SVG representation.
            if len(node) and node.text and node.text.strip():
                raise ValueError("Mixed SVG text content requires manual handling.")
            if not len(node) and node.text and node.text.strip():
                identifier = f"p{page.number + 1}-t{len(fragments) + 1:04d}"
                node.set("id", identifier)
                fragments.append({
                    "id": identifier, "page": page.number + 1, "text": node.text,
                    "position": {key: node.get(key) for key in ("x", "y", "dx", "dy")
                                 if node.get(key) is not None},
                    "transforms": transforms, "style": style,
                })
        for child in node:
            visit(child, style, transforms)

    visit(svg, {}, [])
    return svg, fragments


def apply_bindings(pages: list[ET.Element], fragments: list[dict], config: dict) -> int:
    nodes = {node.get("id"): node for page in pages for node in page.iter() if node.get("id")}
    used = set()
    for index, rule in enumerate(config.get("fields", []), start=1):
        if not isinstance(rule, dict):
            raise ValueError(f"Field #{index} must be a JSON object.")
        unknown = rule.keys() - {"id", "text", "page", "occurrence", "xpath", "font_size"}
        if unknown:
            raise ValueError(f"Field #{index}: unknown options {sorted(unknown)}")
        if ("id" in rule) == ("text" in rule):
            raise ValueError(f"Field #{index}: specify exactly one of 'id' or 'text'.")
        if not isinstance(rule.get("xpath"), str) or not rule["xpath"].strip():
            raise ValueError(f"Field #{index}: 'xpath' must be a nonempty string.")
        selector = rule.get("id", rule.get("text"))
        if not isinstance(selector, str) or not selector.strip():
            raise ValueError(f"Field #{index}: the selector must be a nonempty string.")
        for key in ("page", "occurrence"):
            if key in rule and (type(rule[key]) is not int or rule[key] < 1):
                raise ValueError(f"Field #{index}: '{key}' must be a positive integer.")
        candidates = [item for item in fragments
                      if (item["id"] == rule["id"] if "id" in rule
                          else item["text"].strip() == rule["text"].strip())
                      and ("page" not in rule or item["page"] == rule["page"])]
        if "occurrence" in rule:
            offset = rule["occurrence"] - 1
            candidates = candidates[offset:offset + 1]
        if len(candidates) != 1:
            raise ValueError(f"Field #{index}: matched {len(candidates)} text fragments. "
                             "Use layout.json IDs or narrow by page/occurrence.")
        item = candidates[0]
        identifier = item["id"]
        if identifier in used:
            raise ValueError(f"Field #{index}: duplicate binding for {identifier}.")
        node = nodes[identifier]
        # Original x/y lists position each original character independently.
        # A variable value needs one starting position so arbitrary lengths work.
        for attr in ("x", "y", "dx", "dy", "rotate"):
            if node.get(attr):
                node.set(attr, re.split(r"[\s,]+", node.get(attr).strip())[0])
        node.attrib.pop("textLength", None)
        node.attrib.pop("lengthAdjust", None)
        if "font_size" in rule:
            size = rule["font_size"]
            if (type(size) not in (int, float) or not 0 < size < 1000):
                raise ValueError(f"Field #{index}: invalid 'font_size'.")
            node.set("font-size", str(size))
        node.text = None
        element(node, XSL, "value-of", select=rule["xpath"])
        item["xpath"] = rule["xpath"]
        used.add(identifier)
    return len(used)


def convert(source: Path, output: Path, config: dict) -> dict:
    if source.resolve() in {output.resolve(), output.with_suffix(".layout.json").resolve()}:
        raise ValueError("Output files must not overwrite the input PDF.")
    if output.suffix.lower() not in {".xsl", ".xslt"}:
        raise ValueError("The output filename must end in .xsl or .xslt.")
    fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
    if config.get("source_sha256", fingerprint) != fingerprint:
        raise ValueError("Bindings belong to a different PDF (source_sha256 mismatch).")
    pages, fragments, page_info, warnings = [], [], [], []
    with pymupdf.open(source) as document:
        if not document.is_pdf:
            raise ValueError("The input must be a PDF document.")
        if document.needs_pass:
            raise ValueError("The PDF is password protected. Supply a decrypted copy.")
        if not len(document):
            raise ValueError("The PDF has no pages.")
        for page in document:
            svg, text = extract_page(page)
            pages.append(svg)
            fragments.extend(text)
            page_info.append({"page": page.number + 1, "width_pt": page.rect.width,
                              "height_pt": page.rect.height, "text_fragments": len(text)})
            if not text:
                warnings.append(f"Page {page.number + 1}: no editable text found. "
                                "Scans and outlined glyphs require OCR or manual fields.")

    for svg in pages:
        for node in svg.iter():
            font = node.get("font-family")
            if font in config.get("font_map", {}):
                node.set("font-family", config["font_map"][font])
            # Literal SVG attributes are XSLT attribute value templates. Escape
            # braces from the PDF so they remain literal after transformation.
            for name, value in list(node.attrib.items()):
                node.set(name, value.replace("{", "{{").replace("}", "}}"))
    binding_count = apply_bindings(pages, fragments, config)

    stylesheet = ET.Element(f"{{{XSL}}}stylesheet", {"version": "1.0"})
    for prefix, uri in config.get("namespaces", {}).items():
        stylesheet.set(f"xmlns:{prefix}", uri)
    if config.get("namespaces"):
        stylesheet.set("exclude-result-prefixes", " ".join(config["namespaces"]))
    element(stylesheet, XSL, "output", method="xml", encoding="UTF-8", indent="no")
    stylesheet.append(ET.Comment(" Generated PDF layout: SVG text and paths inside XSL-FO. "))
    template = element(stylesheet, XSL, "template", match="/")
    root = element(template, FO, "root")
    masters = element(root, FO, "layout-master-set")
    for page, svg in zip(page_info, pages):
        width, height = points(page["width_pt"]), points(page["height_pt"])
        name = f"page-{page['page']}"
        master = element(masters, FO, "simple-page-master", **{
            "master-name": name, "page-width": width, "page-height": height, "margin": "0pt"})
        element(master, FO, "region-body", margin="0pt")
        sequence = element(root, FO, "page-sequence", **{
            "master-reference": name, "force-page-count": "no-force"})
        flow = element(sequence, FO, "flow", **{"flow-name": "xsl-region-body"})
        container = element(flow, FO, "block-container", **{
            "absolute-position": "absolute", "left": "0pt", "top": "0pt",
            "width": width, "height": height})
        block = element(container, FO, "block", **{"font-size": "0pt", "line-height": "0pt"})
        graphic = element(block, FO, "instream-foreign-object", **{
            "content-width": width, "content-height": height})
        graphic.append(svg)

    # Do not indent the tree: added whitespace can change SVG text placement.
    payload = ET.tostring(stylesheet, encoding="utf-8", xml_declaration=True)
    ET.fromstring(payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    layout = {"source": source.name, "source_sha256": fingerprint,
              "pymupdf_version": pymupdf.VersionBind, "pages": page_info,
              "fields": fragments, "bindings_applied": binding_count, "warnings": warnings}
    output.with_suffix(".layout.json").write_text(
        json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return layout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Source PDF.")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output .xsl file.")
    parser.add_argument("--bindings", type=Path, help="Optional JSON mapping of text to XPath.")
    args = parser.parse_args()
    try:
        layout = convert(args.pdf, args.output, read_bindings(args.bindings))
    except (OSError, ValueError, ET.ParseError, RuntimeError) as error:
        parser.exit(2, f"Error: {error}\n")
    print(f"Created {args.output}: {len(layout['pages'])} page(s), "
          f"{len(layout['fields'])} text fragments, {layout['bindings_applied']} XML bindings.")
    print(f"Text index: {args.output.with_suffix('.layout.json')}")
    for warning in layout["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
