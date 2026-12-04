"""Native table output and whitespace-safe source formatting."""
import copy
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pymupdf
from lxml import etree

import pdf_to_xsl as converter
from examples.form.make_demo import make_demo
from scripts.render_checked import render

ROOT = Path(__file__).resolve().parents[1]
NS = {'fo': converter.FO, 'svg': converter.SVG, 'xsl': converter.XSL}
FOP = os.environ.get('FOP_BIN')
FONTS = Path(os.environ.get('FOP_CONFIG', ROOT / 'examples/fop.xconf'))


class TableLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.pdf = self.folder / 'source.pdf'
        self.xsl = self.folder / 'template.xsl'
        self.xml = self.folder / 'data.xml'
        make_demo(self.pdf)
        self.xml.write_bytes((ROOT / 'examples/form/data.xml').read_bytes())
        self.config = json.loads((ROOT / 'examples/form/table-bindings.json').read_text())
        self.source_hash = hashlib.sha256(self.pdf.read_bytes()).hexdigest()

    def tearDown(self):
        self.assertEqual(hashlib.sha256(self.pdf.read_bytes()).hexdigest(), self.source_hash)
        self.temp.cleanup()

    def transform(self):
        return etree.XSLT(etree.parse(str(self.xsl)))(etree.parse(str(self.xml)))

    def row_config(self):
        return {
            'fields': [{'name': 'item', 'xpath': 'label', 'font_size': 8}],
            'layout': {'styles': {'cell': {'padding': '2pt', 'border': '0.5pt solid black'}},
                       'pages': [{'page': 1, 'margin': 20, 'content': [{'table': {
                           'columns': ['100%'],
                           'header': [{'cells': [{'style': 'cell', 'content': [{'text': 'ITEMS'}]}]}],
                           'rows': [{'repeat': '/document/items/item', 'cells': [
                               {'style': 'cell', 'content': [{'field': 'item'}]}]}]
                       }}]}]}}

    def test_example_generates_native_tables_shared_styles_and_named_templates(self):
        layout = converter.convert(self.pdf, self.xsl, self.config)
        source = etree.parse(str(self.xsl))
        fo = self.transform()
        self.assertEqual(layout['warnings'], [])
        self.assertEqual(fo.xpath('count(//svg:*)', namespaces=NS), 0)
        self.assertEqual(fo.xpath('count(//fo:instream-foreign-object)', namespaces=NS), 0)
        self.assertEqual(fo.xpath('count(//fo:*[@absolute-position])', namespaces=NS), 0)
        self.assertEqual(fo.xpath('count(//fo:table)', namespaces=NS), 5)
        self.assertEqual(source.xpath('count(/xsl:stylesheet/xsl:attribute-set)', namespaces=NS), 4)
        self.assertEqual(source.xpath('count(/xsl:stylesheet/xsl:template[@name])', namespaces=NS), 9)
        self.assertTrue(source.xpath('//xsl:template[@name="page-1"]//fo:table-header', namespaces=NS))
        self.assertTrue(source.xpath('//xsl:template[@name="field-remarks"]//xsl:for-each', namespaces=NS))
        self.assertTrue(fo.xpath('//fo:table-cell[@number-columns-spanned="3"]', namespaces=NS))
        image = fo.xpath('//fo:external-graphic', namespaces=NS)[0]
        self.assertTrue(image.get('src').startswith("url('data:image/"))
        text = ''.join(fo.getroot().itertext())
        self.assertIn('CO-30003', text)
        self.assertIn('Segunda observação independente', text)
        self.assertNotIn('ILLUSTRATIVE', text)
        self.assertNotIn('-OLD', text)
        xsl = self.xsl.read_text()
        self.assertIn('\n    <xsl:template', xsl)
        self.assertIn('\n        <fo:table ', xsl)
        self.assertRegex(xsl, r'\n +font-family=')

    def test_unanchored_fields_namespaces_literal_whitespace_and_omission_diagnostic(self):
        config = self.row_config()
        config['namespaces'] = {'d': 'urn:example'}
        config['fields'][0]['xpath'] = 'd:label'
        table = config['layout']['pages'][0]['content'][0]['table']
        table['rows'][0]['repeat'] = '/d:document/d:items/d:item'
        table['header'][0]['cells'][0]['content'][0] = {'text': ' A  {B} & <C> ',
                                                      'attributes': {'font-family': 'A{B}C'}}
        self.xml.write_text('<document xmlns="urn:example"><items><item><label>João &amp; José</label>'
                            '</item><item><label>Segundo</label></item></items></document>')
        layout = converter.convert(self.pdf, self.xsl, config)
        fo = self.transform()
        self.assertIn(' A  {B} & <C> ', ''.join(fo.getroot().itertext()))
        self.assertIn('João & José', ''.join(fo.getroot().itertext()))
        self.assertIn('Segundo', ''.join(fo.getroot().itertext()))
        self.assertEqual(fo.xpath('string(//fo:table-header//fo:block/@font-family)', namespaces=NS), 'A{B}C')
        self.assertEqual(len(layout['warnings']), 2)
        self.assertIn('table layout omits source text fragments', layout['warnings'][0])
        self.assertIn('table layout omits source images', layout['warnings'][1])
        self.assertEqual(layout['bindings'][0]['fragments'], [])

    def test_bad_layouts_fail_before_writing_output(self):
        unknown = self.row_config()
        unknown['fields'] = []
        duplicate = copy.deepcopy(self.config)
        duplicate['fields'][1]['name'] = duplicate['fields'][0]['name']
        region = copy.deepcopy(self.config)
        region['fields'][0]['region'] = {'x': 10, 'y': 10, 'width': 20, 'height': 10}
        style = copy.deepcopy(self.config)
        style['layout']['pages'][0]['content'][0]['style'] = 'missing'
        replaced = copy.deepcopy(self.config)
        replaced['layout']['pages'][0]['content'].append({'source': {'text': 'PHONE-OLD'}})
        unused = copy.deepcopy(self.config)
        unused['fields'].append({'name': 'unused', 'text': 'normal value', 'xpath': '.'})
        for config in (unknown, duplicate, region, style, replaced, unused,
                       {'layout': {'pages': [{'page': 2, 'content': [{'text': 'bad'}]}]}}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                converter.convert(self.pdf, self.xsl, config)
            self.assertFalse(self.xsl.exists())
            self.assertFalse(self.xsl.with_suffix('.layout.json').exists())

    @unittest.skipUnless(FOP, 'Set FOP_BIN for native table rendering.')
    def test_real_fop_native_tables_fonts_images_and_jaxp_transformation(self):
        converter.convert(self.pdf, self.xsl, self.config)
        expected = self.transform()
        dumped = self.folder / 'jaxp.fo'
        result = subprocess.run([FOP, '-xml', str(self.xml), '-xsl', str(self.xsl), '-foout', str(dumped)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = etree.parse(str(dumped))
        for tree in (actual, expected):
            self.assertEqual(tree.xpath('count(//fo:table)', namespaces=NS), 5)
            self.assertEqual(tree.xpath('count(//svg:*)', namespaces=NS), 0)
        self.assertEqual(''.join(actual.getroot().itertext()), ''.join(expected.getroot().itertext()))
        original_xml = self.xml.read_bytes()
        hidden = self.pdf.with_suffix('.unavailable')
        self.pdf.rename(hidden)
        try:
            render(self.xsl, self.xml, self.folder / 'native.pdf', FOP, FONTS)
        finally:
            hidden.rename(self.pdf)
        self.assertEqual(original_xml, self.xml.read_bytes())
        with pymupdf.open(self.folder / 'native.pdf') as document:
            self.assertEqual(len(document), 1)
            page = document[0]
            text = page.get_text()
            self.assertEqual(text.count('WO-2026-01'), 1)
            self.assertEqual(text.count('CO-30003'), 1)
            self.assertIn('sem reduzir a fonte nem cortar o texto.', text)
            self.assertIn('☐', text)
            self.assertIn('☒', text)
            self.assertNotIn('ILLUSTRATIVE', text)
            self.assertNotIn('-OLD', text)
            self.assertEqual(len(page.get_images()), 1)
            spans = [s for b in page.get_text('dict')['blocks'] for line in b.get('lines', []) for s in line['spans']]
            captions = [s for s in spans if s['text'].strip() in {'HDN:', 'CDN:', 'CLIENTE:', 'ORDEM DO CLIENTE:'}]
            self.assertEqual(len(captions), 4)
            for span in captions:
                self.assertEqual((span['font'], span['size']), ('Helvetica-Bold', 8))
            address = next(s for s in spans if s['text'] == 'Rua Exemplo, 123')
            phone = next(s for s in spans if s['text'] == '55(00)-0000-1234')
            self.assertGreater(phone['origin'][0], address['bbox'][2])
            self.assertAlmostEqual(phone['origin'][1], address['origin'][1], delta=2)
            for text in ('10001', '20002', 'CO-30003'):
                span = next(s for s in spans if s['text'] == text)
                self.assertEqual((span['font'], span['size']), ('Helvetica', 7))

    @unittest.skipUnless(FOP, 'Set FOP_BIN for flowing/repeated table rows.')
    def test_repeated_rows_flow_to_more_pages_and_repeat_headers(self):
        self.xml.write_text('<document><items>' + ''.join(
            f'<item><label>ROW-{i:03}</label></item>' for i in range(1, 121)) + '</items></document>')
        converter.convert(self.pdf, self.xsl, self.row_config())
        render(self.xsl, self.xml, self.folder / 'rows.pdf', FOP, FONTS)
        with pymupdf.open(self.folder / 'rows.pdf') as document:
            self.assertGreater(len(document), 1)
            text = ''.join(page.get_text() for page in document)
            for i in range(1, 121):
                self.assertEqual(text.count(f'ROW-{i:03}'), 1)
            for page in document:
                self.assertIn('ITEMS', page.get_text())

    @unittest.skipUnless(FOP, 'Set FOP_BIN for native field diagnostics.')
    def test_table_fields_report_overflow_and_enforce_character_limits(self):
        config = self.row_config()
        config['fields'][0]['wrap'] = False
        self.xml.write_text('<document><items><item><label>' + 'W' * 250 +
                            '</label></item></items></document>')
        converter.convert(self.pdf, self.xsl, config)
        with self.assertRaisesRegex(RuntimeError, 'overflow'):
            render(self.xsl, self.xml, self.folder / 'overflow.pdf', FOP, FONTS)
        self.assertFalse((self.folder / 'overflow.pdf').exists())
        config['fields'][0]['max_chars'] = 3
        converter.convert(self.pdf, self.xsl, config)
        with self.assertRaisesRegex(etree.XSLTApplyError, 'item.*max_chars=3'):
            self.transform()
        with self.assertRaisesRegex(RuntimeError, 'item.*max_chars=3'):
            render(self.xsl, self.xml, self.folder / 'guard.pdf', FOP, FONTS)
        self.assertFalse((self.folder / 'guard.pdf').exists())

    @unittest.skipUnless(FOP, 'Set FOP_BIN to verify formatting against compact XSL.')
    def test_formatting_preserves_pdf_pixels_in_svg_and_table_modes(self):
        svg = json.loads((ROOT / 'examples/form/bindings.json').read_text())
        for index, config in enumerate((svg, self.config)):
            with patch.object(converter, 'serialize_stylesheet', side_effect=lambda root:
                              ET.tostring(root, encoding='utf-8', xml_declaration=True)):
                converter.convert(self.pdf, self.xsl, config)
            compact = self.folder / f'compact-{index}.pdf'
            render(self.xsl, self.xml, compact, FOP, FONTS)
            converter.convert(self.pdf, self.xsl, config)
            pretty = self.folder / f'pretty-{index}.pdf'
            render(self.xsl, self.xml, pretty, FOP, FONTS)
            with pymupdf.open(compact) as a, pymupdf.open(pretty) as b:
                self.assertEqual(len(a), len(b))
                for original, formatted in zip(a, b):
                    self.assertEqual(original.get_pixmap(dpi=144).samples,
                                     formatted.get_pixmap(dpi=144).samples)


if __name__ == '__main__':
    unittest.main()
