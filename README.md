# PDF to XSL-FO

Convert a PDF's fixed layout into an XSLT 1.0 stylesheet for Apache FOP.
Use explicit table/cell bindings to generate native XSL-FO, or retain the PDF
drawing through SVG. Selected fields receive XML values through XPath bindings.
Generated stylesheets are indented and organized into named templates when
using table layouts.
The generated stylesheet does not need the original PDF at runtime.

This is a layout reconstruction tool. It does not infer semantic `fo:table`
structures or business-specific XML mappings.

## Install

Python 3.10 or later is required.

Install the runtime dependency directly:

```bash
python3 -m pip install PyMuPDF==1.26.6
```

A virtual environment is optional. `requirements.txt` lists the same dependency.
The converter and the native table builder use no other runtime packages.

## Convert a PDF

```bash
python pdf_to_xsl.py input.pdf -o output/template.xsl
```

This creates:

- `output/template.xsl`: the XSLT stylesheet producing XSL-FO with embedded SVG.
- `output/template.layout.json`: a text index with IDs, original values, styles
  and positions.

Without bindings, the output preserves the values printed in the input PDF.

## Map text to XML

Create a bindings file:

```json
{
  "fields": [
    {"text": "SAMPLE ORGANIZATION", "xpath": "/document/organization"},
    {"text": "DEMO-0001", "xpath": "/document/reference"}
  ]
}
```

```bash
python pdf_to_xsl.py input.pdf -o output/template.xsl --bindings bindings.json
```

Bindings insert `xsl:value-of` expressions into selected SVG text fragments by
default. Existing `id`, `text`, `page` and `occurrence` selectors retain their
meaning; page and occurrence are numbered from 1. Occurrence is counted after
filtering by page, in index order. Ambiguous, missing and duplicate selections
fail before writing output. Without bindings, source values remain unchanged.

The text index records the original font face/flags, displayed page baseline,
bounding box, local SVG positions/transforms, source style and mapped style.
Page dimensions, crop box and rotation are also recorded. The converter combines
SVG style with PDF span metadata, removes subset prefixes from family names and
keeps bold/italic face information separate from the family.

Top-level options:

| Option | Meaning |
| --- | --- |
| `source_sha256` | PDF fingerprint from the index; rejects a different source. |
| `font_map` | Family or exact PDF face name mapped to an installed family. A string changes family only, retaining weight/style. An object such as `{"family":"Helvetica","weight":"bold","style":"italic"}` explicitly overrides those properties. |
| `namespaces` | Prefix-to-URI map for explicit XML XPath expressions. |
| `fields` | Ordered bindings; named table fields, fixed FO regions or SVG substitutions. |
| `layout` | Optional explicit native tables/cells, margins and shared styles. |

For example, `{"font_map":{"Arial":"Helvetica"}}` keeps bold and italic
spans independent. Fonts are not extracted or embedded automatically. Supply
font files and face triplets through FOP configuration, or choose an explicit
replacement. Verify actual faces in the rendered PDF: an XSL attribute alone
does not prove that FOP loaded the requested font.

Example for namespaced XML:

```json
{
  "namespaces": {"d": "urn:example:document"},
  "fields": [
    {"text": "SAMPLE ORGANIZATION", "xpath": "/d:document/d:organization"}
  ]
}
```

XPath expressions start at the document root. Within an explicit field or row
repeat, relative expressions use the current item; absolute paths still use the
root. XML bindings are explicit: the converter cannot determine which input XML field a printed
value represents. Keep the PDF, converter version and bindings together;
fragment IDs belong to that extraction.

## Generate editable tables and cells

For structured output, define `layout` in the bindings. The configured pages use
**native `fo:table`, `fo:table-row`, `fo:table-cell` and `fo:block`**, with no SVG
background. The generated XSL includes shared `xsl:attribute-set` styles and
named templates for pages and fields. It is formatted with four-space indentation
and wraps long attribute lists without modifying text or attribute values.

A complete fictional example is in [examples/form/table-bindings.json](examples/form/table-bindings.json).
[The generated XSL](examples/form/table-template.xsl) can also be inspected directly.

```bash
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/form.xsl \
  --bindings examples/form/table-bindings.json
python scripts/render_checked.py --xsl output/form.xsl --xml examples/form/data.xml \
  --config examples/fop.xconf -o output/form.pdf
```

A small mapping looks like this:

```json
{
  "fields": [
    {"name":"reference", "text":"DEMO-0001", "xpath":"/document/reference", "font_size":10}
  ],
  "layout": {
    "styles": {"cell":{"border":"0.5pt solid black", "padding":"3pt"}},
    "pages": [{
      "page":1, "margin":24,
      "content":[{"table":{
        "columns":["30%", "70%"],
        "rows":[{"cells":[
          {"style":"cell", "content":[{"text":"Reference"}]},
          {"style":"cell", "content":[{"field":"reference"}]}
        ]}]
      }}]
    }]
  }
}
```

Table fields use an optional `name` (otherwise `binding-1`, `binding-2`, ...).
Referencing a field in `layout` makes it native FO. Its cell controls placement;
omit `region`, `position` and `orientation` from that field. Existing font, runs,
wrapping, repetition and checkbox options still apply. A new table field may omit
a PDF selector and take its value entirely from XML. Such fields default to
Helvetica at 10 pt; set their font options explicitly to match your cell styles.

| Layout entry | Purpose |
| --- | --- |
| `layout.attributes` | Standard FO properties inherited from `fo:root`, as string values. |
| `layout.styles` | Named property maps emitted as reusable `xsl:attribute-set` declarations. |
| `layout.pages` | Source page numbers, explicit margins and content. Page dimensions come from the PDF. |
| `table.columns` | Widths as points (numbers) or FO lengths/percentages (strings). |
| `table.header`, `table.rows` | Header/body row arrays; FOP repeats a configured header on continuation pages. |
| Row `repeat` | XPath node-set generating a `fo:table-row` per item. Relative field XPath then addresses that item. |
| Cell `content` | Ordered text, source, field, image and nested-table entries. |
| `attributes`, `style` | Standard FO property overrides and a shared style name, on rows, cells or content. Use `number-columns-spanned` for merged cells. |
| `{"source":{"text":"..."}}` | Fixed PDF text selected by id/text/page/occurrence, with its mapped font styling. |
| `{"field":"reference"}` | A call to the named field template, supporting XML values, mixed runs and checkboxes. |
| `{"image":"p1-image_1"}` | An indexed embedded PDF image, emitted as `fo:external-graphic` with a self-contained data URI. Configure its dimensions through attributes. |
| `{"text":"Fixed label"}` | A literal block defined by the mapping. |

Only content explicitly placed in a native layout is included. Omitted source
text/images produce diagnostics listing fragment IDs. A selected value cannot also be
reused as fixed source text; unknown fields/styles and incompatible placements
fail before output. Drawing paths are replaced by the borders/backgrounds you
define in the cells; images must be placed explicitly. This configuration does
not infer the structure or meaning of arbitrary PDF tables.

Native tables flow according to FOP: paragraphs and repeated rows can grow onto
continuation pages. Column widths, margins, keep rules, spans and page breaks are
manual layout decisions. Pages without a `layout` entry retain the SVG drawing.
Both paths preserve the current CLI and standalone rendering without the PDF.

## Regions, mixed styles and repeated content

Use `render: "fo"` for fields that need native FOP wrapping or repetition:

```json
{
  "fields": [{
    "fragments": [{"text":"FIRST SOURCE FRAGMENT"}, {"text":"SECOND SOURCE FRAGMENT"}],
    "render": "fo",
    "region": {"x":24, "y":192, "width":730, "height":105},
    "repeat": "/document/remarks/remark",
    "xpath": ".",
    "font_family": "Helvetica",
    "font_size": 7,
    "font_weight": "normal",
    "line_height": 9,
    "space_after": 2
  }]
}
```

All selected fragments are removed, then a single field replaces them. Select
only the values to keep fixed source legends. For a composed reference row,
select its original captions and values and use `runs` to recreate the captions
explicitly. Each run has exactly one literal `text` or `xpath`, independent font
properties, and optional `gap_after` in points. This keeps short values close
together without guessing column widths. `runs` replaces the field's `xpath`.

```json
"runs": [
  {"text":"HDN: ", "font_family":"Helvetica", "font_weight":"bold", "font_size":8},
  {"xpath":"/document/hdn", "font_weight":"normal", "font_size":7, "gap_after":14},
  {"text":"CDN: ", "font_family":"Helvetica", "font_weight":"bold", "font_size":8},
  {"xpath":"/document/cdn", "font_weight":"normal", "font_size":7}
]
```

| Field option | Meaning |
| --- | --- |
| `fragments` | Nonempty selector array, instead of a single id/text selector. Each selection must be unique and on the same page. Works with SVG too: inserts at the first fragment and removes the rest. |
| `font_family`, `font_size`, `font_weight`, `font_style`, `color` | Explicit overrides; unspecified properties inherit the first selected fragment. Sizes are points in FO, original SVG units in SVG. |
| `letter_spacing`, `word_spacing` | Explicit spacing in points (FO) or SVG units (SVG). |
| `position` | SVG-only x/y/dx/dy overrides in the original local coordinate system, before its unchanged transforms. |
| `region` | For fixed FO regions: x/y/width/height in displayed page points, measured from top left after page rotation. Required in this mode and confined to the page. Table fields use their cells instead. |
| `line_height`, `space_after` | FO line height and spacing after each repeated block in points. |
| `wrap` | FO boolean, default true. Preserves explicit newlines. False keeps a single line, with overflow diagnostics. |
| `align` | FO left/center/right/justify; default left. SVG keeps original character coordinates/alignment. |
| `orientation` | Fixed FO region reference orientation: 0, 90, 180 or 270 degrees; default 0. |
| `repeat` | FO XPath node-set; creates a block per node. `xpath`/run expressions are then relative to that node; absolute paths still address the document root. No automatic table recognition. |
| `max_chars` | Optional positive integer with `xpath`: conservative application limit, enforced by terminating XSLT message. Does not replace FOP's metric-based layout checks. |
| `remove_graphics` | Explicit graphic IDs from the index. Removes only those elements, on the selected page; no white rectangle masking. |

Field regions have `overflow="visible"`: no automatic clipping or font reduction.
FOP emits warnings when text exceeds the width/height. **Use the checked renderer
below before accepting an output.** FOP 2.12 can exit successfully after an
overflow; even `error-if-overflow` may clip and return zero. Arbitrarily long
content cannot fit a fixed region or create pages automatically. Expand/reposition
regions or manually develop pagination. Legacy SVG fields remain single-line,
unbounded substitutions; FOP cannot diagnose their SVG text extents. Choose FO
regions when fitting/overflow checks are required.

## Checkboxes

A text-based control can use the normal selector plus `type: "checkbox"` and a
region. A graphical control can omit id/text, specify `page`, and explicitly
remove its box/mark graphic IDs:

```json
{
  "type":"checkbox", "page":1,
  "xpath":"/document/approved = 'true'",
  "region":{"x":379,"y":348,"width":12,"height":13},
  "remove_graphics":["p1-g0008","p1-g0009","p1-g0010"],
  "font_family":"DejaVu Sans", "font_size":10
}
```

Controls use native FO, rendering ☒ or ☐. Supply a font containing both glyphs.
XPath 1.0 boolean conversion matters: `/document/approved` tests existence, so
an element containing `false` would still be true. Use an explicit value test.

The layout index includes graphic IDs, SVG attributes and transforms. Inspect
those before selecting a control's graphic elements. Labels, cell borders,
shading and images remain unless explicitly selected. A PDF may combine a mark
and unrelated artwork into one path, or flatten them into one image. Splitting
that artwork/removing raster marks requires manual preparation; this converter
does not infer or mask them. Source IDs are extraction-specific, so pin bindings
with `source_sha256` when distributing a template configuration.

## Run the synthetic example

The example generator creates a fictional form with no customer data.

```bash
python examples/make_demo.py
python pdf_to_xsl.py examples/demo.pdf -o output/demo.xsl --bindings examples/bindings.json
```

Install Java and Apache FOP separately, then render:

```bash
fop -xml examples/data.xml -xsl output/demo.xsl -pdf output/demo.pdf
```

For additional fonts, pass the normal FOP configuration:

```bash
fop -c fop.xconf -xml examples/data.xml -xsl output/demo.xsl -pdf output/demo.pdf
```

A stylesheet without dynamic fields can use any valid input XML, such as
`<document/>`.

## Render with diagnostics and compare

The optional checked renderer calls **FOP's own XSLT 1.0 processor** and saves its
complete log. It checks exit status and warnings, including font substitution,
missing glyphs and overflow. A rejected render does not publish/replace the PDF.
The log includes configured region IDs, pages and sizes to help locate overflow.
The stylesheet itself still works directly with the normal FOP CLI.

```bash
export FOP_BIN=/path/to/fop
python scripts/render_checked.py --xsl output/demo.xsl --xml examples/data.xml \
  --config examples/fop.xconf -o output/demo.pdf
python scripts/compare_pdfs.py examples/demo.pdf output/demo.pdf \
  --output-dir output/comparison --dpi 144 --crop header:24,24,588,70
```

The comparison script uses PyMuPDF for both inputs at identical DPI, producing
pages, crops, 50% overlays, difference images and metrics. Install the development
requirements for Pillow. For static fidelity, use **the original values**, e.g.
a stylesheet with no dynamic fields and `<document/>`. Compare dynamic changes
separately; changing the data deliberately changes pixels.

See [the configurable form example](examples/form/README.md) for wrapping,
fragment groups, compact mixed-style references, unlabeled NRD, separate orders
and both checkbox states.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
FOP_BIN=/path/to/fop python -m unittest discover -s tests -v
```

`FOP_CONFIG=/path/to/fop.xconf` overrides the test font configuration; the
bundled config uses Linux DejaVu paths. Tests without FOP exercise selectors,
geometry, metadata/style preservation, resource IDs, namespaces, escaping and
input protection. Integration tests use real FOP both directly with XML/XSL
and with FO transformed by lxml, inspect PDF faces/weights/positions, compare
pixels, invert checkbox states, and verify that overflow/missing fonts are
rejected. See [measured results and limitations](docs/VALIDATION.md).

## Limitations

- Best suited to PDFs containing extractable text and fixed form layouts.
- Scanned pages remain images; outlined text remains paths. The converter
  reports pages with no editable text. OCR and manual field placement are
  separate steps.
- Original fonts must be available to FOP, or replaced with `font_map`.
- Default SVG fields retain one starting position. FO regions wrap/repeat within
  explicit bounds, and require overflow checking. Configured tables can grow and
  continue on other pages; their structure and pagination constraints are manual.
- PDF signatures, interactive fields, links and document semantics are not
  transferred. Visible marks in the input can remain in the generated layout.
- SVG effects and complex PDF features may require visual corrections.

The converter runs locally. It does not call AI services, upload PDF content
or train a model.

## Dependencies

- [PyMuPDF SVG export](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_svg_image)
- [Apache FOP SVG support](https://xmlgraphics.apache.org/fop/2.12/graphics.html#svg)
- [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright)

Dependencies retain their own licenses. This repository does not redistribute
PyMuPDF or Apache FOP binaries.
