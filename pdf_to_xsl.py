#!/usr/bin/env python3
"""Convert a PDF layout to an XSLT stylesheet that produces XSL-FO.

Preserve a page as editable SVG, or define native FO tables through explicit
layout bindings. Fields support wrapping, mixed styles, repetition and checkboxes.
The generated stylesheet is formatted for editing and embeds its image resources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import fo_layout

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


def element(parent: ET.Element, namespace: str, tag: str, **attrs: str) -> ET.Element:
    return ET.SubElement(parent, f"{{{namespace}}}{tag}", attrs)


def points(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") + "pt"


def validate_config(config: dict) -> dict:
    if not isinstance(config, dict):
        raise ValueError("Bindings must be a JSON object.")
    unknown = config.keys() - {"namespaces", "fields", "source_sha256", "font_map", "layout"}
    if unknown:
        raise ValueError(f"Unknown bindings options: {', '.join(sorted(unknown))}")
    for key in ("namespaces", "font_map"):
        if not isinstance(config.get(key, {}), dict):
            raise ValueError(f"'{key}' must be a JSON object.")
        for name, value in config.get(key, {}).items():
            if not isinstance(name, str) or not name:
                raise ValueError(f"'{key}' requires nonempty string keys.")
            if key == "font_map" and isinstance(value, dict):
                if value.keys() - {"family", "weight", "style"} or not value:
                    raise ValueError("font_map overrides accept family, weight and style.")
                for attr, setting in value.items():
                    validate_style({"font_" + attr: setting})
            elif not isinstance(value, str) or not value:
                raise ValueError(f"'{key}' requires nonempty string values.")
    for prefix, uri in config.get("namespaces", {}).items():
        if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", prefix)
                or prefix.lower().startswith("xml") or re.fullmatch(r"ns\d+", prefix)
                or prefix in NAMESPACES
                or uri in {XSL, FO, SVG, XLINK, XML}):
            raise ValueError(f"Invalid or reserved XML namespace prefix/URI: {prefix}")
    if not isinstance(config.get("fields", []), list):
        raise ValueError("'fields' must be a JSON array.")
    return config


def read_bindings(path: Path | None) -> dict:
    return validate_config(json.loads(path.read_text(encoding="utf-8")) if path else {})


def font_properties(name: str, flags: int = 0) -> dict:
    """PDF subset prefixes and PostScript face suffixes are not family names."""
    name = re.sub(r"^[A-Z]{6}\+", "", name)
    bold = bool(flags & 16) or bool(re.search(r"bold|black|heavy", name, re.I))
    italic = bool(flags & 2) or bool(re.search(r"italic|oblique", name, re.I))
    family = re.sub(r"[-,]?(?:bolditalic|boldoblique|semibold|bold|italic|oblique|regular)(?:MT)?$|[-,]Roman$",
                    "", name, flags=re.I)
    family = re.sub(r"(?:PS)?MT$", "", family) or name
    if family == "Times":
        family = "Times Roman"
    return {"font-family": family, "font-weight": "bold" if bold else "normal",
            "font-style": "italic" if italic else "normal"}


def svg_matrix(transforms: list[str]) -> pymupdf.Matrix:
    # MuPDF's SVG exporter emits matrices, including crop/rotation transforms.
    result = pymupdf.Matrix(1, 1)
    for transform in reversed(transforms):
        for numbers in reversed(re.findall(r"matrix\(([^)]+)\)", transform)):
            result *= pymupdf.Matrix(*map(float, re.split(r"[\s,]+", numbers.strip())))
    return result


def extract_page(page: pymupdf.Page) -> tuple[ET.Element, list[dict]]:
    # text_as_path=False is essential: outlined glyphs cannot become XSLT fields.
    svg = ET.fromstring(page.get_svg_image(text_as_path=False))
    svg.set("width", points(page.rect.width))
    svg.set("height", points(page.rect.height))
    fragments = []
    traces = [(span, "".join(chr(char[0]) for char in span["chars"]))
              for span in page.get_texttrace()]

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
                origin = pymupdf.Point(float(node.get("x", "0").split()[0]),
                                       float(node.get("y", "0").split()[0])) * svg_matrix(transforms)
                match = None
                for span, text in traces:
                    start = text.find(node.text)
                    while start >= 0:
                        point = pymupdf.Point(span["chars"][start][2]) * page.rotation_matrix
                        if abs(point - origin) < 0.25:
                            match = (span, start)
                            break
                        start = text.find(node.text, start + 1)
                    if match:
                        break
                face = font_properties(style.get("font-family", "Helvetica"))
                metadata = {}
                if match:
                    span, start = match
                    properties = font_properties(span["font"], span["flags"])
                    # Keep the exporter's family while recovering face metadata.
                    face.update({key: properties[key] for key in ("font-weight", "font-style")})
                    rect = pymupdf.Rect(span["chars"][start][3])
                    for char in span["chars"][start:start + len(node.text)]:
                        rect |= pymupdf.Rect(char[3])
                    metadata = {"pdf_font": span["font"], "font_flags": span["flags"],
                                "bbox": list(rect * page.rotation_matrix),
                                "baseline": list(origin), "direction": list(span["dir"])}
                for key, value in face.items():
                    # Keep an explicit SVG face (including numeric weights),
                    # while recovering missing/normal defaults from PDF flags.
                    if key != "font-family" and style.get(key, "normal") not in {"normal", "400"}:
                        value = style.get(key, value)
                    node.set(key, value)
                    style[key] = value
                fragments.append({
                    "id": identifier, "page": page.number + 1, "text": node.text,
                    "position": {key: node.get(key) for key in ("x", "y", "dx", "dy")
                                 if node.get(key) is not None},
                    "transforms": transforms, "style": dict(style), **metadata,
                })
        for child in node:
            visit(child, style, transforms)

    visit(svg, {}, [])
    return svg, fragments


STYLE_KEYS = {"font_family": "font-family", "font_size": "font-size",
              "font_weight": "font-weight", "font_style": "font-style", "color": "color",
              "letter_spacing": "letter-spacing", "word_spacing": "word-spacing"}
SELECTOR_KEYS = {"id", "text", "page", "occurrence"}


def number(value, name: str, positive: bool = False) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"'{name}' must be a finite {'positive ' if positive else ''}number.")
    return value


def validate_style(rule: dict) -> None:
    for key in STYLE_KEYS.keys() & rule.keys():
        value = rule[key]
        if key in {"font_size", "letter_spacing", "word_spacing"}:
            number(value, key, positive=key == "font_size")
        elif not isinstance(value, str) or not value:
            raise ValueError(f"'{key}' must be a nonempty string.")
        elif key == "font_weight" and value not in {"normal", "bold", *map(str, range(100, 1000, 100))}:
            raise ValueError("Invalid font_weight.")
        elif key == "font_style" and value not in {"normal", "italic", "oblique"}:
            raise ValueError("Invalid font_style.")


def style_attributes(rule: dict, svg: bool = False) -> dict:
    attrs = {}
    for key, attr in STYLE_KEYS.items():
        if key in rule:
            value = rule[key]
            if type(value) in (int, float):
                value = str(value) if svg else points(value)
            attrs["fill" if svg and key == "color" else attr] = value
    return attrs


def select_fragment(selector: dict, fragments: list[dict], label: str) -> dict:
    if not isinstance(selector, dict) or selector.keys() - SELECTOR_KEYS:
        raise ValueError(f"{label}: a selector accepts id, text, page and occurrence.")
    if ("id" in selector) == ("text" in selector):
        raise ValueError(f"{label}: specify exactly one of 'id' or 'text'.")
    key = "id" if "id" in selector else "text"
    if not isinstance(selector[key], str) or not selector[key].strip():
        raise ValueError(f"{label}: the selector must be a nonempty string.")
    for attr in ("page", "occurrence"):
        if attr in selector and (type(selector[attr]) is not int or selector[attr] < 1):
            raise ValueError(f"{label}: '{attr}' must be a positive integer.")
    candidates = [item for item in fragments
                  if item[key].strip() == selector[key].strip()
                  and ("page" not in selector or item["page"] == selector["page"])]
    if "occurrence" in selector:
        offset = selector["occurrence"] - 1
        candidates = candidates[offset:offset + 1]
    if len(candidates) != 1:
        raise ValueError(f"{label}: matched {len(candidates)} text fragments. "
                         "Use layout.json IDs or narrow by page/occurrence.")
    return candidates[0]


def graphic_index(pages: list[ET.Element]) -> list[dict]:
    graphics = []
    tags = {"path", "image", "use", "rect", "line", "polyline", "polygon", "circle", "ellipse"}
    for page_number, page in enumerate(pages, 1):
        # SVG exports reuse resource IDs on each page. Keep references local
        # and unambiguous when several SVG roots share the resulting FO file.
        renamed = {n.get("id"): f"p{page_number}-{n.get('id')}" for n in page.iter()
                   if n.get("id") and not n.get("id").startswith(f"p{page_number}-")}
        for node in page.iter():
            if node.get("id") in renamed:
                node.set("id", renamed[node.get("id")])
            for key, setting in list(node.attrib.items()):
                if setting.startswith("#") and setting[1:] in renamed:
                    node.set(key, "#" + renamed[setting[1:]])
                elif "url(#" in setting:
                    node.set(key, re.sub(r"url\(#([^)]+)\)",
                                        lambda m: "url(#" + renamed.get(m[1], m[1]) + ")", setting))
        def visit(node, transforms, definition=False):
            definition = definition or node.tag in {f"{{{SVG}}}defs", f"{{{SVG}}}clipPath"}
            transforms = transforms + ([node.get("transform")] if node.get("transform") else [])
            if not definition and node.tag.split("}")[-1] in tags:
                identifier = node.get("id") or f"p{page_number}-g{sum(g['page'] == page_number for g in graphics) + 1:04d}"
                node.set("id", identifier)
                graphics.append({"id": identifier, "page": page_number,
                                 "tag": node.tag.split("}")[-1],
                                 "attributes": {k: v for k, v in node.attrib.items()
                                                if k not in {"id", f"{{{XLINK}}}href"}},
                                 "transforms": transforms})
            for child in node:
                visit(child, transforms, definition)
        visit(page, [])
    return graphics


def value(parent: ET.Element, rule: dict) -> None:
    if "text" in rule:
        element(parent, XSL, "text").text = rule["text"]
    else:
        element(parent, XSL, "value-of", select=rule["xpath"])


def native_field(rule: dict, item: dict, label: str, in_flow: bool = False) -> ET.Element:
    region = rule.get("region", {})
    attrs = {}
    if not in_flow:
        attrs = {"absolute-position": "absolute", "id": label, "overflow": "visible",
                 "left": points(region["x"]), "top": points(region["y"]),
                 "width": points(region["width"]), "height": points(region["height"])}
    if "orientation" in rule and not in_flow:
        attrs["reference-orientation"] = str(rule["orientation"])
    container = ET.Element(f"{{{FO}}}{'block' if in_flow else 'block-container'}", attrs)
    original = item["style"]
    size = rule.get("font_size", float(original.get("font-size", 10)))
    style = {"font-family": original.get("font-family", "Helvetica"),
             "font-size": points(size), "font-weight": original.get("font-weight", "normal"),
             "font-style": original.get("font-style", "normal"),
             "color": original.get("fill", "#000000"), **style_attributes(rule)}
    if rule.get("type") == "checkbox":
        style["font-family"] = rule.get("font_family", "DejaVu Sans")
    container.attrib.update(style)
    parent = container
    if "repeat" in rule:
        parent = element(container, XSL, "for-each", select=rule["repeat"])
    if "max_chars" in rule:
        guard = element(parent, XSL, "if", test=f"string-length({rule['xpath']}) > {rule['max_chars']}")
        element(guard, XSL, "message", terminate="yes").text = (
            f"{label}: value exceeds configured max_chars={rule['max_chars']} in "
            + (f"region {region}." if region else "the table field."))
    block_attrs = {
        "line-height": points(rule.get("line_height", size * 1.2)),
        "text-align": rule.get("align", "left"),
        "wrap-option": "wrap" if rule.get("wrap", True) else "no-wrap",
        "linefeed-treatment": "preserve", "white-space-collapse": "false",
        "white-space-treatment": "preserve", "hyphenate": "false",
        "space-after": points(rule.get("space_after", 0))}
    if in_flow and "repeat" not in rule:
        block = container
        block.attrib.update(block_attrs)
    else:
        block = element(parent, FO, "block", **block_attrs)
    if rule.get("type") == "checkbox":
        choose = element(block, XSL, "choose")
        element(choose, XSL, "when", test=rule["xpath"]).text = "☒"
        element(choose, XSL, "otherwise").text = "☐"
    elif "runs" in rule:
        for run in rule["runs"]:
            inline = element(block, FO, "inline", **style_attributes(run))
            value(inline, run)
            if run.get("gap_after", 0):
                element(block, FO, "leader", **{"leader-pattern": "space",
                                                "leader-length": points(run["gap_after"])})
    else:
        value(block, {"xpath": rule["xpath"]})
    return container


def apply_bindings(pages: list[ET.Element], fragments: list[dict], config: dict,
                   graphics: list[dict] | None = None, overlays: list | None = None,
                   bound_fields: list | None = None, flow_fields: dict | None = None) -> int:
    nodes = {node.get("id"): node for page in pages for node in page.iter() if node.get("id")}
    parents = {child: parent for page in pages for parent in page.iter() for child in parent}
    graphics = {g["id"]: g for g in graphics or []}
    used = set()
    overlays = overlays if overlays is not None else []
    bound_fields = bound_fields if bound_fields is not None else []
    flow_fields = flow_fields if flow_fields is not None else {}
    used_names = set()
    allowed = (SELECTOR_KEYS | set(STYLE_KEYS) |
               {"xpath", "fragments", "render", "region", "position", "align", "wrap", "type",
                "runs", "repeat", "space_after", "line_height", "remove_graphics", "max_chars", "orientation", "name"})
    for index, rule in enumerate(config.get("fields", []), 1):
        label = f"binding-{index}"
        if not isinstance(rule, dict) or rule.keys() - allowed:
            raise ValueError(f"Field #{index}: unknown options or invalid object.")
        field_name = fo_layout.name(rule.get("name", label))
        if field_name in used_names:
            raise ValueError(f"Duplicate field name: {field_name}.")
        used_names.add(field_name)
        in_flow = field_name in flow_fields
        validate_style(rule)
        selectors = rule.get("fragments")
        graphic_control = rule.get("type") == "checkbox" and not {"id", "text", "fragments"} & rule.keys()
        unanchored = in_flow and not {"id", "text", "fragments"} & rule.keys()
        if unanchored:
            selectors = []
        elif graphic_control:
            if type(rule.get("page")) is not int or not 1 <= rule["page"] <= len(pages) or not rule.get("remove_graphics"):
                raise ValueError(f"{label}: a graphical checkbox needs page and remove_graphics.")
            selectors = []
        elif selectors is None:
            selectors = [{key: rule[key] for key in SELECTOR_KEYS & rule.keys()}]
        elif (not isinstance(selectors, list) or not selectors or SELECTOR_KEYS & rule.keys()):
            raise ValueError(f"{label}: fragments must be a nonempty selector array used instead of id/text.")
        selected = [select_fragment(s, fragments, label) for s in selectors]
        identifiers = [item["id"] for item in selected]
        if used.intersection(identifiers) or len(set(identifiers)) != len(identifiers):
            raise ValueError(f"{label}: duplicate binding for a selected fragment.")
        if selected and len({item["page"] for item in selected}) != 1:
            raise ValueError(f"{label}: fragments must be on the same page.")
        page_number = (rule.get("page", flow_fields[field_name]["page"]) if unanchored
                       else rule["page"] if graphic_control else selected[0]["page"])
        if type(page_number) is not int or not 1 <= page_number <= len(pages):
            raise ValueError(f"{label}: invalid source page.")
        anchor = selected[0] if selected else {"style": {}}
        renderer = rule.get("render", "fo" if in_flow or rule.get("type") == "checkbox" else "svg")
        if renderer not in {"fo", "svg"} or rule.get("type", "text") not in {"text", "checkbox"}:
            raise ValueError(f"{label}: invalid render/type.")
        if in_flow and renderer != "fo":
            raise ValueError(f"{label}: fields used in a table require render=fo.")
        if "runs" in rule:
            if not isinstance(rule["runs"], list) or not rule["runs"] or "xpath" in rule:
                raise ValueError(f"{label}: use runs or xpath, not both.")
            for run in rule["runs"]:
                if (not isinstance(run, dict) or run.keys() - (set(STYLE_KEYS) | {"text", "xpath", "gap_after"})
                        or ("text" in run) == ("xpath" in run)):
                    raise ValueError(f"{label}: each run needs exactly one text or xpath.")
                validate_style(run)
                if not isinstance(run.get("text", run.get("xpath")), str):
                    raise ValueError(f"{label}: run values must be strings.")
                if "xpath" in run and not run["xpath"].strip():
                    raise ValueError(f"{label}: run xpath must be nonempty.")
                if "gap_after" in run:
                    number(run["gap_after"], "gap_after")
        elif not isinstance(rule.get("xpath"), str) or not rule["xpath"].strip():
            raise ValueError(f"{label}: 'xpath' must be a nonempty string.")
        if rule.get("type") == "checkbox" and "runs" in rule:
            raise ValueError(f"{label}: checkbox requires xpath instead of runs.")
        if renderer == "svg" and set(rule) & {"runs", "repeat", "region", "type", "wrap", "align",
                                              "space_after", "line_height", "max_chars", "orientation"}:
            raise ValueError(f"{label}: regions, wrapping, runs, repetition and checkboxes require render=fo.")
        if renderer == "fo":
            region = rule.get("region")
            if in_flow:
                if set(rule) & {"region", "position", "orientation"}:
                    raise ValueError(f"{label}: table fields flow inside cells; configure placement in the layout.")
            else:
                if not isinstance(region, dict) or set(region) != {"x", "y", "width", "height"}:
                    raise ValueError(f"{label}: FO needs region x, y, width and height in page points.")
                for key, setting in region.items():
                    number(setting, key, positive=key in {"width", "height"})
            if "position" in rule:
                raise ValueError(f"{label}: use region to position FO fields.")
            for key in {"space_after", "line_height"} & rule.keys():
                number(rule[key], key, positive=key == "line_height")
            if "wrap" in rule and type(rule["wrap"]) is not bool:
                raise ValueError(f"{label}: wrap must be boolean.")
            if rule.get("align", "left") not in {"left", "center", "right", "justify"}:
                raise ValueError(f"{label}: invalid align.")
            if "repeat" in rule and (not isinstance(rule["repeat"], str) or not rule["repeat"].strip()):
                raise ValueError(f"{label}: repeat must be a nonempty XPath node-set expression.")
            if "max_chars" in rule and (type(rule["max_chars"]) is not int or rule["max_chars"] < 1 or "xpath" not in rule):
                raise ValueError(f"{label}: max_chars requires xpath and a positive integer.")
            if "orientation" in rule and (type(rule["orientation"]) is not int or rule["orientation"] not in {0, 90, 180, 270}):
                raise ValueError(f"{label}: orientation must be 0, 90, 180 or 270.")
        removal = rule.get("remove_graphics", [])
        if not isinstance(removal, list) or not all(isinstance(g, str) for g in removal):
            raise ValueError(f"{label}: remove_graphics must be an array of graphic IDs.")
        for identifier in removal:
            if identifier not in graphics or graphics[identifier]["page"] != page_number:
                raise ValueError(f"{label}: unknown graphic or different page: {identifier}.")
            if identifier in used:
                raise ValueError(f"{label}: duplicate graphic removal: {identifier}.")
            used.add(identifier)
            parents[nodes[identifier]].remove(nodes[identifier])
        if renderer == "fo":
            overlay = native_field(rule, anchor, field_name if in_flow else label, in_flow)
            if in_flow:
                flow_fields[field_name]["node"] = overlay
            else:
                overlays.append((page_number, overlay))
            for identifier in identifiers:
                parents[nodes[identifier]].remove(nodes[identifier])
        else:
            node = nodes[identifiers[0]]
            for attr in ("x", "y", "dx", "dy", "rotate"):
                if node.get(attr):
                    node.set(attr, re.split(r"[\s,]+", node.get(attr).strip())[0])
            node.attrib.pop("textLength", None)
            node.attrib.pop("lengthAdjust", None)
            position = rule.get("position", {})
            if not isinstance(position, dict) or position.keys() - {"x", "y", "dx", "dy"}:
                raise ValueError(f"{label}: position accepts x, y, dx and dy in SVG coordinates.")
            for key, setting in position.items():
                node.set(key, str(number(setting, key)))
            node.attrib.update(style_attributes(rule, svg=True))
            node.text = None
            element(node, XSL, "value-of", select=rule["xpath"])
            for identifier in identifiers[1:]:
                parents[nodes[identifier]].remove(nodes[identifier])
        for item in selected:
            item["binding"] = label
            item["render"] = renderer
            if "xpath" in rule:
                item["xpath"] = rule["xpath"]
            if "region" in rule:
                item["region"] = rule["region"]
        used.update(identifiers)
        bound_fields.append({"id": label, "name": field_name, "page": page_number, "fragments": identifiers,
                             "render": renderer, **{key: rule[key] for key in
                             ("xpath", "region", "remove_graphics") if key in rule}})
    return len(config.get("fields", []))


def indent_stylesheet(node: ET.Element, level: int = 0) -> None:
    """Format structure without inserting whitespace into mixed text or SVG text."""
    protected = {f"{{{SVG}}}text", f"{{{SVG}}}tspan", f"{{{XSL}}}text", f"{{{XSL}}}attribute"}
    if (node.tag in protected or node.get(f"{{{XML}}}space") == "preserve"
            or (node.text and node.text.strip())
            or any(child.tail and child.tail.strip() for child in node)):
        return
    if len(node):
        node.text = "\n" + "    " * (level + 1)
        for index, child in enumerate(node):
            indent_stylesheet(child, level + 1)
            child.tail = "\n" + "    " * (level if index == len(node) - 1 else level + 1)


def serialize_stylesheet(stylesheet: ET.Element) -> bytes:
    indent_stylesheet(stylesheet)
    source = ET.tostring(stylesheet, encoding="utf-8", xml_declaration=True).decode("utf-8")
    # Wrap only between attributes, never inside an attribute value or between
    # inline elements. This also keeps xml:space='preserve' text unchanged.
    start_tag = re.compile(r'<([^\s/<>]+)((?:\s+[^\s=/<>]+="[^"]*")*)\s*(/?)>')

    def wrap(match):
        beginning = source.rfind("\n", 0, match.start()) + 1
        indentation = re.match(r"[ \t]*", source[beginning:match.start()]).group()
        if len(indentation) + len(match[0]) <= 120:
            return match[0]
        attrs = re.findall(r'[^\s=/<>]+="[^"]*"', match[2])
        if not attrs:
            return match[0]
        separator = "\n" + indentation + "    "
        return "<" + match[1] + separator + separator.join(attrs) + (" />" if match[3] else ">")

    return (start_tag.sub(wrap, source) + "\n").encode("utf-8")


def convert(source: Path, output: Path, config: dict) -> dict:
    validate_config(config)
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
            page_info.append({"page": page.number + 1, "rotation": page.rotation,
                              "cropbox": list(page.cropbox), "width_pt": page.rect.width,
                              "height_pt": page.rect.height, "text_fragments": len(text)})
            if not text:
                warnings.append(f"Page {page.number + 1}: no editable text found. "
                                "Scans and outlined glyphs require OCR or manual fields.")

    table_pages = fo_layout.layout_pages(config.get("layout", {}), len(page_info))
    flow_fields = {}
    for index, page in table_pages.items():
        for field in fo_layout.field_names({index: page}):
            flow_fields.setdefault(field, {"page": index, "node": None})
    graphics = graphic_index(pages)
    for svg in pages:
        for node in svg.iter():
            font = node.get("font-family")
            if font in config.get("font_map", {}):
                replacement = config["font_map"][font]
                replacement = {"family": replacement} if isinstance(replacement, str) else replacement
                node.attrib.update({"font-" + key: setting for key, setting in replacement.items()})
    nodes = {n.get("id"): n for svg in pages for n in svg.iter() if n.get("id")}
    for item in fragments:
        item["source_style"] = dict(item["style"])
        node = nodes[item["id"]]
        # A full PDF face name may override the normalized family mapping.
        replacement = config.get("font_map", {}).get(item.get("pdf_font"))
        if replacement:
            replacement = {"family": replacement} if isinstance(replacement, str) else replacement
            node.attrib.update({"font-" + key: setting for key, setting in replacement.items()})
        item["style"].update({k: node.get(k) for k in item["style"] if node.get(k) is not None})
    overlays, bound_fields = [], []
    binding_count = apply_bindings(pages, fragments, config, graphics, overlays, bound_fields, flow_fields)
    for item in bound_fields:
        if item["page"] in table_pages and item["name"] not in flow_fields:
            raise ValueError(f"{item['name']}: place this field in the table layout's content.")
        if "region" in item:
            region, page = item["region"], page_info[item["page"] - 1]
            if (region["x"] < 0 or region["y"] < 0
                    or region["x"] + region["width"] > page["width_pt"] + 0.01
                    or region["y"] + region["height"] > page["height_pt"] + 0.01):
                raise ValueError(f"{item['id']}: region lies outside page {item['page']}.")

    stylesheet = ET.Element(f"{{{XSL}}}stylesheet", {"version": "1.0"})
    for prefix, uri in config.get("namespaces", {}).items():
        stylesheet.set(f"xmlns:{prefix}", uri)
    if config.get("namespaces"):
        stylesheet.set("exclude-result-prefixes", " ".join(config["namespaces"]))
    element(stylesheet, XSL, "output", method="xml", encoding="UTF-8", indent="no")
    stylesheet.append(ET.Comment(" Generated PDF layout with explicit XML bindings. "))
    template = element(stylesheet, XSL, "template", match="/")
    root = element(template, FO, "root", **fo_layout.attributes(config.get("layout", {}).get("attributes", {})))
    masters = element(root, FO, "layout-master-set")
    for page, svg in zip(page_info, pages):
        width, height = points(page["width_pt"]), points(page["height_pt"])
        name = f"page-{page['page']}"
        margin = fo_layout.length(table_pages.get(page["page"], {}).get("margin", 0))
        master = element(masters, FO, "simple-page-master", **{
            "master-name": name, "page-width": width, "page-height": height, "margin": margin})
        element(master, FO, "region-body", margin="0pt")
        sequence = element(root, FO, "page-sequence", **{
            "master-reference": name, "force-page-count": "no-force"})
        flow = element(sequence, FO, "flow", **{"flow-name": "xsl-region-body"})
        if page["page"] in table_pages:
            element(flow, XSL, "call-template", name=name)
            continue
        container = element(flow, FO, "block-container", **{
            "absolute-position": "absolute", "left": "0pt", "top": "0pt",
            "width": width, "height": height})
        block = element(container, FO, "block", **{"font-size": "0pt", "line-height": "0pt"})
        graphic = element(block, FO, "instream-foreign-object", **{
            "content-width": width, "content-height": height})
        graphic.append(svg)
        for page_number, overlay in overlays:
            if page_number == page["page"]:
                flow.append(overlay)

    used_sources = fo_layout.append_layout(
        stylesheet, config.get("layout", {}), table_pages,
        {key: value["node"] for key, value in flow_fields.items()},
        lambda selector: select_fragment(selector, fragments, "Layout source"), nodes)
    removed_graphics = {identifier for field in bound_fields for identifier in field.get("remove_graphics", [])}
    for index in table_pages:
        omitted = [item["id"] for item in fragments
                   if item["page"] == index and "binding" not in item and item["id"] not in used_sources]
        if omitted:
            warnings.append(f"Page {index}: table layout omits source text fragments: {', '.join(omitted)}. "
                            "Use source entries or field bindings to include them.")
        omitted_images = [item["id"] for item in graphics if item["page"] == index and item["tag"] == "image"
                          and item["id"] not in used_sources and item["id"] not in removed_graphics]
        if omitted_images:
            warnings.append(f"Page {index}: table layout omits source images: {', '.join(omitted_images)}. "
                            "Use image entries to include them.")
    # Literal result attributes are XSLT attribute value templates. Escape both
    # original PDF attributes and user overrides, never XPath/XSL instructions.
    for node in stylesheet.iter():
        if isinstance(node.tag, str) and node.tag.startswith((f"{{{SVG}}}", f"{{{FO}}}")):
            for name, setting in list(node.attrib.items()):
                node.set(name, setting.replace("{", "{{").replace("}", "}}"))
    payload = serialize_stylesheet(stylesheet)
    ET.fromstring(payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    layout = {"source": source.name, "source_sha256": fingerprint,
              "pymupdf_version": pymupdf.VersionBind, "pages": page_info,
              "fields": fragments, "graphics": graphics, "bindings": bound_fields,
              "bindings_applied": binding_count, "warnings": warnings}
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
        if args.bindings and args.bindings.resolve() in {
                args.output.resolve(), args.output.with_suffix(".layout.json").resolve()}:
            raise ValueError("Output files must not overwrite the bindings file.")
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
