#!/usr/bin/env python3
"""Issue #176: capture synthetic formal UI before/after, without learning data."""
import sys
import subprocess
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from pet_formal_test import FormalPetTest

output=Path(sys.argv[1]);output.mkdir(parents=True,exist_ok=True)
base=sys.argv[2]
FormalPetTest.setUpClass()
try:
 for label in ['before','after']:
  t=FormalPetTest();t.setUp()
  try:
   if label=='before':
    def original(route):
     path=urlparse(route.request.url).path.lstrip('/')
     if path in ['index.html','pet/formal.html','pet/pet.js']:
      data=subprocess.check_output(['git','show',f'{base}:{path}'])
      route.fulfill(body=data,content_type='text/javascript' if path.endswith('.js') else 'text/html')
     else:route.continue_()
    t.context.route('**/*',original);t.page.reload();t.ready()
   t.page.emulate_media(reduced_motion='reduce');t.ui_start('student',2000)
   frame=t.page.frames[1];frame.wait_for_function("!document.querySelector('#pet').disabled")
   for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700)]:
    t.page.set_viewport_size(dict(width=w,height=h))
    frame.wait_for_function('Math.abs(document.documentElement.scrollHeight-innerHeight)<2')
    t.page.evaluate('scrollTo(0,0)');t.page.screenshot(path=str(output/f'{label}-{w}x{h}.png'),full_page=True)
   t.page.click('#pet-home');t.page.evaluate('scrollTo(0,0)');t.page.screenshot(path=str(output/f'{label}-home.png'),full_page=True)
  finally:t.tearDown()
finally:FormalPetTest.tearDownClass()
