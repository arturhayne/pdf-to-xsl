#!/usr/bin/env python3
"""Create a fictional input PDF to demonstrate layout and XML bindings."""

from pathlib import Path

import pymupdf


def main():
    target = Path(__file__).with_name("demo.pdf")
    with pymupdf.open() as document:
        page = document.new_page(width=612, height=396)
        page.draw_rect(pymupdf.Rect(24, 24, 588, 372), color=(0, 0, 0), width=0.6)
        page.draw_rect(pymupdf.Rect(24, 24, 588, 70), color=(0, 0, 0),
                       fill=(0.92, 0.95, 0.98), width=0.6)
        page.insert_text((40, 52), "PDF TO XSL-FO - FICTIONAL FORM", fontname="hebo", fontsize=14)
        for y, label, value in [
            (115, "Organization", "SAMPLE ORGANIZATION"),
            (175, "Reference", "DEMO-0001"),
            (235, "Date", "2026-01-01"),
        ]:
            page.insert_text((40, y), label, fontsize=9)
            page.insert_text((40, y + 20), value, fontsize=12)
            page.draw_line((40, y + 30), (572, y + 30), color=(0.6, 0.6, 0.6), width=0.4)
        page.insert_text((40, 330), "Demonstration data only. Replace the values using XML bindings.", fontsize=9)
        document.set_metadata({"title": "Fictional PDF to XSL-FO example"})
        document.save(target)
    print(target)


if __name__ == "__main__":
    main()
