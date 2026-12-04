"""Behavior checks. Run: python -m unittest discover -s tests -v"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import pymupdf
from lxml import etree

import pdf_to_xsl as converter


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.pdf = self.folder / "source.pdf"
        self.xsl = self.folder / "result.xsl"
        with pymupdf.open() as document:
            page = document.new_page(width=300, height=200)
            page.draw_rect(pymupdf.Rect(10, 10, 290, 190), color=(0, 0, 0))
            page.insert_text((25, 50), "COMPANY", fontsize=12)
            page.insert_text((25, 80), "Reference 123", fontsize=10)
            page = document.new_page(width=400, height=200)
            page.insert_text((25, 50), "COMPANY", fontsize=12)
            page.set_rotation(90)
            document.save(self.pdf)

    def tearDown(self):
        self.temp.cleanup()

    def transform(self, xml):
        transform = etree.XSLT(etree.parse(str(self.xsl)))
        return transform(etree.fromstring(xml.encode()))

    def test_dynamic_namespaced_values_and_literal_braces(self):
        config = {
            "namespaces": {"d": "urn:demo"},
            "font_map": {"Helvetica": "A{B}C"},
            "fields": [{"text": "COMPANY", "page": 1,
                        "xpath": "/d:document/d:company"}],
        }
        layout = converter.convert(self.pdf, self.xsl, config)
        fo = self.transform('<document xmlns="urn:demo"><company>ACME &amp; Filhos &lt;2026&gt;</company></document>')
        ns = {"fo": converter.FO, "svg": converter.SVG}
        self.assertEqual(fo.xpath("count(//fo:page-sequence)", namespaces=ns), 2)
        self.assertEqual(fo.xpath("string(//svg:tspan[@id='p1-t0001'])", namespaces=ns),
                         "ACME & Filhos <2026>")
        self.assertEqual(fo.xpath("string(//svg:tspan[@id='p2-t0001'])", namespaces=ns), "COMPANY")
        self.assertEqual(fo.xpath("string((//svg:text)[1]/@font-family)", namespaces=ns), "A{B}C")
        self.assertEqual(len(fo.xpath("//svg:tspan[@id='p1-t0001']/@x", namespaces=ns)[0].split()), 1)
        self.assertEqual(layout["bindings_applied"], 1)

    def test_ambiguous_bindings_fail_before_writing(self):
        with self.assertRaisesRegex(ValueError, "matched 2"):
            converter.convert(self.pdf, self.xsl, {
                "fields": [{"text": "COMPANY", "xpath": "/document/company"}]})
        self.assertFalse(self.xsl.exists())

    def test_rotated_page_dimensions_and_vector_paths(self):
        layout = converter.convert(self.pdf, self.xsl, {})
        fo = self.transform("<document/>")
        ns = {"fo": converter.FO, "svg": converter.SVG}
        masters = fo.xpath("//fo:simple-page-master", namespaces=ns)
        self.assertEqual((masters[1].get("page-width"), masters[1].get("page-height")),
                         ("200pt", "400pt"))
        self.assertTrue(fo.xpath("//svg:path", namespaces=ns))
        self.assertEqual(layout["pages"][1]["width_pt"], 200)
        self.assertEqual(layout["pages"][1]["rotation"], 90)
        second = next(f for f in layout["fields"] if f['page'] == 2)
        self.assertEqual(second['baseline'], [150, 25])

    def test_scan_is_preserved_and_reported(self):
        with pymupdf.open(self.pdf) as original:
            bitmap = original[0].get_pixmap().tobytes("png")
        scan = self.folder / "scan.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=300, height=200)
            page.insert_image(page.rect, stream=bitmap)
            document.save(scan)
        layout = converter.convert(scan, self.xsl, {})
        fo = self.transform("<document/>")
        images = fo.xpath("//svg:image", namespaces={"svg": converter.SVG})
        self.assertEqual(len(layout["fields"]), 0)
        self.assertEqual(len(layout["warnings"]), 1)
        self.assertTrue(images[0].get(f"{{{converter.XLINK}}}href").startswith("data:image/"))

    def test_source_and_bindings_are_checked(self):
        before = self.pdf.read_bytes()
        with self.assertRaises(ValueError):
            converter.convert(self.pdf, self.pdf, {})
        with self.assertRaisesRegex(ValueError, "different PDF"):
            converter.convert(self.pdf, self.xsl, {"source_sha256": "wrong"})
        self.assertEqual(self.pdf.read_bytes(), before)
        config = self.folder / "bad.json"
        config.write_text(json.dumps({"namespaces": {"xsl": "urn:override"}}))
        with self.assertRaisesRegex(ValueError, "reserved"):
            converter.read_bindings(config)

    @unittest.skipUnless(os.environ.get("FOP_BIN"), "Set FOP_BIN to run the PDF round trip.")
    def test_fop_renders_dynamic_values_and_rotated_pages(self):
        converter.convert(self.pdf, self.xsl, {"fields": [
            {"text": "COMPANY", "page": 1, "xpath": "/document/company"}]})
        xml = self.folder / "data.xml"
        xml.write_text("<document><company>ACME &amp; Sons</company></document>")
        output = self.folder / "rendered.pdf"
        result = subprocess.run([os.environ["FOP_BIN"], "-xml", str(xml), "-xsl", str(self.xsl),
                                 "-pdf", str(output)], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        with pymupdf.open(output) as pdf:
            self.assertEqual(len(pdf), 2)
            self.assertIn("ACME & Sons", pdf[0].get_text())
            self.assertIn("Reference 123", pdf[0].get_text())
            self.assertNotIn("COMPANY", pdf[0].get_text())
            self.assertIn("COMPANY", pdf[1].get_text())
            self.assertEqual(tuple(pdf[1].rect), (0, 0, 200, 400))


if __name__ == "__main__":
    unittest.main()
