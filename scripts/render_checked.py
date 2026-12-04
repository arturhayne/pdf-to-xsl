#!/usr/bin/env python3
"""Render through FOP's own XSLT engine; reject warnings before publishing PDF."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


DIAGNOSTIC = re.compile(r'WARNING:|SEVERE:|ERROR:|\[ERROR\]|\[WARN\]|overflow|missing glyph', re.I)


def render(xsl: Path, xml: Path, output: Path, fop: str, config: Path | None = None) -> Path:
    layout = xsl.with_suffix('.layout.json')
    log = output.with_suffix('.fop.log')
    inputs = [xsl, xml] + ([config] if config else []) + ([layout] if layout.exists() else [])
    if {output.resolve(), log.resolve()} & {p.resolve() for p in inputs}:
        raise ValueError('PDF/log output must not overwrite an input.')
    if output.suffix.lower() != '.pdf':
        raise ValueError('The output filename must end in .pdf.')
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        target = Path(folder) / 'rendered.pdf'
        command = [fop] + (['-c', str(config.resolve())] if config else [])
        command += ['-xml', str(xml.resolve()), '-xsl', str(xsl.resolve()), '-pdf', str(target.resolve())]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        messages = result.stdout + result.stderr
        if layout.exists() and DIAGNOSTIC.search(messages):
            regions = {f['id']: (f['page'], f['region']) for f in
                       json.loads(layout.read_text()).get('bindings', []) if 'region' in f}
            messages += '\nConfigured regions (page points; see binding IDs in the FO):\n'
            messages += json.dumps(regions, indent=2) + '\n'
        log.write_text(messages, encoding='utf-8')
        if any(hashlib.sha256(p.read_bytes()).hexdigest() != digest for p, digest in before.items()):
            raise RuntimeError('An input changed while rendering.')
        if result.returncode or DIAGNOSTIC.search(messages) or not target.exists():
            raise RuntimeError(f'FOP rendering rejected; PDF not published. Inspect {log}:\n{messages}')
        target.replace(output)
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xsl', type=Path, required=True)
    parser.add_argument('--xml', type=Path, required=True)
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--fop-bin', default=os.environ.get('FOP_BIN', 'fop'))
    args = parser.parse_args()
    try:
        log = render(args.xsl, args.xml, args.output, args.fop_bin, args.config)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f'{error}\n')
    print(f'Created {args.output}; FOP log: {log}')


if __name__ == '__main__':
    main()
