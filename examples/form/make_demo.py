#!/usr/bin/env python3
"""Synthetic fixed form. No operational/customer data."""
import sys
from pathlib import Path

import pymupdf


def make_demo(target: Path):
    with pymupdf.open() as document:
        page = document.new_page(width=792, height=612)
        page.draw_rect((20, 32, 772, 566), color=(0, 0, 0), width=0.5)
        for y in (90, 144, 176, 340, 478):
            page.draw_line((20, y), (772, y), color=(0, 0, 0), width=0.5)
        page.draw_rect((20, 340, 365, 478), fill=(0.85, 0.85, 0.85), color=None)
        page.insert_text((32, 66), 'FORMULÁRIO - EXEMPLO FICTÍCIO', fontname='hebo', fontsize=14)
        page.insert_text((32, 103), '4. Empresa (Organization)', fontname='hebo', fontsize=5.5)
        page.insert_text((250, 105), 'Rua Exemplo, 123', fontsize=8)
        page.insert_text((250, 116), 'Petrópolis-RJ', fontsize=8)
        page.insert_text((250, 127), 'Brasil', fontsize=8)
        page.insert_text((32, 136), 'OFICINA FICTÍCIA LTDA.', fontsize=7)
        page.insert_text((500, 113), 'Telefone:', fontname='hebo', fontsize=7)
        page.insert_text((545, 113), 'PHONE-OLD', fontsize=7)
        page.insert_text((500, 135), 'Fax:', fontname='hebo', fontsize=7)
        page.insert_text((545, 135), 'FAX-OLD', fontsize=7)
        page.insert_text((656, 103), '5. Ordem de Serviço', fontname='hebo', fontsize=5.5)
        page.insert_text((696, 127), 'WORK-OLD', fontsize=8)
        page.insert_text((32, 159), 'Peça / número / quantidade', fontname='hebo', fontsize=7)
        page.insert_text((32, 170), 'ENGINE - TEST-001 - 1', fontsize=8)
        page.insert_text((22, 184), '12. Observações (Remarks)', fontname='hebo', fontsize=5.5)
        # A single replacement value deliberately has two PDF text fragments.
        page.insert_text((24, 201), 'ILLUSTRATIVE FIRST', fontsize=7)
        page.insert_text((24, 210), 'ILLUSTRATIVE SECOND', fontsize=7)
        for x, label, val in [(22, 'HDN', 'HDN-OLD'), (120, 'CDN', 'CDN-OLD'),
                              (224, 'CLIENTE', 'CLIENT-OLD'), (590, 'ORDEM DO CLIENTE', 'ORDER-OLD')]:
            page.insert_text((x, 316), label, fontname='hebo', fontsize=7)
            page.insert_text((x + pymupdf.get_text_length(label, fontname='hebo', fontsize=7) + 4, 316), val, fontsize=7)
        page.insert_text((22, 325), 'NRD-OLD', fontsize=7)
        page.insert_text((22, 336), 'Partes com vida limitada devem ser acompanhadas de histórico de manutenção.', fontname='hebo', fontsize=5.5)
        # Separate vector objects: an explicit binding can remove the mark only.
        page.draw_rect((380, 350, 388, 358), color=(0, 0, 0), width=0.5)
        page.draw_line((381, 351), (387, 357), color=(0, 0, 0), width=0.6)
        page.draw_line((381, 357), (387, 351), color=(0, 0, 0), width=0.6)
        page.insert_text((380, 369), 'CHECK-A', fontsize=5)
        page.insert_text((400, 357), 'Opção A', fontsize=7)
        page.insert_text((570, 369), 'CHECK-B', fontsize=5)
        page.insert_text((590, 357), 'Opção B', fontsize=7)
        page.insert_text((32, 504), 'Documento fictício para testar tipografia, acentuação e posicionamento.', fontsize=8)
        page.insert_text((32, 525), 'Mixed bold label:', fontname='hebo', fontsize=8)
        page.insert_text((110, 525), 'normal value', fontsize=8)
        page.insert_text((32, 546), 'Ênfase em itálico', fontname='heit', fontsize=8, color=(0.1, 0.2, 0.7))
        page.draw_rect((710, 490, 750, 540), fill=(0.9, 0.95, 1), color=(0, 0, 0))
        # Embedded raster image as well as vector fills/borders.
        image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 12, 12), False)
        image.clear_with(180)
        page.insert_image((720, 500, 740, 520), pixmap=image)
        document.save(target)


if __name__ == '__main__':
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('demo.pdf')
    path.parent.mkdir(parents=True, exist_ok=True)
    make_demo(path)
    print(path)
