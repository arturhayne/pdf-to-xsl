# Explicit form bindings

`make_demo.py` builds a fictional Letter landscape form. `data.xml` contains
fictional data. All placement and XML mapping are in `bindings.json`, not in
the converter.

```bash
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/form.xsl \
  --bindings examples/form/bindings.json
python scripts/render_checked.py --xsl output/form.xsl --xml examples/form/data.xml \
  --config examples/fop.xconf -o output/form.pdf
```

Set `FOP_BIN=/path/to/fop` first, or supply `--fop-bin /path/to/fop`.
The example FOP config expects DejaVu Sans in `/usr/share/fonts/truetype/dejavu`;
adjust it for your machine. Helvetica uses the standard FOP PDF faces.

The example explicitly configures:

- Phone/fax beside the address, without moving the organization text.
- Four references in a single content-sized inline row: Helvetica Bold **8 pt**
  captions, normal **7 pt** values, **14 pt** gaps. No equal-width columns.
- Distinct work-order and customer-order XPath values and regions.
- Two source remarks replaced by repeated XML paragraphs that wrap at 730 pt.
- An unlabeled note, immediately above a fixed notice.
- A checkbox with a vector box and X: its three graphic IDs are removed, while
  surrounding borders, gray shading, labels and images are retained. The XML
  sets this control to false and the second control to true.

The repeated remarks' `xpath: "."` is relative to each node selected by `repeat`.
Everything else uses absolute XPath. Replace the expressions with your own
namespaced XML paths. Nothing in the converter selects a document type or
interprets these field names.

## Compare static reproduction with identical values

For a fidelity comparison, keep every source value: generate a stylesheet
without dynamic bindings. The XML input is then ignored by the template.

```bash
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/static.xsl
python scripts/render_checked.py --xsl output/static.xsl \
  --xml examples/form/data.xml --config examples/fop.xconf -o output/static.pdf
python scripts/compare_pdfs.py examples/form/demo.pdf output/static.pdf \
  --output-dir output/comparison --dpi 144 \
  --crop header:20,32,772,144 --crop references:20,300,772,340
```

The output contains original/result pages, 50% overlays, difference images and
JSON metrics, all at the same resolution. Dark pixels in difference images
identify changes. Dynamic replacements are a separate check, not a static
fidelity score. See [recorded verification](../../docs/VALIDATION.md).

Select every illustrative fragment and graphic you intend to replace. The
converter does not identify sample data automatically. Use the generated index
to write selectors for your own PDF, and copy its `source_sha256` into the
bindings file to pin that mapping to that PDF.

These are fixed page regions. Longer data may require increasing a region,
repositioning other fields, or manually developing a flowing multipage template.
`render_checked.py` rejects FOP warnings instead of delivering overflow.

## Native table layout

To generate an XSL built from native tables and cells, use `table-bindings.json`:

```bash
python examples/form/make_demo.py
python pdf_to_xsl.py examples/form/demo.pdf -o output/table.xsl \
  --bindings examples/form/table-bindings.json
python scripts/render_checked.py --xsl output/table.xsl --xml examples/form/data.xml \
  --config examples/fop.xconf -o output/table.pdf
```

The [generated stylesheet](table-template.xsl) is included for review. It uses
shared styles, a named page template, named field templates, five native tables
(including nested address/contact/control/footer tables), an embedded image, and no SVG.
It can be rendered directly with FOP and `data.xml`, without Python or the PDF:

```bash
fop -c examples/fop.xconf -xml examples/form/data.xml \
  -xsl examples/form/table-template.xsl -pdf output/table.pdf
```

`layout.pages[].content` defines the structure. Rows contain cells, and cells
contain fixed source text, literal labels, field calls, images or nested tables.
FO properties such as `number-columns-spanned`, borders, background colors and
padding are explicit in `attributes` or shared `styles`. A table's optional
`header` repeats on continuation pages. A row's optional `repeat` selects XML
items; relative field expressions then run in each item's context.

The table example maps every source text fragment. The converter reports source
text or images omitted from a configured page. Geometry is controlled by the tables;
these pages do not carry the original SVG drawing underneath. The explicit
region example above remains available with `bindings.json`.
