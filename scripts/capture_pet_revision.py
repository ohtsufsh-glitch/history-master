#!/usr/bin/env python3
"""Capture before/after sprites in the real Chromium renderer; output only to artifacts."""
import argparse
from pathlib import Path
from shutil import which
import subprocess
from playwright.sync_api import sync_playwright
from capture_pet_stage2 import CLOCK, ROOT, adopt_shiba, serve, select_mode, wait_for_sprite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--base', required=True)
    args = parser.parse_args()
    frames = ['happy', 'jump_ready', 'jump_air', 'jump_land', 'eat_1', 'eat_2', 'sit', 'sit_blink']
    # Resolve once and fail if the base cannot supply any original frame.
    base = subprocess.check_output(['git', 'rev-parse', '--verify', args.base], cwd=ROOT, text=True).strip()
    originals = {name: subprocess.check_output(['git', 'show', f'{base}:assets/pet/shiba/{name}.webp'], cwd=ROOT) for name in frames}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'base-commit.txt').write_text(base + '\n')
    with serve() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(**({'executable_path': which('chromium')} if which('chromium') else {}))
        for label in ['before', 'after']:
            for width, height in [(390, 844), (844, 390), (820, 1180), (1180, 820)]:
                context = browser.new_context(viewport={'width': width, 'height': height}, has_touch=True)
                if label == 'before':
                    def original(route):
                        name = route.request.url.split('/')[-1].split('.')[0]
                        if name in originals:
                            route.fulfill(body=originals[name], content_type='image/webp')
                        else:
                            route.continue_()
                    context.route('**/assets/pet/shiba/*.webp*', original)
                page = context.new_page()
                page.add_init_script(CLOCK)
                page.goto(url)
                adopt_shiba(page)
                page.wait_for_function("!document.getElementById('stroke').disabled", polling=50)
                page.evaluate('advance(10)')
                select_mode(page, 'still')
                for frame in frames:
                    page.select_option('#frame', frame, force=True)
                    wait_for_sprite(page)
                    page.screenshot(path=args.output / f'{label}-{width}x{height}-{frame}.png')
                context.close()
        browser.close()


if __name__ == '__main__':
    main()
