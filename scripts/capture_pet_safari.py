#!/usr/bin/env python3
"""Compare baseline CSS with current CSS in the same deterministic scene."""
import functools
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import threading
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def main():
    baseline=subprocess.check_output(['git','show','392917a6eb662ac662c82e71e355ef0c37f88e84:pet/style.css'],cwd=ROOT).decode()
    out=ROOT/'docs/pet-safari';out.mkdir(exist_ok=True)
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    rows=[]
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
            for w,h in [(667,375),(844,390),(874,402),(667,280)]:
                row={'viewport':f'{w}x{h}'}
                for variant in ['before','after']:
                    page=browser.new_page(viewport={'width':w,'height':h},has_touch=True)
                    if variant=='before':page.route('**/style.css?*',lambda route:route.fulfill(body=baseline,content_type='text/css'))
                    page.goto(f'http://127.0.0.1:{server.server_port}/pet/')
                    page.wait_for_function("!document.querySelector('#stroke').disabled")
                    page.select_option('#mode','still',force=True);page.wait_for_timeout(100)
                    row[variant]=page.evaluate("""()=>{const box=id=>document.getElementById(id).getBoundingClientRect();return {room:box('room').height,pet:box('pet').width,buttonBottom:box('stroke').bottom}}""")
                    page.screenshot(path=str(out/f'{w}x{h}-{variant}.png'),full_page=True)
                    page.close()
                rows.append(row)
            browser.close()
    finally:
        server.shutdown();server.server_close();thread.join()
    (out/'measurements.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(json.dumps(rows,indent=2))
if __name__=='__main__': main()
