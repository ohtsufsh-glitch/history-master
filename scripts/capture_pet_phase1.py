#!/usr/bin/env python3
"""Public prototype screenshots; no learning fixtures. Run from repository root.
Requires existing Playwright/Chromium. Optional --video uses ffmpeg.
"""
import argparse
import functools
import http.server
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--video',action='store_true');args=parser.parse_args()
    out=ROOT/'docs/pet-phase1';out.mkdir(exist_ok=True)
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
            page=browser.new_page(viewport={'width':390,'height':844})
            page.goto(f'http://127.0.0.1:{server.server_port}/pet/')
            page.wait_for_function("!document.querySelector('#stroke').disabled")
            for name,w,h in [('iphone-portrait',390,844),('iphone-landscape',844,390),('ipad-portrait',820,1180),('ipad-landscape',1180,820),('split-view',320,900)]:
                page.set_viewport_size({'width':w,'height':h})
                page.select_option('#mode','still',force=True)
                page.wait_for_timeout(100)
                page.screenshot(path=str(out/f'{name}.png'),full_page=True)
            if args.video:
                page.set_viewport_size({'width':844,'height':390})
                page.select_option('#mode','walk',force=True)
                with tempfile.TemporaryDirectory() as temp:
                    for i in range(72):
                        if i==28:page.locator('#stroke').click(force=True)
                        page.wait_for_timeout(50)
                        page.screenshot(path=f'{temp}/{i:03d}.png')
                    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','12','-i',temp+'/%03d.png','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(out/'demo.mp4')],check=True)
            browser.close()
    finally:
        server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
