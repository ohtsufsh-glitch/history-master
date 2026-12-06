"""Care UI integration; reuse the pet suite's controlled rAF and isolated server."""
import unittest
import pet_phase1_test as pet

class CareBrowserTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp = pet.PetBrowserTest.setUp
    tearDown = pet.PetBrowserTest.tearDown
    step = pet.PetBrowserTest.step

    def points(self):
        return self.page.locator('#points').inner_text()

    def shop(self, kind='food', index=0):
        self.page.locator('#'+kind).evaluate('e=>e.click()')
        self.page.locator('#items button').nth(index).click()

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
        self.assertTrue(self.page.locator('#food').is_disabled())
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')

    def test_purchase_cancel_double_lock_and_return(self):
        self.shop();self.page.locator('#shop-cancel').click()
        self.assertEqual(self.points(),'0 / 40 Pt')
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.shop()
        self.assertIn('満腹度 +30',self.page.locator('#item-effect').inner_text())
        self.page.locator('#buy').evaluate('e=>{e.click();e.click()}')
        self.assertEqual(self.page.locator('#coins').inner_text(),'115枚')
        self.assertEqual(self.points(),'3 / 40 Pt')
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'eat')
        self.assertTrue(self.page.locator('#mode').is_disabled())
        self.page.locator('#pet').dispatch_event('click',{'detail':0})
        self.page.locator('#food').evaluate('e=>e.click()')
        self.assertFalse(self.page.locator('#shop').evaluate('e=>e.open'))
        self.assertEqual(self.points(),'3 / 40 Pt')
        self.step(.3);self.assertEqual(self.page.locator('#sprite').get_attribute('data-frame'),'eat_2')
        self.step(3);self.assertFalse(self.page.locator('#mode').is_disabled())
        self.shop('toy');self.page.locator('#buy').click()
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'happy')
        self.assertEqual(self.page.locator('#coins').inner_text(),'110枚')
        self.step(1);self.assertFalse(self.page.locator('#toy').is_disabled())

    def test_reset_lifecycle_and_reload(self):
        self.shop();self.page.locator('#buy').click();self.step(4)
        self.page.locator('#reset').evaluate('e=>e.click()')
        self.assertEqual(self.page.locator('#coins').inner_text(),'115枚')
        self.page.once('dialog',lambda d:d.dismiss())
        self.page.locator('#care-reset').click();self.assertEqual(self.points(),'3 / 40 Pt')
        self.page.once('dialog',lambda d:d.accept())
        self.page.locator('#care-reset').click();self.assertEqual(self.points(),'0 / 40 Pt')
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall; __wall+=3600000; window.dispatchEvent(new Event("pageshow"));window.dispatchEvent(new Event("pageshow"))')
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.page.reload();self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=50)
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'70')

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
        for i in range(24):
            self.shop('toy'); self.page.locator('#buy').evaluate('e=>e.click()'); self.step(1)
            if i==7:
                self.assertIn('Lv.2になったよ',self.page.locator('#growth').inner_text())
                self.assertEqual(self.page.locator('#level').inner_text(),'Lv.2')
                self.assertEqual(self.points(),'0 / 55 Pt')
                self.assertEqual(self.page.locator('#friendship').evaluate('e=>e.value'),0)
            if i in [8,19]:
                total,needed = (5,55) if i == 8 else (5,70)
                self.assertEqual(self.points(),f'{total} / {needed} Pt')
                self.assertAlmostEqual(self.page.locator('#friendship').evaluate('e=>e.value'),total/needed)
        self.assertEqual(self.page.locator('#coins').inner_text(),'0枚')
        before=self.points(); self.shop('toy');self.page.locator('#buy').click()
        self.assertIn('足りません',self.page.locator('#shop-message').inner_text())
        self.assertEqual(self.points(),before)
        self.assertEqual(self.page.locator('#coins').inner_text(),'0枚')
        self.page.locator('#shop-cancel').click()
        self.page.emulate_media(reduced_motion='no-preference')
        for _ in range(500):
            self.step(.1)
            if self.page.locator('#room').get_attribute('data-state') == 'jump':
                break
        self.assertEqual(self.page.locator('#room').get_attribute('data-state'),'jump')
        self.page.locator('#food').evaluate('e=>e.click()')
        self.assertFalse(self.page.locator('#shop').evaluate('e=>e.open'))

    def test_level_progress_and_max_from_cumulative_care(self):
        self.page.evaluate('window.__wall=Date.now(); Date.now=()=>__wall')
        previous = 0
        for total, label, value, level in [(40,'0 / 55 Pt',0,2), (45,'5 / 55 Pt',5/55,2),
                                           (95,'0 / 70 Pt',0,3), (100,'5 / 70 Pt',5/70,3),
                                           (900,'MAX',1,10)]:
            self.page.evaluate("""count=>{for(let i=0;i<count;i++){
              __wall+=86400000; document.querySelector('#stroke').click();
            }}""", (total-previous)//5)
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
