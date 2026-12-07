"""Safari follow-up: interaction CSS and local atomic adoption feedback in both engines."""
import unittest
import pet_phase1_test as pet
import pet_phase4b_test as phase4b

class SafariPurchaseTest(unittest.TestCase):
    setUpClass=classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass=classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp=phase4b.Phase4BTest.setUp
    tearDown=phase4b.Phase4BTest.tearDown
    settle=phase4b.Phase4BTest.settle
    step=phase4b.Phase4BTest.step
    record=phase4b.Phase4BTest.record
    put=phase4b.Phase4BTest.put
    reload=phase4b.Phase4BTest.reload
    call=phase4b.Phase4BTest.call
    three=phase4b.Phase4BTest.three
    expose=phase4b.Phase4BTest.expose

    def balance(self,n):
        r=self.record();r['coins']=n;self.put(r);self.reload()

    def test_balances_free_grant_and_purchase(self):
        for coins in [0,999,1000,1001]:
            self.balance(coins)
            b=self.page.locator('[data-adopt="sloth"]')
            self.assertEqual(b.is_disabled(),coins<1000)
            self.assertEqual(self.page.locator('#adoption-reason-sloth').inner_text(),f'コインが足りません（あと{1000-coins}枚）' if coins<1000 else '')
        before=self.record()
        self.page.once('dialog',lambda d:d.dismiss());b.click();self.settle()
        self.assertEqual(self.record(),before)
        self.page.once('dialog',lambda d:d.accept());b.click();self.settle()
        self.assertEqual(self.record()['coins'],1)
        self.assertIn('お迎えしました',self.page.locator('#adoption-message').inner_text())
        self.balance(0)
        self.page.locator('#grant-coins').evaluate('e=>e.click()');self.settle()
        self.assertFalse(self.page.locator('[data-adopt="bear"]').is_disabled())
        self.call('reset');self.balance(0)
        self.assertFalse(self.page.locator('[data-adopt="bear"]').is_disabled())
        self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="bear"]').click();self.settle()
        self.assertEqual(self.record()['coins'],0);self.assertIn('bear',self.record()['pets'])

    def test_adoption_races_and_storage_failure_are_local(self):
        self.balance(2000)
        source=(pet.ROOT/'pet/storage.js').read_text().replace('export async function transact(', 'async function actualTransact(')
        source+='''\nexport async function transact(...a){if(a[0]==='adopt'){await new Promise(r=>window.__release=r)}return actualTransact(...a)}'''
        self.page.route('**/pet/storage.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source));self.reload()
        for mode,expected in [('short','あと380枚'),('duplicate','すでに'),('reset','所有状態')]:
            self.call('reset');self.call('adopt-free','shiba');self.balance(2000)
            self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="sloth"]').click()
            self.page.wait_for_function('!!window.__release')
            r=self.record()
            if mode=='short':r['coins']=620
            elif mode=='duplicate':r['pets']['sloth']=dict(r['pets']['shiba'],petId='sloth')
            else:r.update(pets={},selectedPetId=None,coins=120)
            self.put(r);before=self.record()
            self.page.evaluate('__release();window.__release=null');self.settle()
            after=self.record();self.assertEqual(after['coins'],before['coins']);self.assertEqual(set(after['pets']),set(before['pets']))
            self.assertIn(expected,self.page.locator('#adoption-message').inner_text())
        self.page.unroute('**/pet/storage.js?*');self.call('adopt-free','shiba');self.balance(2000)
        self.page.evaluate("()=>{window.__put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(){throw Error('disk full')}}")
        before=self.record();self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="sloth"]').click();self.settle()
        self.assertIn('保存できません',self.page.locator('#adoption-message').inner_text())
        self.assertEqual(self.record(),before)
        self.page.evaluate('()=>{IDBObjectStore.prototype.put=__put}')

    def test_three_species_mouse_touch_keyboard_and_opacity(self):
        self.three();self.expose()
        for id in ['shiba','sloth','bear']:
            # Use the actual resident node (the first resident keeps its legacy ID).
            self.page.evaluate("id=>{const e=__residents.get(id);e.settings.mode='still';e.model.setMode();__step(.01)}",id)
            node=self.page.locator(f'#{self.page.evaluate("id=>__residents.get(id).pet.id",id)}')
            def transparent():
                css=node.evaluate("e=>{const s=getComputedStyle(e);return [s.backgroundColor,s.borderTopWidth,s.boxShadow,s.opacity]}")
                self.assertEqual(css,['rgba(0, 0, 0, 0)','0px','none','1'])
            transparent();node.hover(force=True);transparent()
            self.page.mouse.down();transparent();self.page.mouse.up();self.settle();transparent()
            node.tap(force=True);self.settle();transparent()
            # Synthetic touch pointers exercise held/moving/released states in both engines.
            for event,x in [('pointerdown',20),('pointermove',30),('pointermove',45),('pointerup',45)]:
                node.dispatch_event(event,dict(pointerId=8,pointerType='touch',clientX=x,clientY=30,buttons=0 if event=='pointerup' else 1));self.step(.1);self.settle();transparent()
            self.page.keyboard.press('Tab');node.focus()
            self.assertEqual(node.evaluate('e=>getComputedStyle(e).outlineWidth'),'3px')
            for key in ['Enter','Space']:
                node.press(key);self.settle();transparent()
            self.page.evaluate("id=>{__residents.get(id).pet.disabled=true}",id);transparent()
        general=self.page.locator('#food');general.hover(force=True)
        # Touch emulation can apply the subsequent mouse hover on the next browser update.
        self.page.wait_for_function("getComputedStyle(document.querySelector('#food')).backgroundColor==='rgb(243, 234, 216)'")
        self.assertEqual(general.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 234, 216)')

    def test_narrow_portrait_landscape_reason_layout(self):
        self.balance(620)
        for w,h in [(320,900),(390,844),(844,390),(1180,820)]:
            self.page.set_viewport_size(dict(width=w,height=h))
            reason=self.page.locator('#adoption-reason-sloth');box=reason.bounding_box()
            self.assertIn('あと380枚',reason.inner_text());self.assertGreater(box['height'],0)
            self.assertGreaterEqual(box['x'],0);self.assertLessEqual(box['x']+box['width'],w)
