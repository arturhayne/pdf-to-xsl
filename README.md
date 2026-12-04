# PDF to XSL-FO

Convert a PDF's fixed layout into an XSLT 1.0 stylesheet for Apache FOP.
The stylesheet embeds SVG paths, editable text and images, and can replace
selected text fragments with XML values through JSON/XPath bindings.
The generated stylesheet does not need the original PDF at runtime.

This is a layout reconstruction tool. It does not infer semantic `fo:table`
structures or business-specific XML mappings.

## Install

Python 3.10 or later is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate`.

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

Bindings insert `xsl:value-of` expressions into the selected SVG text fragments.
Instead of `text`, use an `id` from the generated index. Repeated text can be
disambiguated with `page` and/or `occurrence`, both numbered from 1. Occurrence
is counted after filtering by page, in the order shown in the index.
Ambiguous, missing and duplicate selections fail before writing the output.

Optional binding properties:

- `font_size`: override the selected text fragment's font size in SVG units.
- `source_sha256`: top-level PDF fingerprint copied from the index to reject
  bindings intended for another PDF.
- `font_map`: top-level object mapping PDF font-family names to installed fonts,
  for example `{"Arial": "Helvetica"}`.
- `namespaces`: top-level XML namespace prefixes used by XPath expressions.

Example for namespaced XML:

```json
{
  "namespaces": {"d": "urn:example:document"},
  "fields": [
    {"text": "SAMPLE ORGANIZATION", "xpath": "/d:document/d:organization"}
  ]
}
```

XPath expressions are evaluated from the document root. XML bindings are
explicit: the converter cannot determine which input XML field a printed
value represents. Keep the PDF, converter version and bindings together;
fragment IDs belong to that extraction.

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

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Five tests run without FOP. Set `FOP_BIN` to enable the sixth test, which renders
an actual PDF and verifies its text, page count and rotated page dimensions:

```bash
FOP_BIN=/path/to/fop python -m unittest discover -s tests -v
```

Verified with Python 3.12.16, PyMuPDF 1.26.6 and Apache FOP 2.12. The test suite
covers XML namespaces and escaping, ambiguous bindings, page geometry,
rotation, vector paths, scanned pages and input protection.

## Limitations

- Best suited to PDFs containing extractable text and fixed form layouts.
- Scanned pages remain images; outlined text remains paths. The converter
  reports pages with no editable text. OCR and manual field placement are
  separate steps.
- Original fonts must be available to FOP, or replaced with `font_map`.
- Dynamic fields occupy one line and retain the starting position. Long values
  can cross form boundaries. Automatic text wrapping, growing rows and dynamic
  pagination require further template development.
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
