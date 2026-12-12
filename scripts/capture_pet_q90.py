"""Private browser evidence: every approved frame, light/dark, 180/512px, motion."""
import argparse
import functools
import http.server
from pathlib import Path
import shutil
import threading
from playwright.sync_api import sync_playwright

def capture(gallery,out):
    out.mkdir(parents=True,exist_ok=True)
    handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(gallery))
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(viewport={'width':1100,'height':900})
        page.goto(f'http://127.0.0.1:{server.server_port}/')
        page.wait_for_function("[...document.images].every(i=>i.complete&&i.naturalWidth===512)")
        for pet in ['bear','shiba','sloth']:
            for heading in page.locator('h3').all():
                if not heading.inner_text().startswith(pet+'/'):continue
                name=heading.inner_text().replace('/','-')
                section=heading.locator('xpath=following-sibling::section[1]')
                if (out/f'{name}-512.png').exists():continue
                section.screenshot(path=out/f'{name}-normal.png')
                section.locator('details').evaluate_all('(es)=>es.forEach(e=>e.open=true)')
                section.screenshot(path=out/f'{name}-512.png')
                section.locator('details').evaluate_all('(es)=>es.forEach(e=>e.open=false)')
            # All 21 frames in a compact sheet for visual review, real browser compositing.
            page.evaluate('''pet=>{document.querySelectorAll('h1,h2,p,body>section,body>h3').forEach(e=>e.hidden=true);const sheet=document.createElement('div');sheet.id='sheet';sheet.style='display:grid;grid-template-columns:repeat(3,360px)';for(const h of document.querySelectorAll('h3')){if(!h.textContent.startsWith(pet+'/'))continue;const cell=document.createElement('div');cell.innerHTML=h.textContent+'<br>';for(const label of ['original','q90']){const i=document.createElement('img');i.src=label+'/'+h.textContent+'.webp';i.style='width:180px;background:#333';cell.append(i)}sheet.append(cell)}document.body.append(sheet)}''',pet)
            page.locator('#sheet').screenshot(path=out/f'{pet}-all.png')
            page.evaluate("document.querySelector('#sheet').remove();document.querySelectorAll('[hidden]').forEach(e=>e.hidden=false)")
        for heading in page.locator('h2').all():
            section=heading.locator('xpath=following-sibling::section[1]')
            name=heading.inner_text().replace(' ','-')
            for index in range(4):
                page.wait_for_timeout(220)
                section.screenshot(path=out/f'motion-{name}-{index}.png')
        browser.close()
    server.shutdown()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('gallery',type=Path);p.add_argument('out',type=Path);a=p.parse_args();capture(a.gallery,a.out)
