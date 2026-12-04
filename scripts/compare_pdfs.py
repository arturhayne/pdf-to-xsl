#!/usr/bin/env python3
"""Rasterize two PDFs identically; save full pages, crops, overlays and differences."""
import argparse
import hashlib
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops, ImageOps, ImageStat


def compare(original: Path, rendered: Path, destination: Path, dpi=144, crops=None):
    inputs = [original, rendered]
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    destination.mkdir(parents=True, exist_ok=True)
    report = {'dpi': dpi, 'inputs_sha256': {str(p): digest for p, digest in before.items()}, 'pages': []}

    def save(image, name):
        path = destination / name
        if path.resolve() in {p.resolve() for p in inputs}:
            raise ValueError('Comparison must not overwrite an input.')
        image.save(path)

    def images(a, b, prefix):
        difference = ImageChops.difference(a, b)
        save(a, prefix + '-original.png')
        save(b, prefix + '-rendered.png')
        save(Image.blend(a, b, 0.5), prefix + '-overlay.png')
        save(ImageOps.invert(difference), prefix + '-difference.png')
        channels = difference.split()
        maximum = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
        histogram = maximum.histogram()
        return {'mean_absolute_error_255': sum(ImageStat.Stat(difference).mean) / 3,
                'pixels_over_16_percent': 100 * sum(histogram[17:]) / (a.width * a.height)}

    with pymupdf.open(original) as a, pymupdf.open(rendered) as b:
        if len(a) != len(b):
            raise ValueError(f'Page count differs: {len(a)} versus {len(b)}.')
        for index, (first, second) in enumerate(zip(a, b), 1):
            if first.rect != second.rect:
                raise ValueError(f'Page {index}: dimensions differ: {first.rect} versus {second.rect}.')
            pair = [Image.frombytes('RGB', (p.width, p.height), p.samples) for p in
                    (first.get_pixmap(dpi=dpi, alpha=False), second.get_pixmap(dpi=dpi, alpha=False))]
            metrics = images(*pair, f'page-{index}')
            metrics['crops'] = {}
            for name, rect in (crops or {}).items():
                box = tuple(round(n * dpi / 72) for n in rect)
                metrics['crops'][name] = images(*(im.crop(box) for im in pair), f'page-{index}-{name}')
            report['pages'].append(metrics)
    report['inputs_unchanged'] = all(hashlib.sha256(p.read_bytes()).hexdigest() == digest
                                     for p, digest in before.items())
    target = destination / 'metrics.json'
    if target.resolve() in {p.resolve() for p in inputs}:
        raise ValueError('Comparison must not overwrite an input.')
    target.write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path)
    parser.add_argument('rendered', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--dpi', type=int, default=144)
    parser.add_argument('--crop', action='append', default=[], help='NAME:x0,y0,x1,y1 in page points')
    args = parser.parse_args()
    try:
        crops = {}
        for spec in args.crop:
            name, coordinates = spec.split(':', 1)
            rect = tuple(map(float, coordinates.split(',')))
            if not name.replace('-', '').replace('_', '').isalnum() or len(rect) != 4 or rect[2] <= rect[0] or rect[3] <= rect[1]:
                raise ValueError('Invalid crop name/rectangle.')
            crops[name] = rect
        if args.dpi < 1:
            raise ValueError('dpi must be positive.')
        result = compare(args.original, args.rendered, args.output_dir, args.dpi, crops)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f'{error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
