#!/usr/bin/env python3
"""Capture the running prototype in Chromium at representative viewport sizes."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from shutil import which
from threading import Thread

from PIL import Image
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
CLOCK = """
let frame, now = 0;
window.requestAnimationFrame = callback => { frame = callback; return 1; };
window.cancelAnimationFrame = () => { frame = undefined; };
window.advance = milliseconds => {
  const end = now + milliseconds;
  while (frame && now < end) {
    now = Math.min(now + 10, end);
    const callback = frame;
    frame = undefined;
    callback(now);
  }
};
"""


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@contextmanager
def serve():
    handler = partial(QuietHandler, directory=str(ROOT))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/pet/'
        finally:
            server.shutdown()
            thread.join()


def adopt_shiba(page):
    page.locator('[data-adopt="shiba"]').wait_for()
    page.wait_for_function("!document.querySelector('[data-adopt=\"shiba\"]').disabled", polling=50)
    page.once('dialog', lambda dialog: dialog.accept())
    page.locator('[data-adopt="shiba"]').click()


def open_pet(browser, url, width, height):
    page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=True)
    page.add_init_script(CLOCK)
    page.goto(url)
    adopt_shiba(page)
    page.wait_for_function("!document.getElementById('stroke').disabled", polling=50)
    page.evaluate('advance(10)')
    return page


def select_mode(page, mode):
    page.evaluate("""mode => {
      const select = document.getElementById('mode');
      select.value = mode;
      select.dispatchEvent(new Event('change'));
    }""", mode)


def wait_for_sprite(page):
    page.locator('#sprite').evaluate('img => img.decode()')


def animate(page, path, delays):
    frames = []
    for delay in delays:
        wait_for_sprite(page)
        png = page.locator('#room').screenshot()
        with Image.open(BytesIO(png)) as image:
            frames.append(image.convert('RGB'))
        page.evaluate('advance', delay)
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=delays, loop=0, disposal=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    with serve() as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=which('chromium'))
        page = open_pet(browser, url, 390, 844)
        room = page.locator('#room')
        for mode, delay, name in [
            ('sit', 0, 'sit'), ('sleep', 0, 'sleep'),
            ('eat', 0, 'eat-1'), ('eat', 250, 'eat-2'), ('happy', 0, 'happy'),
            ('still', 0, 'front'),
        ]:
            select_mode(page, mode)
            page.evaluate('advance', delay)
            wait_for_sprite(page)
            room.screenshot(path=output / f'{name}.png')
        select_mode(page, 'depth')
        animate(page, output / 'depth-walk.gif', [125] * 58)
        select_mode(page, 'depth')
        page.evaluate('advance(3580)')
        select_mode(page, 'still')
        wait_for_sprite(page)
        room.screenshot(path=output / 'far.png')
        page.close()

        for name, width, height, action, delay in [
            ('iphone-portrait', 390, 844, 'sit', 0),
            ('iphone-landscape', 844, 390, 'jump', 350),
            ('ipad-portrait', 820, 1180, 'sleep', 0),
            ('ipad-landscape', 1180, 820, 'depth', 2200),
        ]:
            page = open_pet(browser, url, width, height)
            select_mode(page, action)
            page.evaluate('advance', delay)
            wait_for_sprite(page)
            page.screenshot(path=output / f'{name}.png')
            if name == 'iphone-portrait':
                select_mode(page, 'jump')
                animate(page, output / 'jump.gif', [50] * 14 + [600])
            page.close()
        browser.close()


if __name__ == '__main__':
    main()
