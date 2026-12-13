"""Issue #202: deterministic faults through the real home/iframe entry.
Only served test responses expose state or shorten clocks; no product fault hooks.
"""
import json
import os
import subprocess
from collections import Counter
from pathlib import Path
import unittest

import pet_formal_test as formal

ROOT = formal.base.ROOT
CAPTURES = Path(os.environ.get('PET_RECOVERY_CAPTURES', '/tmp/pet202'))
PROBE = """
window.__residents=residents;
window.__queue=()=>({active:imageActive,queued:imageQueue.length});
window.__diagnostics=typeof imageDiagnostics==='undefined'?[]:imageDiagnostics;
window.__idle=()=>!saving&&!refreshing;
"""


class ImageRecovery(unittest.TestCase):
    setUpClass = classmethod(formal.FormalPetTest.setUpClass.__func__)
    tearDownClass = classmethod(formal.FormalPetTest.tearDownClass.__func__)
    ready = formal.FormalPetTest.ready
    install = formal.FormalPetTest.install
    tearDown = formal.FormalPetTest.tearDown

    def setUp(self):
        formal.FormalPetTest.setUp(self)
        self.page.set_default_timeout(12000)
        self.install()
        self.page.evaluate("""async()=>{profile='test';petSession={profile:'test',epoch:null};
          await petOp('load');await navigate('home');}""")
        self.source = (ROOT / 'pet/pet.js').read_text()
        self.seen = []
        self.max_active = 0
        self.pending = []
        self.page.route('**/pet/pet.js?*', lambda r: r.fulfill(
            content_type='text/javascript', body=self.instrument()))
        self.page.on('request', lambda r: self.seen.append(r.url) if '/assets/pet/' in r.url and '/gifts/' not in r.url else None)
        CAPTURES.mkdir(parents=True, exist_ok=True)

    def instrument(self):
        return self.source.replace('++imageActive; void imageQueue',
            '++imageActive; window.__maxActive=Math.max(window.__maxActive??0,imageActive); void imageQueue') + PROBE

    def seed(self, count=1):
        for i, id in enumerate(['shiba', 'sloth', 'bear'][:count]):
            self.page.evaluate("([action,id])=>petOp(action,id)", ['adopt' if i else 'adopt-free', id])

    def enter(self):
        self.page.click('#open-pet')
        self.page.frame_locator('#pet iframe').locator('#save-status').wait_for(state='attached')
        self.f = self.page.locator('#pet iframe').element_handle().content_frame()
        self.f.wait_for_function('window.__idle?.() && window.__residents', polling=10)
        return self.f

    def finish(self):
        self.f.wait_for_function("[...__residents.values()].every(e=>['ready','failed'].includes(e.imageStatus))", polling=10)
        self.f.wait_for_function('__queue().active===0 && __queue().queued===0', polling=10)
        self.assertLessEqual(self.f.evaluate('window.__maxActive??0'), 3)
        self.assertTrue(self.f.evaluate('[...__residents.values()].every(e=>e.sleepSettled)'))

    def states(self):
        return self.f.evaluate('Object.fromEntries([...__residents].map(([id,e])=>[id,e.imageStatus]))')

    def snapshot(self):
        return self.page.evaluate("async()=>{const d=await snapshotAllStores();return {states:d.petStates,tx:d.petTransactions,spends:d.coinSpends,coins:d.coinEvents,reviews:d.reviewEvents}}")

    def fault(self, frames, times=1, dimensions=False):
        counts = Counter()
        def handler(r):
            key = r.request.url.split('/assets/pet/')[1].split('.webp')[0]
            counts[key] += 1
            if counts[key] <= times:
                if dimensions:
                    r.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>')
                else:
                    r.abort()
            else:
                r.continue_()
        for frame in frames:
            self.page.route('**/assets/pet/' + frame + '.webp*', handler)
        return counts

    def normal(self, count):
        self.seed(count); self.enter(); self.finish()
        self.assertTrue(all(s == 'ready' for s in self.states().values()))
        urls = [u for u in self.seen if any('/'+id+'/' in u for id in ['shiba','sloth','bear'][:count])]
        self.assertEqual(len(urls), count * 21)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertFalse(any('imageRetry' in u for u in urls))
        self.assertEqual(self.f.evaluate('__maxActive'), 3)
        self.assertTrue(self.f.locator('#image-diagnostics').is_hidden())

    def test_normal_one(self):
        self.normal(1)

    def test_normal_two(self):
        self.normal(2)

    def test_normal_three(self):
        self.normal(3)

    def test_single_additional_adoption_recovers_first_failure(self):
        self.seed(); self.enter(); self.finish()
        counts=self.fault(['bear/blink'], times=1)
        before=self.snapshot()
        self.f.locator('[data-adopt="bear"]').click()
        self.f.wait_for_function("__diagnostics.some(d=>d.outcome==='retrying')", polling=10)
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertTrue(self.f.locator('#image-retry').is_hidden())
        self.finish()
        self.assertEqual(counts['bear/blink'], 2)
        self.assertEqual(self.states(), {'shiba':'ready','bear':'ready'})
        d=self.f.evaluate("__diagnostics.find(d=>d.outcome==='recovered')")
        self.assertEqual([d['origin'],d['attempts']], ['adoption',2])
        after=self.snapshot()
        self.assertEqual(len(after['tx']), len(before['tx'])+1)
        self.assertEqual(len(after['spends']), len(before['spends'])+1)
        self.assertEqual(after['spends'][-1]['amount'], 0)
        self.assertEqual(after['coins'], before['coins'])

    def test_baseline_failure_and_title_evidence(self):
        base='07f74f39b4c65fa993062a7137af7d3819068e6f'
        self.source=subprocess.check_output(['git','show',base+':pet/pet.js'],cwd=ROOT,text=True)
        html=subprocess.check_output(['git','show',base+':pet/formal.html'],cwd=ROOT,text=True)
        self.page.route('**/pet/formal.html?*', lambda r:r.fulfill(content_type='text/html',body=html))
        self.seed()
        counts=self.fault(['shiba/blink'], times=1)
        self.enter(); self.finish()
        self.assertEqual(counts['shiba/blink'], 1)
        self.assertEqual(self.states(), {'shiba':'failed'})
        self.assertTrue(self.f.locator('#error').is_visible())
        self.assertEqual(self.f.locator('.pet:not([hidden])').count(), 1)
        self.page.screenshot(path=CAPTURES/'before-error.png', full_page=True)
        self.f.locator('#food').click()
        result=self.f.locator('#shop-title').evaluate("e=>{const s=getComputedStyle(e);return {focused:document.activeElement===e,outline:s.outline,shadow:s.boxShadow,border:s.border}}")
        self.page.screenshot(path=CAPTURES/'before-shop.png', full_page=True)
        (CAPTURES/'before-title.json').write_text(json.dumps(result,indent=2))
        print('Shop title before:', json.dumps(result))
        self.assertTrue(result['focused'])

    def test_transient_multiple_sleep_and_followup(self):
        self.seed(3)
        counts = self.fault(['shiba/sleep', 'sloth/blink', 'bear/walk_1'], times=2)
        self.enter()
        before = self.snapshot()
        self.f.wait_for_function('__diagnostics.some(d=>d.outcome===\'retrying\')', polling=10)
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertTrue(self.f.locator('#image-retry').is_hidden())
        self.page.screenshot(path=CAPTURES / 'retrying.png', full_page=True)
        self.finish()
        self.assertTrue(all(s == 'ready' for s in self.states().values()))
        self.assertEqual(dict(counts), {'shiba/sleep':3,'sloth/blink':3,'bear/walk_1':3})
        self.assertEqual(self.snapshot(), before)
        diagnostics = self.f.evaluate('__diagnostics')
        recovered = [d for d in diagnostics if d['outcome']=='recovered']
        self.assertEqual(len(recovered), 3)
        self.assertTrue(all(d['attempts']==3 and d['origin']=='entry' and d['elapsedMs']>=700 for d in recovered))
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertTrue(self.f.locator('#image-diagnostics').is_visible())
        self.page.screenshot(path=CAPTURES / 'recovered.png', full_page=True)
        (CAPTURES / 'diagnostics.json').write_text(json.dumps(diagnostics, indent=2))
        normal = [u for u in self.seen if not any('/'+key+'.webp' in u for key in counts)]
        self.assertEqual(len(normal), len(set(normal)))

    def test_permanent_sleep_and_frame_manual_missing_only(self):
        self.seed(3)
        counts = self.fault(['sloth/sleep', 'bear/blink'], times=99)
        self.enter()
        before = self.snapshot(); self.finish()
        self.assertEqual(self.states(), {'shiba':'ready','sloth':'failed','bear':'failed'})
        self.assertEqual(dict(counts), {'sloth/sleep':3,'bear/blink':3})
        self.assertTrue(self.f.evaluate("__residents.get('sloth').partialImages.idle && __residents.get('bear').partialImages.idle"))
        self.assertEqual(self.f.evaluate("Object.keys(__residents.get('sloth').partialImages).length"), 20)
        self.assertEqual(self.snapshot(), before)
        self.f.select_option('#pet-list', 'shiba')
        self.f.wait_for_function('__idle() && !document.querySelector("#stroke").disabled')
        # A healthy resident may be jumping while another resident has an image
        # error. The existing stroke is deferred until landing, so wait for the
        # persisted result rather than an idle saving flag before it even starts.
        self.f.evaluate("__residents.get('shiba').model.enter('jump')")
        self.f.locator('#stroke').evaluate('e=>e.click()')
        self.f.wait_for_function("document.querySelector('#points').textContent==='5 / 40 Pt'", polling=10)
        self.f.wait_for_function('__idle()')
        saved = self.snapshot()
        self.assertEqual(next(s for s in saved['states'] if s['profile']=='test')['pets']['shiba']['points'], 5)
        self.page.screenshot(path=CAPTURES / 'failed.png', full_page=True)
        for key in counts:
            self.page.unroute('**/assets/pet/' + key + '.webp*')
        self.seen.clear()
        self.f.locator('#image-retry').click(); self.finish()
        self.assertTrue(all(s == 'ready' for s in self.states().values()))
        self.assertEqual(len(self.seen), 2)
        self.assertTrue(all('imageRetry=' in u for u in self.seen))
        self.assertEqual(self.snapshot(), saved)
        self.assertTrue(self.f.locator('#error').is_hidden())

    def test_dimensions_are_not_retried_and_other_error_stays_visible(self):
        self.seed(2)
        counts = self.fault(['shiba/sleep'], times=99, dimensions=True)
        self.page.route('**/assets/pet/sloth/blink.webp*', lambda r:self.pending.append(r))
        self.enter()
        self.f.wait_for_function("__residents.get('shiba').imageStatus==='failed'", polling=10)
        self.assertEqual(counts['shiba/sleep'], 1)
        self.assertEqual(self.states()['sloth'], 'loading')
        self.assertTrue(self.f.locator('#error').is_visible())
        self.assertTrue(self.f.locator('#image-retry').is_enabled())
        self.page.unroute('**/assets/pet/shiba/sleep.webp*')
        self.f.locator('#image-retry').click()
        self.f.wait_for_function("__residents.get('shiba').imageStatus==='ready'", polling=10)
        self.assertEqual(self.states()['sloth'], 'loading')
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        for r in self.pending:r.continue_()
        self.finish()
        self.assertIn('invalid dimensions', self.f.locator('#image-details').text_content())

    def test_frame_timeout_recovers(self):
        self.seed()
        self.source = self.source.replace('IMAGE_TIMEOUT_MS = 15000', 'IMAGE_TIMEOUT_MS = 150')
        def hold_first(r):
            if not self.pending:self.pending.append(r)
            else:r.continue_()
        self.page.route('**/assets/pet/shiba/blink.webp*', hold_first)
        self.enter()
        before = self.snapshot(); self.finish()
        self.assertEqual(self.states(), {'shiba':'ready'})
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.f.evaluate("__diagnostics.filter(d=>d.outcome==='recovered')[0].attempts"), 2)
        self.assertIn('load timeout', self.f.locator('#image-details').text_content())
        for r in self.pending:r.abort()

    def test_overall_timeout_sleep_and_background(self):
        for frame in ['sleep', 'blink']:
            with self.subTest(frame=frame):
                if frame=='sleep':self.seed(3)
                self.source = (ROOT/'pet/pet.js').read_text().replace('}, IMAGE_ATTEMPT_MS);', "}, entity.id==='shiba' ? 400 : IMAGE_ATTEMPT_MS);")
                pattern='**/assets/pet/shiba/'+frame+'.webp*'
                self.page.route(pattern, lambda r:self.pending.append(r))
                if frame=='blink':
                    self.page.goto(self.url); self.ready(); self.page.evaluate("profile='test';navigate('home')")
                self.enter(); self.finish()
                self.assertEqual(self.states(), {'shiba':'failed','sloth':'ready','bear':'ready'})
                self.assertEqual(self.f.evaluate("__residents.get('shiba').imageError.reason"), 'attempt timeout')
                self.assertEqual(len(self.pending), 1)
                self.page.unroute(pattern)
                for r in self.pending:r.abort()
                self.pending.clear()
                self.page.click('#pet-home')

    def test_hidden_during_retry_resumes_partial_without_old_retry(self):
        self.seed(2)
        counts = self.fault(['shiba/blink'], times=1)
        self.enter()
        self.f.wait_for_function('__diagnostics.some(d=>d.outcome===\'retrying\')', polling=10)
        self.f.evaluate("window.savedSleep=__residents.get('shiba').partialImages.sleep;Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
        self.f.wait_for_function('__queue().active===0 && __queue().queued===0', polling=10)
        self.f.wait_for_timeout(800)
        self.assertEqual(counts['shiba/blink'], 1)
        self.assertNotIn('loading', self.states().values())
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'))")
        self.finish()
        self.assertTrue(self.f.evaluate("savedSleep===__residents.get('shiba').images.sleep"))
        self.assertEqual(counts['shiba/blink'], 2)
        self.assertTrue(all(s=='ready' for s in self.states().values()))

    def test_sleep_retry_hidden_settles_barrier_and_resumes(self):
        self.seed(3)
        counts=self.fault(['shiba/sleep'], times=1)
        self.enter()
        self.f.wait_for_function("__diagnostics.some(d=>d.frame==='sleep'&&d.outcome==='retrying')", polling=10)
        self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
        self.f.wait_for_function('__queue().active===0 && __queue().queued===0 && [...__residents.values()].every(e=>e.sleepSettled)', polling=10)
        self.f.wait_for_timeout(800)
        self.assertEqual(counts['shiba/sleep'], 1)
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'))")
        self.finish()
        self.assertTrue(all(s=='ready' for s in self.states().values()))
        self.assertEqual(counts['shiba/sleep'], 2)

    def test_leave_and_reenter_during_fetch(self):
        self.seed()
        self.page.route('**/assets/pet/shiba/blink.webp*', lambda r:self.pending.append(r))
        self.enter()
        self.f.wait_for_function("__residents.get('shiba').partialImages.idle", polling=10)
        self.page.click('#pet-home')
        self.page.unroute('**/assets/pet/shiba/blink.webp*')
        for r in self.pending:r.abort()
        self.enter(); self.finish()
        self.assertEqual(self.states(), {'shiba':'ready'})
        self.assertTrue(self.f.locator('#error').is_hidden())

    def test_thumbnail_pending_adopt_and_selection(self):
        self.seed()
        self.page.route('**/assets/pet/bear/idle.webp*', lambda r:self.pending.append(r))
        self.enter(); self.finish()
        self.assertGreaterEqual(len(self.pending), 1)
        self.f.locator('[data-adopt="bear"]').click()
        self.f.wait_for_function("__residents.has('bear')", polling=10)
        self.f.select_option('#pet-list', 'shiba')
        self.f.wait_for_function("__residents.get('bear').partialImages.sleep", polling=10)
        self.page.unroute('**/assets/pet/bear/idle.webp*')
        # The removed thumbnail's request can be aborted independently of the resident.
        for i,r in enumerate(self.pending):
            if i==0:r.abort()
            else:r.continue_()
        self.finish()
        self.assertEqual(self.states(), {'shiba':'ready','bear':'ready'})
        self.assertEqual(self.f.locator('#pet-list').input_value(), 'shiba')
        self.assertTrue(self.f.locator('#error').is_hidden())
        data=self.snapshot()
        self.assertEqual(len([t for t in data['tx'] if t['profile']=='test' and t.get('action') in ['adopt','adopt-free']]), 2)

    def test_deadline_completion_before_and_after_clock_boundary(self):
        self.seed()
        self.source = self.source.replace('deadline = started + IMAGE_ATTEMPT_MS;',
            'deadline = started + IMAGE_ATTEMPT_MS; window.__deadline=deadline;')
        for after in [False, True]:
            with self.subTest(after=after):
                if after:
                    self.page.goto(self.url); self.ready(); self.page.evaluate("profile='test';navigate('home')")
                self.pending.clear()
                self.page.route('**/assets/pet/shiba/blink.webp*', lambda r:self.pending.append(r))
                self.enter()
                self.f.wait_for_function("Object.keys(__residents.get('shiba').partialImages).length===20", polling=10)
                # Hold only the final frame. Shift the monotonic clock by 1 ms on
                # either side; the real overall timer has not fired yet.
                self.f.evaluate("after=>{window.actualNow=performance.now.bind(performance);performance.now=()=>__deadline+(after?1:-1)}", after)
                self.page.unroute('**/assets/pet/shiba/blink.webp*')
                for r in self.pending:r.continue_()
                self.finish()
                self.assertEqual(self.states()['shiba'], 'failed' if after else 'ready')
                self.f.evaluate('performance.now=actualNow')
                self.page.click('#pet-home')

    def test_immediate_pause_resume_old_finally_and_selection(self):
        self.seed(3)
        self.page.route('**/assets/pet/shiba/blink.webp*', lambda r:self.pending.append(r))
        self.enter()
        self.f.wait_for_function("__residents.get('shiba').partialImages.idle", polling=10)
        self.f.select_option('#pet-list', 'bear')
        self.f.evaluate("window.old=__residents.get('shiba').imageController;window.dispatchEvent(new Event('pagehide'));window.dispatchEvent(new Event('pageshow'))")
        self.f.wait_for_function("__residents.get('shiba').imageController!==old", polling=10)
        self.page.unroute('**/assets/pet/shiba/blink.webp*')
        for r in self.pending:r.continue_()
        self.finish()
        self.assertTrue(all(s=='ready' for s in self.states().values()))
        self.assertEqual(self.f.locator('#pet-list').input_value(), 'bear')
        self.assertTrue(self.f.locator('#error').is_hidden())

    def test_reset_during_retry_and_readopt_same_character(self):
        self.seed()
        counts=self.fault(['shiba/blink'], times=1)
        self.enter()
        self.f.wait_for_function("__diagnostics.some(d=>d.outcome==='retrying')", polling=10)
        old=self.f
        self.page.wait_for_function('petPending===0')
        self.page.evaluate("resetTestGame('pet')")
        self.page.wait_for_function("document.querySelector('#test-pet-status').textContent.includes('初期化しました')")
        self.page.frame_locator('#pet iframe').locator('[data-adopt="shiba"]').click()
        self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        self.f.wait_for_function('window.__idle?.()', polling=10); self.finish()
        self.assertTrue(old.is_detached())
        self.assertEqual(self.states(), {'shiba':'ready'})
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertEqual(counts['shiba/blink'], 2)
        tx=[t for t in self.snapshot()['tx'] if t['profile']=='test']
        self.assertEqual([t['action'] for t in tx], ['adopt-free'])

    def test_profile_switch_and_backup_restore_discard_old_fetches(self):
        self.seed()
        self.page.route('**/assets/pet/shiba/blink.webp*', lambda r:self.pending.append(r))
        self.enter()
        self.f.wait_for_function("__residents.get('shiba').partialImages.idle", polling=10)
        old=self.f
        self.page.evaluate("navigate('pet','student')")
        self.page.frame_locator('#pet iframe').locator('[data-adopt="bear"]').click()
        self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        self.f.wait_for_function('window.__idle?.()', polling=10); self.finish()
        self.assertTrue(old.is_detached())
        self.assertEqual(self.states(), {'bear':'ready'})
        self.page.evaluate("navigate('pet','test')")
        self.page.frame_locator('#pet iframe').locator('#save-status').wait_for(state='attached')
        self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        self.f.wait_for_function("window.__residents?.get('shiba')?.partialImages.idle", polling=10)
        old=self.f
        self.page.evaluate("async()=>{const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});await replaceAllStores(d);await navigate('home');}")
        self.page.unroute('**/assets/pet/shiba/blink.webp*')
        for r in self.pending:r.abort()
        self.enter(); self.finish()
        self.assertTrue(old.is_detached())
        self.assertEqual(self.states(), {'shiba':'ready'})
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertEqual(len(self.snapshot()['tx']), 2)

    def test_unregistered_frame_is_not_retried_and_diagnostics_are_bounded(self):
        self.seed(3)
        # Make the entire manifest absent in the served module only. The actual
        # approved config/asset validation remains unchanged.
        self.source=self.source.replace("if (!key) {", "if (true) {")
        self.enter(); self.finish()
        self.assertTrue(all(s=='failed' for s in self.states().values()))
        records=self.f.evaluate('__diagnostics')
        self.assertEqual(len(records), 60)
        self.assertTrue(all(d['attempts']==1 and d['reason']=='unregistered frame' for d in records))
        self.assertEqual(len(self.seen), 0)

    def test_recovery_timing_five_repeats(self):
        self.seed()
        rows=[]
        for repeat in range(5):
            if repeat:
                self.page.goto(self.url); self.ready(); self.page.evaluate("profile='test';navigate('home')")
            self.fault(['shiba/blink'], times=1)
            self.enter(); self.finish()
            d=self.f.evaluate("__diagnostics.find(d=>d.outcome==='recovered')")
            self.assertEqual(d['attempts'], 2)
            self.assertGreaterEqual(d['elapsedMs'], 200)
            failure=self.f.evaluate("__diagnostics.find(d=>d.outcome==='retrying')")
            rows.append(dict(repeat=repeat, failureToRecoveryMs=d['elapsedMs']-failure['elapsedMs'], **d))
            self.page.unroute('**/assets/pet/shiba/blink.webp*')
            self.page.click('#pet-home')
        (CAPTURES/'recovery-timing.json').write_text(json.dumps(rows,indent=2))

    def test_shop_title_focus_and_keyboard(self):
        self.seed(2); self.enter(); self.finish()
        self.page.emulate_media(reduced_motion='reduce')
        for button in ['food','toy']:
            self.f.locator('#'+button).click()
            title=self.f.locator('#shop-title')
            self.assertTrue(title.evaluate('e=>document.activeElement===e'))
            self.assertEqual(title.get_attribute('tabindex'), '-1')
            self.assertIsNotNone(title.get_attribute('autofocus'))
            self.assertEqual(title.evaluate('e=>getComputedStyle(e).outlineStyle'), 'none')
            self.page.screenshot(path=CAPTURES/('after-shop-'+button+'.png'), full_page=True)
            result=title.evaluate("e=>({focused:document.activeElement===e,outline:getComputedStyle(e).outline,shadow:getComputedStyle(e).boxShadow,border:getComputedStyle(e).border})")
            (CAPTURES/('after-title-'+button+'.json')).write_text(json.dumps(result,indent=2))
            print('Shop title after '+button+':', json.dumps(result))
            self.page.keyboard.press('Tab')
            self.assertTrue(self.f.locator('#shop-target').evaluate('e=>document.activeElement===e'))
            self.assertNotEqual(self.f.locator('#shop-target').evaluate('e=>getComputedStyle(e).outlineStyle'), 'none')
            self.f.select_option('#shop-target', 'shiba')
            self.page.keyboard.press('Tab')
            self.assertNotEqual(self.f.locator('#items button').first.evaluate('e=>getComputedStyle(e).outlineStyle'), 'none')
            self.page.keyboard.press('Escape')
            self.f.wait_for_function('id=>document.activeElement.id===id', arg=button)


class SleepRetryScheduling(unittest.TestCase):
    """Shared deadlines and first-sleep barrier; all fault hooks are served only."""
    setUpClass = classmethod(ImageRecovery.setUpClass.__func__)
    tearDownClass = classmethod(ImageRecovery.tearDownClass.__func__)
    ready = ImageRecovery.ready
    install = ImageRecovery.install
    tearDown = ImageRecovery.tearDown
    seed = ImageRecovery.seed
    enter = ImageRecovery.enter
    finish = ImageRecovery.finish
    states = ImageRecovery.states
    snapshot = ImageRecovery.snapshot
    fault = ImageRecovery.fault
    BASE = '24869286bcace0bce6879da8805adcb5552651af'

    def setUp(self):
        ImageRecovery.setUp(self)
        self.seed(3)
        self.scale_deadlines()

    def scale_deadlines(self):
        # Scale EVERY resident, including both healthy residents. Preserve the
        # exact ratios: 15000/45000/200/500 -> 600/1800/8/20 (factor .04).
        self.source = self.source.replace('IMAGE_TIMEOUT_MS = 15000', 'IMAGE_TIMEOUT_MS = 600').replace(
            'IMAGE_ATTEMPT_MS = 45000', 'IMAGE_ATTEMPT_MS = 1800').replace(
            'IMAGE_RETRY_DELAYS = [200, 500]', 'IMAGE_RETRY_DELAYS = [8, 20]')

    def instrument(self):
        source = ImageRecovery.instrument(self)
        source = 'window.__reviewActive=new Set();window.__reviewDispatches=[];window.__reviewEnds={};window.__reviewStarts={};\n' + source
        source = source.replace('deadline = started + IMAGE_ATTEMPT_MS;',
            'deadline = started + IMAGE_ATTEMPT_MS; window.__reviewStarts[entity.id]=started;')
        source = source.replace('const run = async () => {', """const run = async () => {
          const key=entity.id+'/'+frame;
          const bad=residents.get('shiba');
          __reviewDispatches.push({id:entity.id,frame,time:performance.now(),
            activeBefore:[...__reviewActive],
            initialPending:[...residents.values()].filter(e=>e.imageStatus==='loading'&&!e.partialImages.sleep&&!e.sleepInitialSettled).map(e=>e.id),
            waitingSleep:!!bad&&bad.sleepInitialSettled===true&&!bad.sleepSettled,
            diagnosedRetry:imageDiagnostics.some(d=>d.character==='shiba'&&d.frame==='sleep'&&d.outcome==='retrying')});
          __reviewActive.add(key);""")
        source = source.replace('finally { --imageActive; pumpImages(); }',
            'finally { __reviewActive.delete(key); --imageActive; pumpImages(); }')
        for state in ['ready', 'failed']:
            target = "entity.imageStatus = '"+state+"';"
            source = source.replace(target, target+" window.__reviewEnds[entity.id]={status:'"+state+"',elapsedMs:performance.now()-__reviewStarts[entity.id],frames:Object.keys(entity.partialImages).length};")
        return source + '\nwindow.__reviewAccept=acceptRecord;window.__reviewRecord=()=>record;'

    def hold_sleep(self, successes_after=None):
        def route(r):
            self.pending.append(r)
            if successes_after is not None and len(self.pending)>successes_after:
                r.continue_()
        self.page.route('**/assets/pet/shiba/sleep.webp*', route)

    def wait_healthy(self):
        self.f.wait_for_function("['sloth','bear'].every(id=>__residents.get(id).imageStatus==='ready')", polling=5)
        self.assertEqual(self.states()['shiba'], 'loading')
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertTrue(self.f.locator('#image-retry').is_hidden())
        self.assertTrue(self.f.evaluate("['sloth','bear'].every(id=>Object.keys(__residents.get(id).images).length===21)"))

    def record_result(self, name, **extra):
        result=self.f.evaluate("({completed:__reviewEnds,dispatches:__reviewDispatches,maxActive:window.__maxActive,queue:__queue(),residents:[...__residents.values()].map(e=>({id:e.id,status:e.imageStatus,frames:Object.keys(e.partialImages).length,initial:e.sleepInitialSettled??null,final:e.sleepSettled,error:e.imageError}))})")
        result.update(extra)
        kind=self.browser.browser_type.name
        (CAPTURES/('review-'+name+'-'+kind+'.json')).write_text(json.dumps(result,indent=2))
        print('Sleep scheduling '+name+' '+kind+': '+json.dumps({k:v for k,v in result.items() if k!='dispatches'}))
        return result

    def assert_empty(self):
        self.f.wait_for_function('__queue().active===0 && __queue().queued===0 && __reviewActive.size===0', polling=5)
        self.assertLessEqual(self.f.evaluate('__maxActive'),3)

    def release_requests(self):
        self.page.unroute('**/assets/pet/shiba/sleep.webp*')
        for r in self.pending:r.abort()
        self.pending.clear()

    def test_review_before_equal_deadlines_reproduce_healthy_timeout(self):
        self.source=subprocess.check_output(['git','show',self.BASE+':pet/pet.js'],cwd=ROOT,text=True)
        self.scale_deadlines(); self.hold_sleep(); self.enter()
        self.f.wait_for_function("['sloth','bear'].every(id=>__residents.get(id).partialImages.sleep)&&__diagnostics.some(d=>d.character==='shiba'&&d.outcome==='retrying')", polling=5)
        blocked=self.f.evaluate("({queue:__queue(),healthy:['sloth','bear'].map(id=>({id,status:__residents.get(id).imageStatus,frames:Object.keys(__residents.get(id).partialImages).length}))})")
        self.assertEqual(blocked['queue']['queued'],40)
        self.assertTrue(all(e['frames']==1 and e['status']=='loading' for e in blocked['healthy']))
        self.finish(); self.assert_empty()
        self.assertEqual(self.states(),dict.fromkeys(['shiba','sloth','bear'],'failed'))
        self.assertTrue(self.f.evaluate("[...__residents.values()].every(e=>e.imageError.reason==='attempt timeout')"))
        self.assertEqual(len(self.pending),3)
        self.record_result('before-equal-deadlines',baseline=self.BASE,scale=.04,blocked=blocked)
        self.release_requests()

    def test_review_sleep_backoff_releases_slots_and_recovers(self):
        # Use the actual 200/500 ms backoff to observe work during the wait itself.
        self.source=self.source.replace('IMAGE_RETRY_DELAYS = [8, 20]', 'IMAGE_RETRY_DELAYS = [200, 500]')
        counts=self.fault(['shiba/sleep'],times=1)
        self.enter(); before=self.snapshot(); self.finish(); self.assert_empty()
        self.assertEqual(self.states(),dict.fromkeys(['shiba','sloth','bear'],'ready'))
        self.assertEqual(counts['shiba/sleep'],2)
        self.assertEqual(self.snapshot(),before)
        progressed=self.f.evaluate("__reviewDispatches.some(d=>d.id!=='shiba'&&d.frame!=='sleep'&&d.waitingSleep&&d.diagnosedRetry&&!d.activeBefore.includes('shiba/sleep'))")
        self.assertTrue(progressed,'Healthy follow-ups must dispatch during sleep backoff, outside its slot.')
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.record_result('backoff-recovered')

    def test_review_long_sleep_retry_isolates_failure_and_manual_reload(self):
        self.hold_sleep(); self.enter(); before=self.snapshot()
        self.wait_healthy()
        self.f.wait_for_function("__reviewActive.has('shiba/sleep')",polling=5)
        self.assertTrue(self.f.evaluate("__residents.get('shiba').sleepInitialSettled&&!__residents.get('shiba').sleepSettled"))
        self.assertTrue(self.f.evaluate("['sloth','bear'].every(id=>__reviewEnds[id].elapsedMs<1800)"))
        self.assertEqual(self.snapshot(),before)
        self.f.select_option('#pet-list','sloth'); self.f.wait_for_function('__idle()',polling=5)
        self.f.locator('#stroke').evaluate('e=>e.click()')
        self.f.wait_for_function("document.querySelector('#points').textContent==='5 / 40 Pt'",polling=5)
        self.finish(); self.assert_empty()
        self.assertEqual(self.states(),{'shiba':'failed','sloth':'ready','bear':'ready'})
        self.assertIn('しば犬の画像',self.f.locator('#error').text_content())
        self.assertNotIn('なまけもの',self.f.locator('#error').text_content())
        self.assertNotIn('くま',self.f.locator('#error').text_content())
        self.assertEqual(len(self.pending),3)
        self.assertEqual(self.f.evaluate("__residents.get('shiba').imageError.reason"),'attempt timeout')
        self.f.evaluate("window.goodImages=['sloth','bear'].map(id=>__residents.get(id).images)")
        self.record_result('after-equal-deadlines',scale=.04)
        self.release_requests(); self.seen.clear(); saved=self.snapshot()
        self.f.locator('#image-retry').click(); self.finish(); self.assert_empty()
        self.assertEqual(self.states(),dict.fromkeys(['shiba','sloth','bear'],'ready'))
        self.assertEqual(self.snapshot(),saved)
        self.assertEqual(len(self.seen),21)
        self.assertTrue(all('/shiba/' in u for u in self.seen))
        self.assertTrue(self.f.evaluate("['sloth','bear'].every((id,i)=>__residents.get(id).images===goodImages[i])"))

    def test_review_long_sleep_third_request_recovers_without_blocking_healthy(self):
        self.hold_sleep(successes_after=2); self.enter(); before=self.snapshot()
        self.wait_healthy(); self.finish(); self.assert_empty()
        self.assertEqual(self.states(),dict.fromkeys(['shiba','sloth','bear'],'ready'))
        self.assertEqual(len(self.pending),3)
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.assertEqual(self.snapshot(),before)
        metrics=self.record_result('long-retry-recovered',scale=.04)['completed']
        self.assertTrue(all(metrics[id]['elapsedMs']<metrics['shiba']['elapsedMs']<1800 for id in ['sloth','bear']))
        self.page.unroute('**/assets/pet/shiba/sleep.webp*')
        for r in self.pending[:2]:r.abort()

    def test_review_normal_initial_sleeps_still_precede_followups(self):
        self.source=self.source.replace('IMAGE_TIMEOUT_MS = 600','IMAGE_TIMEOUT_MS = 15000').replace('IMAGE_ATTEMPT_MS = 1800','IMAGE_ATTEMPT_MS = 45000').replace('IMAGE_RETRY_DELAYS = [8, 20]','IMAGE_RETRY_DELAYS = [200, 500]')
        pending=[]
        self.page.route('**/assets/pet/**',lambda r:r.continue_() if '/gifts/' in r.request.url else pending.append(r))
        self.enter()
        self.f.wait_for_function('__reviewDispatches.length===3',polling=5)
        self.assertTrue(all('/sleep.webp' in r.request.url for r in pending))
        self.assertEqual(len(pending),3)
        self.assertEqual(self.f.evaluate('__queue().queued'),0)
        self.page.unroute('**/assets/pet/**')
        for r in pending:r.continue_()
        self.finish(); self.assert_empty()
        self.assertTrue(self.f.evaluate("__reviewDispatches.filter(d=>d.frame!=='sleep').every(d=>d.initialPending.length===0)"))
        self.assertEqual(len(self.seen),63)
        self.assertEqual(len(set(self.seen)),63)
        self.assertTrue(self.f.locator('#image-diagnostics').is_hidden())

    def lifecycle(self, mode):
        self.hold_sleep(); self.enter(); self.wait_healthy()
        self.f.evaluate("window.oldEntity=__residents.get('shiba');window.oldController=oldEntity.imageController;window.goodImages=['sloth','bear'].map(id=>__residents.get(id).images)")
        if mode=='hidden':
            self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
        else:self.f.evaluate("window.dispatchEvent(new Event('pagehide'))")
        self.assert_empty()
        self.f.wait_for_function("[...__residents.values()].every(e=>e.sleepInitialSettled&&e.sleepSettled)",polling=5)
        self.assertTrue(self.f.locator('#error').is_hidden())
        self.release_requests()
        if mode=='hidden':
            self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'))")
        else:self.f.evaluate("window.dispatchEvent(new Event('pageshow'))")
        self.finish(); self.assert_empty()
        self.assertTrue(self.f.evaluate("oldController!==__residents.get('shiba').imageController&&oldController.signal.aborted"))
        self.assertTrue(self.f.evaluate("['sloth','bear'].every((id,i)=>goodImages[i]===__residents.get(id).images)"))
        self.assertEqual(self.states(),dict.fromkeys(['shiba','sloth','bear'],'ready'))

    def test_review_hidden_during_sleep_retry_cleans_priority(self):
        self.lifecycle('hidden')

    def test_review_pagehide_during_sleep_retry_cleans_priority(self):
        self.lifecycle('pagehide')

    def test_review_disappearance_and_same_id_restore_reject_old_priority(self):
        self.hold_sleep(); self.enter(); self.wait_healthy()
        self.f.evaluate("""()=>{window.oldEntity=__residents.get('shiba');window.savedRecord=__reviewRecord();
          const next=structuredClone(savedRecord);delete next.pets.shiba;next.selectedPetId='sloth';__reviewAccept(next);}""")
        self.assert_empty(); self.release_requests()
        self.f.evaluate('__reviewAccept(savedRecord)')
        self.finish(); self.assert_empty()
        self.assertTrue(self.f.evaluate("oldEntity!==__residents.get('shiba')&&oldEntity.imageController.signal.aborted"))
        self.assertTrue(self.f.evaluate("[...__residents.values()].every(e=>e.sleepInitialSettled&&e.sleepSettled)"))
        self.assertEqual(self.states(),dict.fromkeys(['sloth','bear','shiba'],'ready'))

    def test_review_reset_during_sleep_retry_replaces_priority_generation(self):
        self.hold_sleep(); self.enter(); self.wait_healthy()
        old=self.f
        self.page.wait_for_function('petPending===0',polling=5)
        self.page.evaluate("resetTestGame('pet')")
        self.page.wait_for_function("document.querySelector('#test-pet-status').textContent.includes('初期化しました')",polling=5)
        self.release_requests()
        self.page.frame_locator('#pet iframe').locator('[data-adopt="shiba"]').click()
        self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        self.f.wait_for_function('window.__idle?.()',polling=5)
        self.finish(); self.assert_empty()
        self.assertTrue(old.is_detached())
        self.assertEqual(self.states(),{'shiba':'ready'})
        self.assertTrue(self.f.evaluate("__residents.get('shiba').sleepInitialSettled&&__residents.get('shiba').sleepSettled"))


if __name__ == '__main__':
    unittest.main()
