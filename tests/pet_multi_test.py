"""Isolated contexts and route-only character fixtures. No public test mode or grants."""
import unittest
import pet_phase1_test as pet
import pet_storage_test as storage
MODULE = storage.MODULE

class MultiPetTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp = pet.PetBrowserTest.setUp
    tearDown = pet.PetBrowserTest.tearDown
    settle = pet.PetBrowserTest.settle
    step = pet.PetBrowserTest.step
    record = storage.TrialStorageTest.record
    put = storage.TrialStorageTest.put
    reload = storage.TrialStorageTest.reload

    def call(self, action='load', item=None, target='shiba', now=None, page=None):
        return (page or self.page).evaluate('''async a=>{
          const s=await import(a.module);return s.transact(a.action,a.item,a.now??Date.now(),a.now??Date.now(),a.target)
        }''',dict(module=MODULE,action=action,item=item,target=target,now=now))

    def fixture(self, coins=2120):
        config_source=(pet.ROOT/'pet/config.js').read_text().replace("shiba: { ...CHARACTER, name: 'しば犬' }", "shiba: { ...CHARACTER, name: 'しば犬' }, sloth: { ...CHARACTER, id:'sloth',name:'テストなまけもの' }, bear: { ...CHARACTER,id:'bear',name:'テストくま' }")
        self.context.route('**/pet/config.js?*',lambda r:r.fulfill(content_type='text/javascript',body=config_source))
        source=(pet.ROOT/'pet/pet.js').read_text()+"\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;window.__adopt=adoptPet;window.__shopTarget=()=>shopTargetId;"
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source))
        r=self.record();r['coins']=coins;self.put(r);self.reload()

    def three(self):
        self.fixture()
        self.call('adopt','sloth');self.reload()
        self.page.wait_for_function('document.querySelectorAll(".pet:not([hidden])").length===2')
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.call('adopt','bear');self.reload()
        self.page.wait_for_function('document.querySelectorAll(".pet:not([hidden])").length===3')
        self.step(.01)

    def test_v1_migration_and_old_tab_rejection(self):
        old=self.record();old['schemaVersion']=1;old['coins']=53
        p=old['pets']['shiba'];p.update(points=95,fullness=42.5,mood=63,strokes=2,lastStrokeAt=p['updatedAt'])
        self.page.evaluate('''async r=>{
          await new Promise((ok,no)=>{const q=indexedDB.deleteDatabase('history-master-pet-trial-v1');q.onsuccess=ok;q.onerror=no});
          const q=indexedDB.open('history-master-pet-trial-v1',1);q.onupgradeneeded=()=>q.result.createObjectStore('trial');
          await new Promise(ok=>q.onsuccess=ok);const db=q.result;
          await new Promise(ok=>{const tx=db.transaction('trial','readwrite');tx.objectStore('trial').put(r,'state');tx.oncomplete=ok});
          window.__oldDB=db;db.onversionchange=()=>{window.__versionChanged=true;db.close()};
        }''',old)
        result=self.call(now=p['updatedAt'])['record'];expected=dict(old,schemaVersion=2)
        self.assertEqual(result,expected)
        self.assertTrue(self.page.evaluate('__versionChanged'))
        error=self.page.evaluate('''()=>new Promise(ok=>{const q=indexedDB.open('history-master-pet-trial-v1',1);q.onerror=()=>ok(q.error.name);q.onsuccess=()=>ok('unexpected')})''')
        self.assertEqual(error,'VersionError');self.assertEqual(self.record(),expected)

    def test_blocked_upgrade_and_invalid_v1_remain_intact(self):
        old=self.record();old['schemaVersion']=1;old['pets']['shiba']['points']=999
        self.page.evaluate("""async r=>{
          await new Promise(ok=>{indexedDB.deleteDatabase('history-master-pet-trial-v1').onsuccess=ok});
          const q=indexedDB.open('history-master-pet-trial-v1',1);q.onupgradeneeded=()=>q.result.createObjectStore('trial');
          await new Promise(ok=>q.onsuccess=ok);window.__held=q.result;
          await new Promise(ok=>{const tx=__held.transaction('trial','readwrite');tx.objectStore('trial').put(r,'state');tx.oncomplete=ok});
        }""",old)
        error=self.page.evaluate("""async module=>{try{await (await import(module)).transact();return ''}catch(e){return e.message}}""",MODULE)
        self.assertIn('別のタブ',error)
        self.page.evaluate('__held.close()')
        error=self.page.evaluate("""async module=>{try{await (await import(module)).transact();return ''}catch(e){return e.message}}""",MODULE)
        self.assertIn('値',error);self.assertEqual(self.record(),old)

    def test_atomic_adoption_races_failure_and_public_gate(self):
        self.assertIn('準備中',self.call('adopt','sloth')['error'])
        self.fixture()
        with self.context.expect_page() as popup:
            self.page.evaluate("window.__other=window.open('/pet/','pet-race');void 0")
        other=popup.value;other.wait_for_function('!document.querySelector("#stroke").disabled')
        other.evaluate('''module=>{window.__purchase=async()=>{const s=await import(module);return s.transact('adopt','sloth')}}''',MODULE)
        results=self.page.evaluate('''async module=>{const s=await import(module);return Promise.all([s.transact('adopt','sloth'),__other.__purchase()])}''',MODULE)
        other.close()
        self.assertEqual(sum(not r.get('error') for r in results),1)
        self.assertEqual(self.record()['coins'],1120)
        self.call('adopt','bear');self.assertEqual(self.record()['coins'],120)
        self.assertIn('すでに',self.call('adopt','bear')['error'])
        self.call('reset');self.assertIn('足りません',self.call('adopt','bear')['error'])
        r=self.record();r['coins']=1000;self.put(r);self.reload()
        self.page.once('dialog',lambda d:d.dismiss());self.page.evaluate("__adopt('bear')")
        self.assertEqual(self.record()['coins'],1000)
        self.page.evaluate("()=>{window.__put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(){throw Error('disk full')}}")
        self.page.once('dialog',lambda d:d.accept());self.page.evaluate("__adopt('bear')")
        self.page.evaluate('()=>{IDBObjectStore.prototype.put=__put}')
        self.assertEqual(self.record()['coins'],1000);self.assertNotIn('bear',self.record()['pets'])

    def test_independent_states_all_decay_and_explicit_target_race(self):
        self.three();t=max(p['updatedAt'] for p in self.record()['pets'].values())
        baseline=self.call(now=t)['record']
        for i in range(7):
            for id in ['shiba','sloth','bear']:self.call('stroke',target=id,now=t+i*10000)
        r=self.record()
        self.assertEqual([p['points'] for p in r['pets'].values()],[30]*3)
        r=self.call(now=t+3600000)['record']
        for id,p in r['pets'].items():self.assertAlmostEqual(p['fullness'],baseline['pets'][id]['fullness']-1,places=6)
        tab=self.context.new_page();tab.goto(self.url+'/pet/');tab.wait_for_function('!document.querySelector("#stroke").disabled')
        self.call('select',target='bear',now=t+3600000,page=tab)
        self.call('buy','ball',target='sloth',now=t+3600000)
        r=self.record();self.assertEqual(r['pets']['sloth']['points'],35);self.assertEqual(r['pets']['bear']['points'],30)
        self.assertEqual(r['coins'],115);tab.close()

    def test_render_selection_props_lock_layout_and_single_loop(self):
        self.three()
        self.assertEqual(self.page.evaluate('__loops()'),1)
        before=self.record()
        self.page.locator('[data-pet-id="bear"]').click();self.settle()
        self.assertEqual(self.record()['pets']['bear']['points'],0)
        self.assertEqual(self.page.locator('#pet-name').inner_text(),'テストくま')
        self.page.locator('#pet-sloth').dispatch_event('click',{'detail':0});self.settle()
        self.assertEqual(self.record()['pets']['sloth']['points'],5)
        self.assertEqual(self.record()['pets']['bear']['points'],0)
        self.page.locator('#food').click();self.assertIn('テストなまけもの',self.page.locator('#shop-title').inner_text())
        other=self.reset_tab();self.call('select',target='bear',page=other);other.close()
        self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle()
        self.assertEqual(self.page.locator('#pet-name').inner_text(),'テストなまけもの')
        self.assertEqual(self.page.evaluate('__shopTarget()'),'sloth')
        self.page.locator('#items button').first.click();self.settle();self.step(.3)
        self.assertTrue(self.page.locator('#item-prop-sloth').is_visible())
        self.assertTrue(self.page.locator('#item-prop-bear').is_hidden())
        self.assertTrue(self.page.locator('[data-pet-id="bear"]').is_disabled())
        self.assertFalse(self.page.locator('dialog').evaluate('e=>e.open'))
        self.assertIsNone(self.page.evaluate('__shopTarget()'))
        self.assertEqual(self.page.locator('#pet-sloth').evaluate('e=>getComputedStyle(e).opacity'),'1')
        self.page.evaluate("__residents.get('bear').model.enter('walk')")
        x=self.page.evaluate("__residents.get('bear').model.x");self.step(.5)
        self.assertNotEqual(x,self.page.evaluate("__residents.get('bear').model.x"))
        self.assertEqual(self.page.locator('#pet-sloth').get_attribute('data-selected'),'true')
        self.step(3)
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900)]:
            self.page.set_viewport_size(dict(width=w,height=h));self.step(.01)
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),w)
            room=self.page.locator('#room').bounding_box()
            for node in self.page.locator('.pet').all():
                b=node.bounding_box();self.assertGreaterEqual(b['x'],room['x']);self.assertLessEqual(b['x']+b['width'],room['x']+room['width'])
        self.page.screenshot(path='/tmp/pet-multi.png')
        self.page.emulate_media(reduced_motion='reduce');self.step(20)
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def reset_tab(self):
        other=self.context.new_page();other.goto(self.url+'/pet/')
        other.wait_for_function('!document.querySelector("#stroke").disabled')
        return other

    def sloth_shop(self):
        self.page.locator('[data-pet-id="sloth"]').click();self.settle()
        self.page.locator('#food').click()
        self.assertIn('テストなまけもの',self.page.locator('#shop-title').inner_text())

    def assert_reset_untouched(self):
        self.settle();r=self.record()
        self.assertEqual(r['coins'],120)
        self.assertEqual(list(r['pets']),['shiba'])
        self.assertEqual(r['pets']['shiba']['points'],0)
        self.assertFalse(self.page.locator('#shop').evaluate('e=>e.open'))
        self.assertIsNone(self.page.evaluate('__shopTarget()'))
        self.assertEqual(self.page.locator('.item-prop[data-item]').count(),0)
        self.assertIn('購入を中止',self.page.locator('#save-status').inner_text())
        self.assertFalse(self.page.locator('#food').is_disabled())

    def test_shop_target_removed_on_restore_and_retry(self):
        for event in ['pageshow','save-retry']:
            with self.subTest(event=event):
                self.three();other=self.reset_tab();self.sloth_shop()
                self.call('reset',page=other)
                if event=='save-retry':self.page.locator('#save-retry').evaluate('e=>e.click()')
                else:self.page.evaluate('window.dispatchEvent(new Event("pageshow"))')
                self.assert_reset_untouched()
                # A retained old purchase button cannot buy for the new selection.
                self.page.locator('#items button').first.evaluate('e=>e.click()')
                self.assert_reset_untouched();other.close()
                self.reload();self.assertEqual(self.record()['coins'],120)

    def test_shop_target_removed_before_confirmation_without_refresh(self):
        self.three();other=self.reset_tab();self.sloth_shop()
        self.call('reset',page=other)
        self.assertEqual(self.page.locator('#pet-name').inner_text(),'テストなまけもの')
        self.assertEqual(self.page.evaluate('__shopTarget()'),'sloth')
        self.page.locator('#items button').first.evaluate('e=>{e.click();e.click()}')
        self.settle();self.assert_reset_untouched();other.close()

    def hold_selection(self):
        source=(pet.ROOT/'pet/storage.js').read_text().replace('export async function transact(', 'async function actualTransact(')
        source+='''\nexport async function transact(...args){const result=await actualTransact(...args);
          if(args[0]==='select' && window.__holdSelect){window.__holdSelect=false;window.__selectWaiting=true;
          await new Promise(r=>window.__releaseSelect=()=>{window.__selectWaiting=false;r()})}return result}'''
        self.page.route('**/pet/storage.js?*',lambda route:route.fulfill(content_type='text/javascript',body=source))
        self.reload();self.page.evaluate('window.__holdSelect=true')

    def touch(self, kind, x, y):
        if self.browser.browser_type.name != 'chromium': self.skipTest('CDP touch injection requires Chromium')
        if not hasattr(self,'cdp'): self.cdp=self.context.new_cdp_session(self.page)
        self.cdp.send('Input.dispatchTouchEvent',{
            'type':kind,'touchPoints':[] if kind in ['touchEnd','touchCancel'] else [dict(x=x,y=y,id=7)]})

    def sloth_center(self):
        self.page.locator('#pet-sloth').scroll_into_view_if_needed()
        b=self.page.locator('#pet-sloth').bounding_box()
        return b['x']+b['width']/2,b['y']+b['height']/2

    def test_nonselected_touch_release_cancel_and_lifecycle_during_selection(self):
        for outcome in ['up','cancel','pagehide','hidden']:
            with self.subTest(outcome=outcome):
                self.call('reset');self.three();self.hold_selection()
                x,y=self.sloth_center();self.touch('touchStart',x,y)
                self.page.wait_for_function('window.__selectWaiting',polling=10)
                self.assertTrue(self.page.locator('#food').is_disabled())
                if outcome=='up':self.touch('touchEnd',x,y)
                elif outcome=='cancel':self.touch('touchCancel',x,y)
                elif outcome=='pagehide':
                    self.page.evaluate('window.dispatchEvent(new Event("pagehide"))');self.touch('touchEnd',x,y)
                    self.page.evaluate('window.dispatchEvent(new Event("pageshow"))')
                else:
                    self.page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
                    self.touch('touchEnd',x,y)
                    self.page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'))")
                # Pointer capture must never be requested once the pointer ended.
                self.page.evaluate("()=>{const p=document.querySelector('#pet-sloth');window.__lateCaptures=0;p.setPointerCapture=()=>{__lateCaptures++;throw Error('late capture')};__releaseSelect()}")
                self.settle();self.step(.01)
                r=self.record()
                self.assertEqual(r['pets']['shiba']['points'],0)
                self.assertEqual(r['pets']['sloth']['points'],5 if outcome=='up' else 0)
                self.assertFalse(self.page.locator('#food').is_disabled())
                self.assertFalse(self.page.locator('[data-pet-id="shiba"]').is_disabled())
                self.assertEqual(self.page.evaluate('__loops()'),1)
                self.assertEqual(self.page.evaluate('__lateCaptures'),0)

    def test_nonselected_touch_continuous_stroke_and_release(self):
        self.three();x,y=self.sloth_center()
        self.touch('touchStart',x,y);self.settle()
        self.assertEqual(self.page.locator('#pet-name').inner_text(),'テストなまけもの')
        for i in range(45):
            self.touch('touchMove',x+(i%2)*8,y);self.step(.1)
        self.assertEqual(self.record()['pets']['sloth']['points'],5)
        self.assertEqual(self.record()['pets']['shiba']['points'],0)
        self.assertEqual(self.page.locator('#sprite-sloth').get_attribute('data-frame'),'pet_2')
        self.touch('touchEnd',x,y);self.step(4)
        self.assertNotIn(self.page.locator('#sprite-sloth').get_attribute('data-frame'),['pet_1','pet_2'])
        self.assertFalse(self.page.locator('[data-pet-id="shiba"]').is_disabled())
