import sys,functools,http.server,threading,json
from pathlib import Path
from playwright.sync_api import sync_playwright
import os
root=Path(__file__).resolve().parents[1];out=Path(sys.argv[1]) if len(sys.argv)>1 else root/'docs/evidence/issue-195';out.mkdir(parents=True,exist_ok=True)
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start()
results=[]
with sync_playwright() as pw:
 for name in os.environ.get('IMPORT_BROWSERS','chromium').split(','):
  browser=getattr(pw,name).launch(**({"executable_path":__import__("shutil").which("chromium")} if name=="chromium" else {}))
  for label,w,h,scale in [('iphone-portrait',390,844,1),('iphone-landscape',844,390,1),('ipad-portrait',820,1180,1),('ipad-landscape',1180,820,1),('split',375,1024,1),('large-text',390,844,1.5)]:
   context=browser.new_context(viewport={'width':w,'height':h},has_touch=True)
   page=context.new_page();page.goto(f'http://127.0.0.1:{server.server_port}');page.wait_for_function('appReady')
   page.locator('#open-admin').click();page.locator('#toggle-import').click()
   if scale!=1:page.add_style_tag(content='html{font-size:150%} body{font-size:1.5em}')
   page.evaluate('''async()=>{const q={id:'SYN-OLD',era:'E01',q:'合成の箱はどれ？',options:['丸','四角'],answers:[0],why:'元の合成説明'};await saveNewQuestions([q]);await loadImportedQuestions();window.captureFile={questionImportFormat:'history-master-question-import',formatVersion:1,schemaVersion:1,questions:[{...exportableQuestion(q),baseRevision:1,baseHash:await sha256Text(questionFingerprintSource(q)),explanation:'修正した合成説明'},{...exportableQuestion(q),id:'SYN-NEW',question:'合成の新しい箱はどれ？'}]};}''')
   data=page.evaluate('captureFile');page.locator('#import-file').set_input_files({'name':'synthetic-mixed.json','mimeType':'application/json','buffer':json.dumps(data).encode()})
   page.wait_for_function('pendingQuestionUpdate?.plan.changes.length===1')
   page.locator('#question-update-diffs summary').click()
   overflow=page.evaluate('document.documentElement.scrollWidth>innerWidth')
   assert not overflow,(name,label)
   assert page.locator('#admin-questions-group .import-toggle').count()==4
   assert page.locator('#import-panel input[type=file]').count()==1
   page.locator('#import-panel').screenshot(path=str(out/f'{name}-{label}.png'))
   results.append([name,label,'pass'])
   context.close()
  browser.close()
(out/'layouts.json').write_text(json.dumps(results,indent=2))
server.shutdown()
