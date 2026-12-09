"""Final UI review: real care load/save errors in both supported gift pages."""
import unittest
from playwright.sync_api import expect
import pet_formal_test as formal
from pet_phase1_test import APP_VERSION


class GiftUIReviewTest(unittest.TestCase):
    setUpClass = classmethod(formal.FormalPetTest.setUpClass.__func__)
    tearDownClass = classmethod(formal.FormalPetTest.tearDownClass.__func__)
    setUp = formal.FormalPetTest.setUp
    tearDown = formal.FormalPetTest.tearDown
    ready = formal.FormalPetTest.ready
    install = formal.FormalPetTest.install

    def start(self, mode, read_failure=False):
        if mode == 'formal':
            self.install()
            self.page.evaluate("""async fail=>{
              await petOp('adopt-free','shiba');window.uiFailRead=fail;
              const connect=window.connectFormalPet;
              window.connectFormalPet=w=>{const b=connect(w);return Object.freeze({...b,
                transact(...args){if(window.uiFailRead&&args[0]==='load')return Promise.reject(Error('synthetic read failure'));return b.transact(...args);}
              });};await navigate('pet');
            }""", read_failure)
            self.ui = self.page.frame_locator('iframe')
            self.realm = self.page
        else:
            self.page.goto(self.url.replace('/index.html','/pet/gift-trial.html'))
            self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
            self.page.evaluate("""async version=>{
              const s=await import('/pet/gift-storage.js?v='+version);await s.careTransact('adopt-free','shiba');
              const get=IDBObjectStore.prototype.get;
              IDBObjectStore.prototype.get=function(...args){const q=get.apply(this,args);
                if(window.uiFailRead&&this.name==='meta')queueMicrotask(()=>this.transaction.abort());return q;};
            }""", APP_VERSION[1:])
            self.page.evaluate("fail=>{window.uiFailRead=fail;window.dispatchEvent(new Event('pageshow'));}",read_failure)
            self.ui = self.page
            self.realm = self.page
        if read_failure:
            expect(self.ui.locator('#save-status')).to_contain_text('保存できません')
        else:
            expect(self.ui.locator('#pet-name')).to_contain_text('しば犬')
            expect(self.ui.locator('#food')).to_be_enabled()
        self.realm.evaluate("""()=>{
          const put=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(...args){
            if(window.uiFailWrite&&['meta','petStates'].includes(this.name))throw Error('synthetic save failure');
            return put.apply(this,args);};
        }""")

    def test_formal_initial_loading_and_book_labels(self):
        self.loading_and_book('formal')

    def test_trial_initial_loading_and_book_labels(self):
        self.loading_and_book('trial')

    def loading_and_book(self, mode):
        held=[]
        self.page.route('**/pet/pet.js*',lambda route:held.append(route))
        with self.page.expect_request('**/pet/pet.js*'):
            if mode=='formal':
                self.install()
                self.page.evaluate("async()=>{await petOp('adopt-free','shiba');await navigate('pet');}")
                ui=self.page.frame_locator('iframe')
            else:
                self.page.goto(self.url.replace('/index.html','/pet/gift-trial.html'),wait_until='commit')
                ui=self.page
        expect(ui.locator('#save-status')).to_contain_text('読み込んでいます')
        for id in ['save-retry','shop-save-retry']:
            expect(ui.locator('#'+id)).to_have_attribute('hidden','')
            expect(ui.locator('#'+id)).to_be_hidden()
        self.assertEqual(len(held),1)
        held[0].continue_()
        self.page.unroute('**/pet/pet.js*')
        expect(ui.locator('#save-status')).not_to_contain_text('読み込んでいます')
        expect(ui.locator('#save-retry')).to_be_hidden()
        ui.locator('#gift-book').click()
        cards=ui.locator('#gift-content .gift-card')
        expect(cards).to_have_count(25)
        self.assertEqual(cards.locator('p').filter(has_text='未獲得').count(),25)
        text=ui.locator('#gift-content').inner_text()
        self.assertNotIn('？ 未獲得',text)
        self.assertNotIn('みんなが見つけられるよ',text)
        for name in ['しば犬限定','なまけもの限定','くま限定']:
            self.assertIn(name,text)
        self.assertEqual(cards.locator('.gift-stars, .gift-ur').count(),25)

    def test_formal_read_error_recovery(self): self.read_error('formal')
    def test_trial_read_error_recovery(self): self.read_error('trial')

    def read_error(self,mode):
        self.start(mode,True)
        retry=self.ui.locator('#save-retry')
        expect(retry).to_be_visible()
        self.failed_retry(retry)
        retry.focus()
        self.realm.evaluate('window.uiFailRead=false')
        retry.press('Enter')
        expect(retry).to_be_hidden()
        expect(self.ui.locator('#shop-save-retry')).to_be_hidden()
        expect(self.ui.locator('#food')).to_be_enabled()
        expect(self.ui.locator('#food')).to_be_focused()

    def test_formal_purchase_error_modal_recovery(self): self.purchase_error('formal')
    def test_trial_purchase_error_modal_recovery(self): self.purchase_error('trial')

    def purchase_error(self,mode):
        self.start(mode)
        coins=self.ui.locator('#coins').inner_text()
        self.ui.locator('#food').click()
        expect(self.ui.locator('#shop-save-retry')).to_be_hidden()
        self.realm.evaluate('window.uiFailWrite=true')
        self.ui.locator('[data-item="meal"]').click()
        expect(self.ui.locator('#shop-message')).to_contain_text('保存できません')
        retry=self.ui.locator('#shop-save-retry')
        expect(retry).to_be_visible()
        expect(self.ui.locator('#save-retry')).to_be_visible()
        self.assertEqual(self.ui.locator('#coins').inner_text(),coins)
        self.failed_retry(retry)
        retry.focus()
        self.realm.evaluate('window.uiFailWrite=false')
        retry.press('Enter')
        expect(retry).to_be_hidden()
        expect(self.ui.locator('#save-retry')).to_be_hidden()
        expect(self.ui.locator('#shop-message')).to_have_text('')
        expect(self.ui.locator('#shop')).to_be_visible()
        expect(self.ui.locator('#shop-cancel')).to_be_focused()
        self.assertEqual(self.ui.locator('#coins').inner_text(),coins)
        expect(self.ui.locator('[data-item="meal"]')).to_be_enabled()
        self.ui.locator('[data-item="meal"]').click()
        expect(self.ui.locator('#shop')).to_be_hidden()
        self.assertEqual(self.ui.locator('#coins').inner_text(),str(int(coins.removesuffix('枚'))-50)+'枚')
        expect(self.ui.locator('#save-retry')).to_be_hidden()

    def failed_retry(self,retry):
        # Wait for this retry's completed failure before releasing the fault.
        # Visibility alone is already true from the preceding failed operation.
        status=self.ui.locator('#save-status')
        status.evaluate("""e=>{
          e.dataset.reviewChanges='0';
          const observer=new MutationObserver(()=>{e.dataset.reviewChanges='1';observer.disconnect();});
          observer.observe(e,{childList:true});
        }""")
        retry.click()
        expect(status).to_have_attribute('data-review-changes','1')
        expect(status).to_contain_text('保存できません')
        expect(retry).to_be_visible()

    def test_legacy_trial_keeps_its_recovery_control(self):
        self.page.goto(self.url.replace('/index.html','/pet/'))
        expect(self.page.locator('#save-status')).to_contain_text('保存されます')
        expect(self.page.locator('#save-retry')).to_be_visible()
        expect(self.page.locator('#shop-save-retry')).to_have_count(0)


if __name__ == '__main__': unittest.main()
