"""Visual/semantic regressions. FOP_BIN enables both JAXP and lxml round trips."""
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
NS = {'fo': converter.FO, 'svg': converter.SVG}
FOP = os.environ.get('FOP_BIN')
FONTS = Path(os.environ.get('FOP_CONFIG', ROOT / 'examples/fop.xconf'))


def spans(page):
    return [s for b in page.get_text('dict')['blocks'] for line in b.get('lines', []) for s in line['spans']]


class FidelityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.pdf = self.folder / 'source.pdf'
        self.xsl = self.folder / 'template.xsl'
        self.xml = self.folder / 'data.xml'
        make_demo(self.pdf)
        self.xml.write_bytes((ROOT / 'examples/form/data.xml').read_bytes())
        self.config = json.loads((ROOT / 'examples/form/bindings.json').read_text())
        self.before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.pdf, self.xml, FONTS)}

    def tearDown(self):
        for path, digest in self.before.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, f'Input changed: {path}')
        self.temp.cleanup()

    def fo(self):
        transform = etree.XSLT(etree.parse(str(self.xsl)))
        return transform(etree.parse(str(self.xml)))

    def test_mixed_faces_and_font_map_keep_independent_weights(self):
        layout = converter.convert(self.pdf, self.xsl, {'font_map': {'Helvetica': 'DejaVu Sans'}})
        fields = {f['text']: f for f in layout['fields']}
        bold, normal, italic = [fields[t] for t in ('Mixed bold label:', 'normal value', 'Ênfase em itálico')]
        self.assertEqual(bold['style']['font-family'], 'DejaVu Sans')
        self.assertEqual(bold['style']['font-weight'], 'bold')
        self.assertEqual(normal['style']['font-weight'], 'normal')
        self.assertEqual(italic['style']['font-style'], 'italic')
        self.assertEqual(bold['baseline'], [32, 525])
        self.assertTrue(bold['font_flags'] & 16)
        self.assertEqual(normal['baseline'], [110, 525])
        self.assertTrue(normal['bbox'][0] > bold['bbox'][2])
        converter.convert(self.pdf, self.xsl, {'font_map': {'Helvetica': {
            'family': 'Courier', 'weight': 'normal', 'style': 'italic'}}})
        tree = self.fo()
        leaf = tree.xpath('//svg:tspan[text()="Mixed bold label:"]', namespaces=NS)[0]
        self.assertEqual((leaf.get('font-family'), leaf.get('font-weight'), leaf.get('font-style')),
                         ('Courier', 'normal', 'italic'))

    def test_span_metadata_recovers_missing_svg_style_and_subset_prefix(self):
        with pymupdf.open(self.pdf) as document:
            page = document[0]
            svg = ET.fromstring(page.get_svg_image(text_as_path=False))
            for node in svg.iter():
                if node.get('font-family'):
                    node.set('font-family', 'ABCDEF+Helvetica')
                    node.attrib.pop('font-weight', None)
                    node.attrib.pop('font-style', None)
            with patch.object(pymupdf.Page, 'get_svg_image', return_value=ET.tostring(svg)):
                _, fields = converter.extract_page(page)
            by_text = {f['text']: f for f in fields}
            self.assertEqual(by_text['Mixed bold label:']['style']['font-weight'], 'bold')
            self.assertEqual(by_text['normal value']['style']['font-weight'], 'normal')
            self.assertEqual(by_text['Ênfase em itálico']['style']['font-style'], 'italic')
            self.assertTrue(all(f['style']['font-family'] == 'Helvetica' for f in fields))

    def test_regions_remove_all_selected_text_and_only_selected_graphics(self):
        layout = converter.convert(self.pdf, self.xsl, self.config)
        fo = self.fo()
        self.assertEqual(layout['bindings_applied'], 8)
        text = ''.join(fo.getroot().itertext())
        for old in ('ILLUSTRATIVE', 'HDN-OLD', 'CDN-OLD', 'CLIENT-OLD', 'ORDER-OLD', 'NRD-OLD', 'CHECK-A', 'CHECK-B'):
            self.assertNotIn(old, text)
        self.assertIn('Partes com vida limitada', text)
        self.assertIn('OFICINA FICTÍCIA', text)
        self.assertIn('☐', text)
        self.assertIn('☒', text)
        self.assertFalse(fo.xpath('//svg:*[@id="p1-g0009" or @id="p1-g0010"]', namespaces=NS))
        self.assertTrue(fo.xpath('//svg:path[@id="p1-g0001"]', namespaces=NS))
        self.assertTrue(fo.xpath('//svg:path[@id="p1-g0007"]', namespaces=NS))
        self.assertTrue(fo.xpath('//svg:image', namespaces=NS))
        self.assertEqual(len(fo.xpath('//fo:block-container[@id="binding-4"]/fo:block', namespaces=NS)), 2)
        self.assertEqual(fo.xpath('count(//fo:leader[@leader-length="14pt"])', namespaces=NS), 3)
        self.assertEqual(fo.xpath('string(//fo:block-container[@id="binding-4"]/@overflow)', namespaces=NS), 'visible')

    def test_graphical_checkbox_does_not_select_or_remove_a_fixed_label(self):
        config = {'fields': [{'type': 'checkbox', 'page': 1, 'xpath': "/document/approved = 'true'",
                             'region': {'x': 379, 'y': 348, 'width': 12, 'height': 13},
                             'remove_graphics': ['p1-g0008', 'p1-g0009', 'p1-g0010']}]}
        layout = converter.convert(self.pdf, self.xsl, config)
        fo = self.fo()
        self.assertIn('Opção A', ''.join(fo.getroot().itertext()))
        self.assertFalse(fo.xpath('//svg:*[@id="p1-g0009"]', namespaces=NS))
        self.assertEqual(layout['bindings'][0]['fragments'], [])
        self.assertEqual(layout['bindings'][0]['region']['x'], 379)
        self.assertIn('☐', ''.join(fo.getroot().itertext()))

    def test_svg_resource_ids_remain_unique_across_pages(self):
        with pymupdf.open(self.pdf) as document:
            document.fullcopy_page(0)
            target = self.folder / 'two.pdf'
            document.save(target)
        converter.convert(target, self.xsl, {})
        tree = self.fo()
        ids = tree.xpath('//svg:*/@id', namespaces=NS)
        self.assertEqual(len(ids), len(set(ids)))
        for use in tree.xpath('//svg:use', namespaces=NS):
            self.assertIn(use.get('{http://www.w3.org/1999/xlink}href')[1:], ids)

    def test_svg_fragment_group_uses_original_start_and_explicit_spacing(self):
        converter.convert(self.pdf, self.xsl, {'fields': [{
            'fragments': [{'text': 'ILLUSTRATIVE FIRST'}, {'text': 'ILLUSTRATIVE SECOND'}],
            'xpath': '/document/client', 'font_size': 8, 'letter_spacing': 0.2,
            'position': {'dx': 3, 'dy': -1}}]})
        tree = self.fo()
        leaves = tree.xpath('//svg:tspan[contains(., "CLIENTE FICTÍCIO")]', namespaces=NS)
        self.assertEqual(len(leaves), 1)
        self.assertEqual(leaves[0].get('x'), '24')
        self.assertEqual(leaves[0].get('dx'), '3')
        self.assertEqual(leaves[0].get('letter-spacing'), '0.2')
        self.assertNotIn('ILLUSTRATIVE', ''.join(tree.getroot().itertext()))

    def test_native_namespaces_and_braces_are_literal_except_xpath(self):
        converter.convert(self.pdf, self.xsl, {'namespaces': {'d': 'urn:test'}, 'fields': [{
            'text': 'normal value', 'render': 'fo', 'region': {'x': 110, 'y': 517, 'width': 200, 'height': 12},
            'runs': [{'text': 'A{B} & <C>: ', 'font_family': 'A{B}C', 'font_weight': 'bold'},
                     {'xpath': '/d:document/d:value'}]}]})
        transform = etree.XSLT(etree.parse(str(self.xsl)))
        fo = transform(etree.fromstring('<document xmlns="urn:test"><value>João &amp; José</value></document>'.encode()))
        self.assertIn('A{B} & <C>: João & José', ''.join(fo.getroot().itertext()))
        self.assertEqual(fo.xpath('string(//fo:inline/@font-family)', namespaces=NS), 'A{B}C')

    def test_invalid_regions_and_duplicate_fragments_fail_before_output(self):
        cases = [
            {'text': 'normal value', 'xpath': '.', 'render': 'fo'},
            {'text': 'normal value', 'xpath': '.', 'region': {'x': 1, 'y': 1, 'width': 100, 'height': 10}},
            {'text': 'normal value', 'xpath': '.', 'font_size': float('nan')},
            {'fragments': [{'text': 'normal value'}, {'text': 'normal value'}], 'xpath': '.'},
            {'text': 'normal value', 'xpath': '.', 'remove_graphics': ['missing']},
            {'text': 'normal value', 'xpath': '.', 'render': 'fo',
             'region': {'x': 780, 'y': 10, 'width': 100, 'height': 20}},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                converter.convert(self.pdf, self.xsl, {'fields': [case]})
            self.assertFalse(self.xsl.exists())
            self.assertFalse(self.xsl.with_suffix('.layout.json').exists())

    def test_cli_protects_bindings_even_when_named_like_layout_output(self):
        bindings = self.xsl.with_suffix('.layout.json')
        bindings.write_text('{"fields": []}')
        before = bindings.read_bytes()
        result = subprocess.run(['python3', str(ROOT / 'pdf_to_xsl.py'), str(self.pdf),
                                 '-o', str(self.xsl), '--bindings', str(bindings)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('overwrite the bindings', result.stderr)
        self.assertEqual(bindings.read_bytes(), before)

    @unittest.skipUnless(FOP, 'Set FOP_BIN to run real FOP/JAXP and lxml rendering.')
    def test_real_fop_faces_positions_repeats_and_checkbox_states(self):
        converter.convert(self.pdf, self.xsl, self.config)
        output = self.folder / 'direct.pdf'
        render(self.xsl, self.xml, output, FOP, FONTS)
        with pymupdf.open(output) as document:
            self.assertEqual(len(document), 1)
            page = document[0]
            self.assertEqual(tuple(page.rect), (0, 0, 792, 612))
            text = page.get_text()
            self.assertIn('☐', text)
            self.assertIn('☒', text)
            self.assertEqual(text.count('CO-30003'), 1)
            self.assertEqual(text.count('WO-2026-01'), 1)
            self.assertIn('sem reduzir a fonte nem cortar o texto.', text)
            self.assertIn('Segunda observação independente', text)
            self.assertNotIn('ILLUSTRATIVE', text)
            self.assertNotIn('-OLD', text)
            self.assertNotIn('NRD', text)
            content = spans(page)
            captions = [s for s in content if s['text'].strip() in {'HDN:', 'CDN:', 'CLIENTE:', 'ORDEM DO CLIENTE:'}]
            self.assertEqual(len(captions), 4)
            for caption in captions:
                self.assertEqual(caption['font'], 'Helvetica-Bold')
                self.assertEqual(caption['size'], 8)
            values = {s['text']: s for s in content if s['text'] in {'10001', '20002', 'CLIENTE FICTÍCIO LTDA.', 'CO-30003'}}
            self.assertEqual(len(values), 4)
            for val in values.values():
                self.assertEqual(val['font'], 'Helvetica')
                self.assertEqual(val['size'], 7)
            for previous, following in zip(values.values(), captions[1:]):
                self.assertAlmostEqual(following['bbox'][0] - previous['bbox'][2], 14, delta=0.01)
            for old in ('Mixed bold label:', 'normal value', 'Ênfase em itálico'):
                original = next(s for s in content if s['text'] == old)
                expected_face = {'Mixed bold label:': 'Helvetica-Bold', 'normal value': 'Helvetica',
                                 'Ênfase em itálico': 'Helvetica-Oblique'}[old]
                self.assertEqual(original['font'], expected_face)
                self.assertAlmostEqual(original['origin'][1], 546 if old.startswith('Ê') else 525, delta=.01)
                with pymupdf.open(self.pdf) as source:
                    source_span = next(s for s in spans(source[0]) if s['text'] == old)
                    self.assertEqual(original['color'], source_span['color'])
            phone = next(s for s in content if s['text'] == '55(00)-0000-1234')
            self.assertAlmostEqual(phone['origin'][0], 545, delta=.01)
            self.assertLess(phone['origin'][1], 120)
            nrd = next(s for s in content if s['text'].startswith('The work described'))
            notice = next(s for s in content if s['text'].startswith('Partes com vida'))
            self.assertLess(nrd['bbox'][3], notice['bbox'][1])
            self.assertLess(notice['bbox'][1] - nrd['bbox'][3], 10)
            original_pixels = page.get_pixmap(dpi=144).samples
            for trace in page.get_texttrace():
                if any(chr(c[0]) in '☒☐' for c in trace['chars']):
                    self.assertIn('DejaVuSans', trace['font'])
        dumped = self.folder / 'fop-transform.fo'
        result = subprocess.run([FOP, '-xml', str(self.xml), '-xsl', str(self.xsl), '-foout', str(dumped)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        fop_tree = etree.parse(str(dumped))
        lxml_tree = self.fo()
        for index in range(1, 9):
            query = f'//fo:block-container[@id="binding-{index}"]'
            actual = fop_tree.xpath(query, namespaces=NS)[0]
            expected = lxml_tree.xpath(query, namespaces=NS)[0]
            self.assertEqual(actual.attrib, expected.attrib)
            self.assertEqual(''.join(actual.itertext()), ''.join(expected.itertext()))
        # Exercise the separate lxml transform, then feed its FO to real FOP.
        fo = self.folder / 'lxml.fo'
        fo.write_bytes(etree.tostring(self.fo(), xml_declaration=True, encoding='utf-8'))
        result = subprocess.run([FOP, '-c', str(FONTS), '-fo', str(fo), '-pdf', str(self.folder / 'lxml.pdf')],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotRegex(result.stderr, 'WARNING:|SEVERE:')
        with pymupdf.open(self.folder / 'lxml.pdf') as document:
            self.assertEqual(document[0].get_pixmap(dpi=144).samples, original_pixels)
        # The illustrative X was already selected for removal: both states can invert.
        other = self.folder / 'states.xml'
        other.write_text(self.xml.read_text().replace('<approved>false</approved>', '<approved>true</approved>')
                         .replace('<other>true</other>', '<other>false</other>'))
        render(self.xsl, other, self.folder / 'states.pdf', FOP, FONTS)
        with pymupdf.open(self.folder / 'states.pdf') as document:
            boxes = [(chr(c[0]), c[2][0]) for s in document[0].get_texttrace() for c in s['chars'] if chr(c[0]) in '☒☐']
            self.assertEqual([box[0] for box in sorted(boxes, key=lambda b: b[1])], ['☒', '☐'])
        # The stylesheet embeds the drawing; the source PDF is not read by FOP.
        hidden = self.pdf.with_suffix('.unavailable')
        self.pdf.rename(hidden)
        try:
            render(self.xsl, self.xml, self.folder / 'standalone.pdf', FOP, FONTS)
        finally:
            hidden.rename(self.pdf)

    @unittest.skipUnless(FOP, 'Set FOP_BIN for overflow diagnostics.')
    def test_overflow_and_missing_fonts_are_rejected_without_publishing(self):
        for changes in ({'region': {'x': 24, 'y': 192, 'width': 80, 'height': 10}},
                        {'region': {'x': 24, 'y': 192, 'width': 80, 'height': 105}, 'wrap': False},
                        {'font_family': 'FontThatDoesNotExist'}, {'xpath': "'中'"}):
            config = copy.deepcopy(self.config)
            config['fields'][3].update(changes)
            converter.convert(self.pdf, self.xsl, config)
            output = self.folder / 'rejected.pdf'
            with self.subTest(changes=changes), self.assertRaisesRegex(RuntimeError, 'not published'):
                render(self.xsl, self.xml, output, FOP, FONTS)
            self.assertFalse(output.exists())
            log = output.with_suffix('.fop.log').read_text()
            self.assertIn('binding-4', log)
            self.assertRegex(log, 'overflow|not found|not available')

    @unittest.skipUnless(FOP, 'Set FOP_BIN for mapped font inspection.')
    def test_mapped_fonts_are_actual_bold_and_italic_faces_in_pdf(self):
        converter.convert(self.pdf, self.xsl, {'font_map': {'Helvetica': 'DejaVu Sans'}})
        render(self.xsl, self.xml, self.folder / 'mapped.pdf', FOP, FONTS)
        with pymupdf.open(self.folder / 'mapped.pdf') as document:
            by_text = {s['text']: s for s in spans(document[0])}
            self.assertIn('DejaVuSans-Bold', by_text['Mixed bold label:']['font'])
            self.assertNotIn('Bold', by_text['normal value']['font'])
            self.assertIn('DejaVuSans-Oblique', by_text['Ênfase em itálico']['font'])

    @unittest.skipUnless(FOP, 'Set FOP_BIN for FOP/JAXP character guard.')
    def test_explicit_character_limit_is_checked_by_fop(self):
        converter.convert(self.pdf, self.xsl, {'fields': [{
            'text': 'normal value', 'xpath': '/document/client', 'render': 'fo', 'max_chars': 3,
            'region': {'x': 110, 'y': 517, 'width': 100, 'height': 12}}]})
        with self.assertRaisesRegex(RuntimeError, 'max_chars=3'):
            render(self.xsl, self.xml, self.folder / 'guard.pdf', FOP, FONTS)
        self.assertFalse((self.folder / 'guard.pdf').exists())

    def test_explicit_character_limit_is_checked_by_lxml(self):
        config = {'fields': [{'text': 'normal value', 'xpath': '/document/client', 'render': 'fo',
                             'region': {'x': 110, 'y': 517, 'width': 100, 'height': 12}, 'max_chars': 3}]}
        converter.convert(self.pdf, self.xsl, config)
        with self.assertRaisesRegex(etree.XSLTApplyError, 'binding-1.*max_chars=3'):
            self.fo()


if __name__ == '__main__':
    unittest.main()
