"""Care UI integration; reuse the pet suite's controlled rAF and isolated server."""
import unittest
import pet_phase1_test as pet

class CareBrowserTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp = pet.PetBrowserTest.setUp
    tearDown = pet.PetBrowserTest.tearDown
    step = pet.PetBrowserTest.step
    settle = pet.PetBrowserTest.settle

    def points(self):
        self.settle()
        return self.page.locator('#points').inner_text()

    def shop(self, kind='food', index=0):
        self.settle()
        self.page.locator('#'+kind).evaluate('e=>e.click()')
        self.item_index = index

    def buy(self):
        return self.page.locator('#items button').nth(self.item_index)

    def purchase_item(self, double=False):
        self.buy().evaluate('e=>{e.click();e.click()}' if double else 'e=>e.click()')
        self.settle()

    def test_initial_input_cooldown_and_preview(self):
        self.assertEqual(self.points(), '0 / 40 Pt')
        self.assertEqual(self.page.locator('#coins').inner_text(), '120枚')
        self.assertEqual(self.page.locator('#fullness-value').inner_text(), '70')
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall')
        self.page.locator('#pet').dispatch_event('pointerdown', {'isPrimary': True, 'pointerId':1, 'pointerType':'touch', 'clientX':100, 'clientY':100})
        self.page.locator('#pet').dispatch_event('click', {'detail':1})
        self.assertEqual(self.points(),'5 / 40 Pt')
        self.page.locator('#stroke').evaluate('e=>{for(let i=0;i<20;i++)e.click()}')
        self.assertEqual(self.points(),'5 / 40 Pt')
        self.step(12)  # automatic animation/afterglow cannot award
        self.assertEqual(self.points(),'5 / 40 Pt')
        self.page.evaluate('__wall+=10000')
        self.page.locator('#stroke').evaluate('e=>e.click()')
        self.assertEqual(self.points(),'10 / 40 Pt')
        self.page.select_option('#mode','eat',force=True)
        self.page.evaluate('__wall+=10000');self.step(.01)
        self.page.locator('#stroke').evaluate('e=>e.click()');self.step(4)
        self.assertEqual(self.points(),'10 / 40 Pt')
        self.assertFalse(self.page.locator('#food').is_disabled())
        self.shop();self.assertTrue(self.buy().is_disabled())
        self.assertIn('開発用確認中',self.page.locator('.item-reason').first.inner_text())
        self.page.locator('#shop-cancel').click()
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')

    def test_purchase_cancel_double_lock_and_return(self):
        self.shop();self.page.locator('#shop-cancel').click()
        self.assertEqual(self.points(),'0 / 40 Pt')
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.shop()
        self.assertEqual(self.page.locator('#items section p').first.inner_text(),'50枚')
        self.purchase_item(double=True)
        self.assertEqual(self.page.locator('#coins').inner_text(),'70枚')
        self.assertEqual(self.points(),'3 / 40 Pt')
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'eat')
        self.assertTrue(self.page.locator('#mode').is_disabled())
        self.page.locator('#pet').dispatch_event('click',{'detail':0})
        self.page.locator('#food').evaluate('e=>e.click()')
        self.assertFalse(self.page.locator('#shop').evaluate('e=>e.open'))
        self.assertEqual(self.points(),'3 / 40 Pt')
        self.step(.3);self.assertEqual(self.page.locator('#sprite').get_attribute('data-frame'),'eat_2')
        self.step(3);self.assertFalse(self.page.locator('#mode').is_disabled())
        self.page.evaluate("async ()=>{await (await import('/pet/storage.js?v=1.7.75')).transact('grant')}");self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle();self.step(.01)
        self.shop('toy');self.purchase_item()
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'play')
        self.assertEqual(self.page.locator('#coins').inner_text(),'990枚')
        self.step(1);self.assertTrue(self.page.locator('#toy').is_disabled())
        self.assertTrue(self.page.locator('#item-prop').is_visible())
        self.step(2);self.assertFalse(self.page.locator('#toy').is_disabled())

    def test_reset_lifecycle_and_reload(self):
        self.shop();self.purchase_item();self.step(4)
        self.page.locator('#reset').evaluate('e=>e.click()')
        self.assertEqual(self.page.locator('#coins').inner_text(),'70枚')
        self.page.once('dialog',lambda d:d.dismiss())
        self.page.locator('#care-reset').click();self.settle();self.assertEqual(self.points(),'3 / 40 Pt')
        self.page.once('dialog',lambda d:d.accept())
        self.page.locator('#care-reset').click();self.settle();self.assertEqual(self.points(),'0 / 40 Pt')
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="shiba"]').click();self.settle()
        self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall; __wall+=3600000; window.dispatchEvent(new Event("pageshow"));window.dispatchEvent(new Event("pageshow"))')
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.settle()
        self.page.reload();self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=50)
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')

    def test_layout_and_text_size(self):
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(700,500)]:
            self.page.set_viewport_size({'width':w,'height':h})
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),w)
            for id in ['stroke','food','toy']:
                self.assertGreaterEqual(self.page.locator('#'+id).bounding_box()['height'],44)
            if w in [390,844,820,1180]:
                box=self.page.locator('#toy').bounding_box()
                self.assertLessEqual(box['y']+box['height'],h)
        self.page.evaluate('document.documentElement.style.fontSize="200%"')
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),700)

    def test_continuous_real_input_and_no_afterglow_rewards(self):
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall')
        box=self.page.locator('#pet').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x,'clientY':y})
        for i in range(40):
            self.page.evaluate('__wall+=300')
            self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x+(i%2)*7,'clientY':y})
            self.step(.3)
        self.assertEqual(self.points(),'10 / 40 Pt')
        self.page.locator('#pet').dispatch_event('pointerleave')
        self.page.evaluate('__wall+=20000');self.step(10)
        self.assertEqual(self.points(),'10 / 40 Pt')

    def test_level_notification_insufficient_and_jump_guard(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.page.evaluate("async ()=>{const {transact}=await import('/pet/storage.js?v=1.7.75');for(let i=0;i<2;i++)await transact('grant')}");self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle();self.step(.01)
        for i in range(26):
            self.shop('toy'); self.purchase_item(); self.step(3)
            if i==7:
                self.assertIn('Lv.2になったよ',self.page.locator('#growth').inner_text())
                self.assertEqual(self.page.locator('#level').inner_text(),'Lv.2')
                self.assertEqual(self.points(),'0 / 55 Pt')
                self.assertEqual(self.page.locator('#friendship').evaluate('e=>e.value'),0)
            if i in [8,19]:
                total,needed = (5,55) if i == 8 else (5,70)
                self.assertEqual(self.points(),f'{total} / {needed} Pt')
                self.assertAlmostEqual(self.page.locator('#friendship').evaluate('e=>e.value'),total/needed)
        self.assertEqual(self.page.locator('#coins').inner_text(),'40枚')
        before=self.points(); self.shop('toy');self.assertTrue(self.buy().is_disabled())
        self.assertIn('足りません',self.page.locator('.item-reason').first.inner_text())
        self.assertEqual(self.points(),before)
        self.assertEqual(self.page.locator('#coins').inner_text(),'40枚')
        self.page.locator('#shop-cancel').click()
        self.page.emulate_media(reduced_motion='no-preference')
        for _ in range(500):
            self.step(.1)
            if self.page.locator('#room').get_attribute('data-state') == 'jump':
                break
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'jump')
        self.page.locator('#food').evaluate('e=>e.click()')
        self.assertTrue(self.page.locator('#shop').evaluate('e=>e.open'))
        self.assertTrue(self.buy().is_disabled())
        self.assertIn('ジャンプ',self.page.locator('.item-reason').first.inner_text())

    def test_level_progress_and_max_from_cumulative_care(self):
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall')
        previous = 0
        for total, label, value, level in [(40,'0 / 55 Pt',0,2), (45,'5 / 55 Pt',5/55,2),
                                           (95,'0 / 70 Pt',0,3), (100,'5 / 70 Pt',5/70,3),
                                           (900,'MAX',1,10)]:
            for _ in range((total-previous)//5):
                self.page.evaluate("__wall+=86400000; document.querySelector('#stroke').click()")
                self.settle()
            previous = total
            self.assertEqual(self.points(),label)
            self.assertAlmostEqual(self.page.locator('#friendship').evaluate('e=>e.value'),value)
            self.assertEqual(self.page.locator('#level').inner_text(),f'Lv.{level}'+(' MAX' if level==10 else ''))
            if total in [40,95,900]:
                self.assertIn(f'Lv.{level}になったよ',self.page.locator('#growth').inner_text())

    def test_care_dom_changes_only_with_displayed_values(self):
        self.page.evaluate("""()=>{
          const base=Date.now(); Date.now=()=>base+__time;
          window.__mutations=[];
          window.__careObserver=new MutationObserver(records=>__mutations.push(...records));
          const options={subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['value','disabled']};
          __careObserver.observe(document.querySelector('#care-status'),options);
          __careObserver.observe(document.querySelector('.actions'),options);
          __careObserver.observe(document.querySelector('#panel'),options);
          document.querySelector('#stroke').focus();
        }""")
        self.step(1)
        self.assertEqual(self.page.evaluate('__mutations.length'),0)
        self.assertEqual(self.page.evaluate('document.activeElement.id'),'stroke')
        self.page.locator('#stroke').evaluate('e=>e.click()')
        self.assertEqual(self.points(),'5 / 40 Pt')
        self.assertEqual(self.page.locator('#mood-value').inner_text(),'75')
        self.assertEqual(self.page.locator('#mood').evaluate('e=>e.value'),75)
        self.page.evaluate('__mutations=[]')
        self.step(2.49)
        self.assertEqual(self.page.locator('#growth').inner_text(),'+5 Pt')
        self.assertEqual(self.page.evaluate("__mutations.filter(m=>document.querySelector('#care-status').contains(m.target)).length"),0)
        self.step(.01)
        self.assertEqual(self.page.locator('#growth').inner_text(),'')
        self.assertEqual(self.page.evaluate('document.activeElement.id'),'stroke')
        self.page.evaluate('__mutations=[]');self.step(.1)
        self.assertEqual(self.page.evaluate('__mutations.length'),0)
        self.page.evaluate('Date.now=()=>1e13; window.dispatchEvent(new Event("pageshow"))')
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'0')
        self.assertEqual(self.page.locator('#fullness').evaluate('e=>e.value'),0)
        self.assertEqual(self.page.locator('#mood-value').inner_text(),'0')
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def fund(self):
        self.page.evaluate("async ()=>{await (await import('/pet/storage.js?v=1.7.75')).transact('grant')}")
        self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle();self.step(.01)

    def test_all_props_purchase_lifetime_and_motion(self):
        self.fund()
        prop = self.page.locator('#item-prop')
        self.assertTrue(prop.is_hidden())
        for kind, index, item, duration in [('food',0,'meal',3),('food',1,'snack',3),
                                           ('food',2,'feast',3),('toy',0,'ball',3),('toy',1,'plush',3)]:
            # Frequent automatic jumps still block purchases until landing.
            if self.page.locator('#room').get_attribute('data-state') == 'jump':
                self.step(.7)
            self.shop(kind,index)
            self.assertTrue(prop.is_hidden())
            self.purchase_item(double=True)
            self.assertTrue(prop.is_visible(), (item, self.page.locator('#room').get_attribute('data-state')))
            self.assertEqual(prop.get_attribute('data-item'),item)
            before = prop.get_attribute('style')
            self.step(.3 if kind == 'food' else .2)
            self.assertNotEqual(prop.get_attribute('style'),before)
            self.assertEqual(prop.get_attribute('data-item'),item)
            self.assertTrue(self.page.locator('#mode').is_disabled())
            self.step(duration)
            self.assertTrue(prop.is_hidden())
            self.assertIsNone(prop.get_attribute('data-item'))
        self.assertEqual(self.page.locator('#coins').inner_text(),'640枚')

    def test_props_cancel_insufficient_and_lifecycle(self):
        self.fund()
        prop = self.page.locator('#item-prop')
        self.shop(); self.page.locator('#shop-cancel').click()
        self.assertTrue(prop.is_hidden())
        for kind,event in [('food','pagehide'),('food','pageshow'),('food','visibilitychange'),
                           ('toy','pagehide'),('toy','pageshow'),('toy','visibilitychange')]:
            self.shop(kind); self.purchase_item()
            self.assertTrue(prop.is_visible())
            if event == 'visibilitychange':
                self.page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
            else:
                self.page.evaluate('event=>window.dispatchEvent(new Event(event))',event)
            self.assertTrue(prop.is_hidden())
            self.page.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('pageshow'))")
            self.step(4); self.assertTrue(prop.is_hidden())
        self.page.once('dialog',lambda d:d.accept())
        self.page.locator('#care-reset').click()
        self.assertTrue(prop.is_hidden())
        self.page.emulate_media(reduced_motion='reduce')
        self.settle()
        self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="shiba"]').click();self.settle()
        self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        self.fund();self.fund()
        prop=self.page.locator('.item-prop')
        for _ in range(26):
            self.shop('toy');self.purchase_item()
            before=prop.get_attribute('style');self.step(.2)
            self.assertEqual(prop.get_attribute('style'),before)
            self.step(3)
        self.shop('toy');self.assertTrue(self.buy().is_disabled())
        self.assertIn('足りません',self.page.locator('.item-reason').first.inner_text())
        self.assertTrue(prop.is_hidden())
        self.page.locator('#shop-cancel').click()
        self.page.select_option('#mode','eat',force=True);self.step(.1)
        self.page.locator('#reset').evaluate('e=>e.click()')
        self.assertTrue(prop.is_hidden())

    def test_prop_alignment_viewports_flip_and_reduced_food(self):
        self.fund()
        self.page.emulate_media(reduced_motion='reduce')
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900)]:
            self.fund();self.fund()
            self.page.set_viewport_size({'width':w,'height':h})
            for flip in [False,True]:
                self.page.locator('#flip').evaluate("(e,value)=>{e.checked=value;e.dispatchEvent(new Event('change'))}",flip)
                for kind in ['food','toy']:
                    self.shop(kind);self.purchase_item()
                    prop=self.page.locator('#item-prop');box=prop.bounding_box()
                    room=self.page.locator('#room').bounding_box();petbox=self.page.locator('#pet').bounding_box()
                    center=petbox['x']+petbox['width']/2
                    self.assertLess(box['x']+box['width']/2,center) if flip else self.assertGreater(box['x']+box['width']/2,center)
                    self.assertGreaterEqual(box['x'],room['x'])
                    self.assertLessEqual(box['x']+box['width'],room['x']+room['width'])
                    self.assertGreaterEqual(box['y'],room['y']+room['height']*.62)
                    self.assertLessEqual(box['y']+box['height'],room['y']+room['height'])
                    before=prop.get_attribute('style');self.step(.3)
                    self.assertEqual(prop.get_attribute('style'),before)
                    self.assertEqual(prop.evaluate('e=>getComputedStyle(e).pointerEvents'),'none')
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),w)
                    if w==390 and not flip:
                        self.page.screenshot(path=f'/tmp/pet-prop-{kind}.png')
                    self.step(3)

    def expose_test_state(self):
        # Instrument the real module only in this isolated browser context.
        source = (pet.ROOT / 'pet/pet.js').read_text()
        self.page.route('**/pet/pet.js?*', lambda route: route.fulfill(
            content_type='text/javascript', body=source + '\nwindow.__careIdle=()=>!saving&&!refreshing;window.__petTest={get model(){return model},get settings(){return settings},layout,setCare:next=>{care={...care,...next};record.pets[selectedId]={...record.pets[selectedId],...next};record.coins=care.coins}};'))
        self.page.reload()
        self.page.wait_for_function('window.__petTest && !document.querySelector("#stroke").disabled', polling=50)
        self.step(.01)

    def test_one_screen_details_max_and_commit_recheck(self):
        self.expose_test_state()
        self.page.evaluate('window.__wall=Date.now();Date.now=()=>__wall')
        for kind, count in [('food',3),('toy',2)]:
            self.shop(kind)
            self.assertEqual(self.page.locator('#items section').count(),count)
            self.assertEqual(self.page.locator('#shop-coins').inner_text(),'120枚')
            for section in self.page.locator('#items section').all():
                text=section.inner_text()
                self.assertEqual(text.count('枚'),1)
                for label in ['満腹度','ごきげん度','なかよし','Pt']:
                    self.assertNotIn(label,text)
                self.assertTrue(section.locator('button').is_visible())
            self.page.locator('#shop-cancel').click()
        self.page.evaluate('__petTest.setCare({points:900,fullness:100,mood:100,updatedAt:__wall})')
        self.shop()
        self.assertTrue(all(b.is_disabled() for b in self.page.locator('#items button').all()))
        self.assertIn('MAX',self.page.locator('.item-reason').first.inner_text())
        self.page.locator('#shop-cancel').click()
        self.page.evaluate('__petTest.setCare({points:0,fullness:70,mood:70})')
        self.shop()
        self.assertFalse(self.buy().is_disabled())
        # Change balance after rendering; the commit must still reject the click.
        self.page.evaluate('''async ()=>{const db=await new Promise(r=>{const q=indexedDB.open('history-master-pet-trial-v1',3);q.onsuccess=()=>r(q.result)});await new Promise(r=>{const tx=db.transaction('trial','readwrite'),s=tx.objectStore('trial'),q=s.get('state');q.onsuccess=()=>s.put({...q.result,coins:0},'state');tx.oncomplete=r});db.close()}''')
        self.purchase_item()
        self.assertIn('足りません',self.page.locator('#shop-message').inner_text())
        self.assertTrue(self.page.locator('#item-prop').is_hidden())
        self.assertEqual(self.points(),'0 / 40 Pt')

    def test_food_floor_at_depth_edges_and_rotation(self):
        self.fund()
        self.expose_test_state()
        for w,h in [(390,844),(844,390),(820,1180),(1180,820)]:
            self.page.set_viewport_size({'width':w,'height':h})
            for depth,flip in [(0,False),(1,True)]:
                for index in range(3):
                    self.page.evaluate("async ()=>{const {transact}=await import('./storage.js?v="+pet.APP_VERSION[1:]+"');await transact('reset');await transact('adopt-free','shiba');await transact('grant')}")
                    self.page.evaluate('''({depth,flip})=>{
                      const t=__petTest;t.model.depth=depth;t.model.direction=1;
                      t.model.resume();t.model.scheduleJump();
                      t.settings.flip=flip;t.model.x=flip?0:1;
                      t.setCare({coins:1000});t.layout();
                    }''',{'depth':depth,'flip':flip})
                    self.shop('food',index);self.purchase_item()
                    prop=self.page.locator('#item-prop')
                    self.assertEqual(prop.locator('svg').count(),1)
                    self.assertEqual(prop.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                    for seconds in [.0,.3]:
                        self.step(seconds)
                        box=prop.bounding_box();shadow=self.page.locator('#shadow').bounding_box()
                        room=self.page.locator('#room').bounding_box()
                        # WebKit rounds fractional CSS transforms differently (under 1/4 CSS px).
                        self.assertAlmostEqual(box['y']+box['height'],shadow['y']+shadow['height']/2,delta=.25)
                        self.assertGreaterEqual(box['x'],room['x'])
                        self.assertLessEqual(box['x']+box['width'],room['x']+room['width'])
                        petbox=self.page.locator('#pet').bounding_box()
                        # Food's top remains below the eating mouth's measured y=307.
                        self.assertGreater(box['y'],petbox['y']+petbox['height']*307/512-3)
                    self.step(3)
                    self.assertTrue(prop.is_hidden())

    def test_toys_exact_duration_lock_and_happy_preview(self):
        self.fund()
        for index in [0,1]:
            self.shop('toy',index);self.purchase_item(double=True)
            coins=self.page.locator('#coins').inner_text();points=self.points()
            self.assertEqual(self.page.locator('#sprite').get_attribute('data-frame'),'happy')
            self.step(.65)
            self.assertEqual(self.page.locator('#sprite').get_attribute('data-frame'),'idle')
            self.step(2.34)
            self.assertTrue(self.page.locator('#item-prop').is_visible())
            self.assertTrue(self.page.locator('#toy').is_disabled())
            self.page.locator('#pet').dispatch_event('click',{'detail':0})
            self.page.locator('#food').evaluate('e=>e.click()')
            self.assertFalse(self.page.locator('#shop').evaluate('e=>e.open'))
            self.assertEqual(self.points(),points)
            self.assertEqual(self.page.locator('#coins').inner_text(),coins)
            self.step(.01)
            self.assertTrue(self.page.locator('#item-prop').is_hidden())
            self.assertFalse(self.page.locator('#toy').is_disabled())
        self.page.select_option('#mode','happy',force=True)
        self.step(.64)
        self.assertEqual(self.page.locator('#sprite').get_attribute('data-frame'),'happy')
        self.step(.01)
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'idle')
