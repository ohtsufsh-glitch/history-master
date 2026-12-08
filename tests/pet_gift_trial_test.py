"""Gift trial: real IndexedDB, separate tabs, durable receipts and UI."""
import unittest
import pet_phase1_test as pet

class GiftTrialTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    def setUp(self):
        self.context=self.browser.new_context(viewport={'width':390,'height':844})
        self.page=self.context.new_page()
        self.page.goto(self.url+'/pet/gift-trial.html')
        self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
    def tearDown(self): self.context.close()
    def js(self,code,args=None,page=None):
        return (page or self.page).evaluate("async arg=>{const s=await import('/pet/gift-storage.js?v="+pet.APP_VERSION[1:]+"');"+code+"}",args)
    def seed(self): self.js("await s.careTransact('adopt-free','shiba');")
    def test_atomic_open_races_receipt_reload_snapshot(self):
        self.seed()
        r=self.js("return s.force('shiba',['gift_macaron','gift_macaron','gift_crown']);")
        ids=self.js('return s.snapshot();')['ids']
        self.js("await s.force('shiba',['gift_candy']);")
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html')
        result=self.js("return Promise.all([s.openGifts(arg), (await import('/pet/gift-storage.js?other')).openGifts(arg)]);",ids)
        self.assertEqual(sum(len(x['result']['groups']) if x['result'] else 0 for x in result),2)
        m=self.js('return s.load();')['meta'];self.assertEqual(m['unopened'],1);self.assertEqual(m['counts']['gift_macaron']['count'],2)
        self.page.reload();self.page.locator('#gift-inbox').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.assertIn('NEW',self.page.locator('#gift-content').inner_text())
        self.assertEqual(len(self.js('return s.pending();')['rows']),1)
        self.page.locator('#gift-close').click();self.assertEqual(self.js('return s.pending();')['rows'],[])
    def test_failure_rollback_retry_and_epoch(self):
        self.seed();self.js("await s.force('shiba',['gift_macaron']);")
        ids=self.js('return s.snapshot();')['ids']
        self.assertTrue(self.js("s.injectFailure(true);try{await s.openGifts(arg)}catch{return true}finally{s.injectFailure(false)}",ids))
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],1)
        self.assertIsNotNone(self.js('return s.openGifts(arg);',ids)['result'])
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html');self.js('return s.load();',page=other)
        self.js('return s.reset();')
        self.assertTrue(self.js('try{await s.load()}catch{return true}',page=other))
    def test_unopened_hidden_and_independent_databases(self):
        self.seed();self.js("await s.force('shiba',['gift_crown']);")
        self.page.locator('#gift-inbox').click()
        text=self.page.locator('#gift-dialog').inner_text()
        self.assertNotIn('きらめく王冠',text)
        self.assertNotIn('きらめく王冠',self.page.locator('#gift-dialog').get_attribute('aria-label') or '')
        self.assertEqual(self.page.evaluate('async()=> (await indexedDB.databases()).map(d=>d.name)'),['history-master-pet-gifts-trial-v1'])
    def test_book_first_discovery_stats_completion_once(self):
        self.seed()
        self.js("await s.careTransact('grant');await s.careTransact('grant');await s.careTransact('adopt','sloth');await s.careTransact('adopt','bear');")
        # Intentionally open the later discovery first; public earliest statistics must move back.
        self.js("await s.transaction((m,{finds,save})=>{s.addFind(m,finds,{giftId:'gift_macaron',petId:'shiba',at:100});s.addFind(m,finds,{giftId:'gift_macaron',petId:'bear',at:200});save();});")
        rows=self.js('return s.inbox();')['rows'];rows.sort(key=lambda f:f['at'])
        self.js('return s.openGifts([arg]);',rows[1]['id'])
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_macaron']['firstPet'],'bear')
        self.js('return s.openGifts([arg]);',rows[0]['id'])
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_macaron']['firstAt'],100)
        self.page.locator('#gift-book').click();self.page.locator('#gift-content .gift-card').first.wait_for();self.assertEqual(self.page.locator('#gift-content .gift-card').count(),25)
        self.assertNotIn('キャンディ',self.page.locator('#gift-content').inner_text())
        self.page.get_by_role('button',name='マカロン',exact=True).click()
        self.assertIn('しば犬：1回',self.page.locator('#gift-content').inner_text());self.assertIn('くま：1回',self.page.locator('#gift-content').inner_text())
        self.page.locator('#gift-close').click()
        result=self.js("const {GIFTS}=await import('/pet/gift-config.js?v="+pet.APP_VERSION[1:]+"');for(const g of GIFTS)await s.force(g.exclusive||'shiba',[g.id]);return s.openGifts((await s.snapshot()).ids);")
        self.assertTrue(result['result']['complete']);self.assertEqual(len(result['meta']['counts']),25)
        self.js("await s.force('shiba',['gift_macaron']);")
        self.assertFalse(self.js('return s.openGifts((await s.snapshot()).ids);')['result']['complete'])
