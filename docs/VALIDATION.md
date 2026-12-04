# Visual fidelity verification

Verified on 2026-12-04 against main commit `986f12c`, with Python 3.12.16,
PyMuPDF 1.26.6, lxml 6.1.1, Pillow 13.0.0 and Apache FOP 2.12 / Java.
The XML remains an explicit input; no business rules, document-type selection
or renumbering are implemented.

## Reproduce

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export FOP_BIN=/path/to/fop
python -m unittest discover -s tests -v
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/form.xsl \
  --bindings examples/form/bindings.json
python scripts/render_checked.py --xsl output/form.xsl --xml examples/form/data.xml \
  --config examples/fop.xconf -o output/form.pdf
```

Configure the real font paths in `examples/fop.xconf`; tests accept a custom
configuration through `FOP_CONFIG`. The source PDF need not exist after conversion.

For the synthetic form's static/dynamic runs and identical-DPI comparisons,
use the commands in [the example README](../examples/form/README.md).

To inspect the **FO actually transformed by FOP**, independently of lxml:

```bash
"$FOP_BIN" -xml examples/form/data.xml -xsl output/form.xsl -foout output/fop-transform.fo
```

To reproduce the older converter's dynamic behavior with the same synthetic
PDF and XML, then compare it against the new output:

```bash
git show 986f12c:pdf_to_xsl.py > output/converter-before.py
python output/converter-before.py examples/form/demo.pdf -o output/before.xsl \
  --bindings examples/form/legacy-bindings.json
"$FOP_BIN" -c examples/fop.xconf -xml examples/form/data.xml \
  -xsl output/before.xsl -pdf output/before.pdf
python scripts/compare_pdfs.py output/before.pdf output/form.pdf \
  --output-dir output/dynamic-comparison --dpi 144 \
  --crop remarks:20,176,772,242 --crop references:20,300,772,340
```

This last comparison demonstrates deliberate layout/data-binding improvements;
it is not a static reconstruction score. The legacy configuration only expresses
features supported by the older converter (single SVG fragment substitutions).

## Tests and real FOP results

`FOP_BIN=... python -m unittest discover -s tests -v`: **27 tests passed**, including
all six original tests. Without FOP the integration cases are explicitly skipped.

| Check | Observed result |
| --- | --- |
| CLI/selectors | Existing flags and id/text/page/occurrence bindings continue to work; ambiguity/duplicates fail before output. SVG and no-binding modes remain available. |
| PDF metadata and typography | Matched all 35 visible text fragments in the synthetic PDF to span metadata; recovered weight/style when simulated SVG face metadata was absent, including subset-prefixed families. |
| Actual PDF fonts | Four dynamic reference captions use **Helvetica-Bold, 8 pt**, values **Helvetica, 7 pt**. Static mixed text retains normal, bold and italic faces/color. Mapping Helvetica to DejaVu Sans produces actual DejaVuSans-Bold/Oblique faces, not just FO attributes. |
| Spacing/placement | Measured all three dynamic inter-reference gaps at **14 pt**, within 0.01 pt; phone x=545 pt beside the address; work and customer orders appear once in distinct regions. |
| Fragment groups/repeats | All selected illustrative fragments removed; the final words of the long remark and a second repeated paragraph survive in the PDF. NRD prints once, without its field name, above the unchanged notice. |
| Checkboxes | DejaVu Sans is embedded for ☒/☐. Both state combinations render; explicitly selected vector crosses/boxes disappear. Nearby labels, borders, gray fill and raster images remain. Graphical controls can retain all fixed text. |
| FOP's XSLT transformation | FOP/JAXP `-xml/-xsl` and `-foout` checked independently; emitted region attributes/text agree with lxml. FOP renders of JAXP versus lxml FO have identical 144 dpi pixels on the synthetic dynamic page. |
| Geometry/resources | Original rotated page remains 200×400 pt at 90°; baseline metadata is checked after rotation. SVG resource IDs are unique across multiple pages, with local image references preserved. |
| Negative diagnostics | Vertical overflow, horizontal overflow, unavailable font and unavailable Chinese glyph each produce diagnostics and are rejected by the checked renderer. `max_chars` terminates both lxml and FOP transformations with a binding ID. |
| Inputs/runtime | PDF, XML and font-config hashes unchanged by tests. Source/binding overwrite attempts fail. FOP renders successfully after the original PDF is temporarily removed. |

All successful checked synthetic renders completed without font,
glyph or overflow warnings. Negative cases deliberately trigger warnings and do
not publish a PDF. These checks inspect the output as well as process status.

## Native table templates and formatting

The explicit layout in
[table-bindings.json](../examples/form/table-bindings.json) generates
[table-template.xsl](../examples/form/table-template.xsl): shared
`xsl:attribute-set` styles, named page/field templates, five native FO tables,
column spans, nested address/contact/control/footer tables and an embedded PNG.
The configured page contains **zero SVG elements or SVG background**. Every
source text fragment is accounted for, so the complete example emits no omitted
content diagnostics.

```bash
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/table.xsl \
  --bindings examples/form/table-bindings.json
python scripts/render_checked.py --xsl output/table.xsl --xml examples/form/data.xml \
  --config examples/fop.xconf -o output/table.pdf
```

![Explicit native table layout](validation/native-table-page.png)

Additional real FOP checks verify:

- Native tables render through FOP/JAXP and lxml with the same transformed text;
  actual caption/value faces are Helvetica-Bold 8 pt / Helvetica 7 pt. Checkbox
  glyphs use embedded DejaVu Sans and the source PNG is embedded in the PDF.
- Contacts align beside the address in nested cells, instead of using absolute
  positions. Both order values appear once; illustrative fragments disappear.
- 120 explicitly repeated XML items survive exactly once across continuation
  pages, with the configured table header on every page.
- Unknown fields/styles, incompatible absolute placements and reuse of replaced
  fixed text fail before writing. Omitted fixed source text or images produce a diagnostic.
- Both lxml and FOP enforce named table fields' character limits; FOP overflow
  warnings still cause the checked renderer to reject delivery.
- Compact and formatted stylesheets produce **identical 144 dpi pixels** in both
  SVG and native-table modes. Structural indentation and line wrapping between
  attributes preserve mixed text, literal whitespace, XML namespaces and braces.
- The native stylesheet renders with the original PDF temporarily unavailable.
  No PDF or external image file is needed during FOP rendering.

The native example's geometry is **defined by its bindings**; its layout is not
a pixel-level reconstruction of the original drawing. Table widths, rows,
margins and styles are explicit. There is no automatic recognition of a PDF's
semantic tables or document-specific logic. Existing SVG layouts retain their
fixed-position reproduction behavior.

## Static reproduction: identical original values

The synthetic fixture has one 792×612 pt landscape page. The static run changes
no field values and uses the original standard Helvetica faces. Every source
text fragment has matching PDF span metadata.

At **144 dpi**, using the same PyMuPDF rasterizer for each input, the static
comparison records mean absolute RGB error and the percentage of pixels whose
maximum channel difference exceeds 16. The measured values and input-preservation result are
in [synthetic-static-metrics.json](validation/synthetic-static-metrics.json).
Source and rendered PDF hashes are checked before and after comparison.

Full pages, contacts, reference rows, control crops, 50% overlays and
inverted difference images were visually reviewed locally. Residual differences
are visible mainly along glyph/stroke edges and raster artwork, consistent with
font metric rounding, antialiasing and image rendering. This is not pixel-perfect
reconstruction. The new static output does not claim a dramatic improvement over
the older SVG export; the demonstrated gains are configurable field layout,
reliable mixed-face handling and the removal of stale dynamic source content.

## Synthetic visual evidence

Same source PDF and XML, before/after dynamic bindings:

![Long remarks: old single fragment leaves sample text and runs off the page; new region wraps and replaces both fragments](validation/dynamic-remarks.png)

![References: old fixed distant positions; new 8pt bold captions, 7pt normal values and 14pt gaps](validation/dynamic-references.png)

![Checkbox state comes from XML and the old vector mark is removed](validation/dynamic-checkboxes.png)

Static original/result reference crop, with identical source values:

![50 percent overlay of synthetic static reproduction](validation/static-references-overlay.png)

![Inverted difference image; dark pixels indicate differences](validation/static-references-difference.png)

[Full dynamic synthetic page](validation/dynamic-full-page.png).

## Remaining limits

- Explicit FO regions remain fixed viewports and overlays. Configured native
  tables can grow and continue onto new pages; header, keep, span and page-break
  decisions belong in the layout mapping. Structure is not inferred from the PDF.
- Native FO uses FOP font metrics and line boxes; set its region top/leading
  explicitly to match a source baseline. The source SVG remains positioned by
  its original character coordinates. Native overlays cannot reproduce every
  original clipping/blending relationship automatically.
- Legacy SVG substitutions have no metric-based overflow diagnostics. Use FO
  regions and `render_checked.py` for bounded content. Direct FOP invocation must
  inspect logs; FOP 2.12's `error-if-overflow` can clip and return status zero.
- Font files/triplets and glyph coverage need manual configuration. Warnings are
  not a complete Unicode audit: an exploratory FOP 2.12/Helvetica probe omitted
  U+1F680 without warning even though it survived into FO. The verified text is
  Latin with accents plus DejaVu checkbox glyphs; non-BMP and complex scripts
  require separate font and final-PDF checks.
- A mark combined with unrelated artwork in one path/image needs manual splitting
  or source preparation. Graphic IDs do not recognize semantic controls. Scans,
  outlined text and complex SVG effects retain their existing limitations.
- General table recognition, automatic layout design, OCR, business rules and XML
  mutation remain outside this change. FOP handles flow for explicitly configured tables. A perfect reconstruction of arbitrary PDFs is not
  promised.
