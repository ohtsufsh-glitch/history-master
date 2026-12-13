"""Issue #207: synthetic DBs, real formal entry and independent gift trial UI."""
import json
import copy
import subprocess
import unittest
from pathlib import Path
from playwright.sync_api import expect
import pet_gift_formal_test as formal
from pet_phase1_test import APP_VERSION

ROOT = Path(__file__).resolve().parents[1]
BASE = 'd4e601077cef228d4fabee597f4b7a51ec494f2d'
OUT = Path('/tmp/pet207')


class ReceiptCases:
    setUpClass = classmethod(formal.FormalGiftTest.setUpClass.__func__)
    tearDownClass = classmethod(formal.FormalGiftTest.tearDownClass.__func__)
    setUp = formal.FormalGiftTest.setUp
    tearDown = formal.FormalGiftTest.tearDown
    ready = formal.FormalGiftTest.ready
    install = formal.FormalGiftTest.install

    def start(self, baseline=False):
        source = subprocess.check_output(['git', 'show', BASE+':pet/gift-ui.js'], cwd=ROOT, text=True) if baseline else (ROOT/'pet/gift-ui.js').read_text()
        hook = """window.__receiptProbe=()=>({locked,resultId,resultDisplayed,closeRequested});
        window.__receiptClose=close;window.__receiptRetry=()=>retryAction?.fn;
        window.__receiptCalls=[];const originalStore=store;
        store={...store};for(const method of ['openGifts','acknowledge']){
          store[method]=async (...args)=>{
            __receiptCalls.push({method,args});
            if(window.__receiptHold===method)await new Promise(resolve=>window.__receiptRelease=resolve);
            if(window.__receiptFail===method)throw Error('synthetic '+method+' failure');
            const result=await originalStore[method](...args);
            if(window.__receiptHoldAfter===method)await new Promise(resolve=>window.__receiptRelease=resolve);
            return result;
          };
        }
        """
        source = source.replace('function clearError(){', hook+'function clearError(){')
        source = source.replace('resultDisplayed=true;', 'resultDisplayed=true;if(window.__receiptLateClose){window.__receiptLateClose=false;void close();}')
        self.page.route('**/pet/gift-ui.js*', lambda r:r.fulfill(status=200,content_type='text/javascript',body=source))
        if baseline:
            html=subprocess.check_output(['git','show',BASE+':pet/formal.html'],cwd=ROOT,text=True)
            self.page.route('**/pet/formal.html*',lambda r:r.fulfill(status=200,content_type='text/html',body=html))
        if self.mode == 'formal':
            formal.FormalGiftTest.start(self)
            self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        else:
            self.page.goto(self.url.replace('/index.html','/pet/gift-trial.html'))
            self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
            self.f=self.page
            self.op('careTransact', ['adopt-free','shiba'])
            self.f.evaluate("window.dispatchEvent(new Event('pageshow'))")
        self.f.wait_for_function('window.__receiptProbe')
        self.page.emulate_media(reduced_motion='reduce')

    def op(self, method, args=None, page=None):
        page=page or self.page
        if self.mode=='formal':
            actions={'openGifts':'open','acknowledge':'ack','load':'load','pending':'pending','snapshot':'snapshot','heartbeat':'heartbeat'}
            return page.evaluate('([method,args])=>gift(method,args)',[actions[method],args])
        return page.evaluate("async ([method,args,version])=>{const s=await import('/pet/gift-storage.js?v='+version);return s[method](...(method==='careTransact'?args:[args]));}",[method,args,APP_VERSION[1:]])

    def seed(self, gifts=('gift_macaron',)):
        if self.mode=='formal':
            self.page.evaluate("""async gifts=>{await runnerTransaction(['petStates','petGiftStates','petGiftDiscoveries'],(tx,d)=>{
              const p=d.petStates.find(p=>p.profile==='student'),now=Date.now();
              const m=giftContract.initial(p.profile,p.epoch,now);m.unopened=gifts.length;m.seen=[...new Set(gifts)];
              m.days[Math.floor((now+32400000)/86400000)]={active:gifts.length,inactive:0};
              for(const giftId of gifts)tx.objectStore('petGiftDiscoveries').add({id:crypto.randomUUID(),profile:p.profile,giftId,petId:'shiba',level:1,at:now,mode:'active',opened:0});
              tx.objectStore('petGiftStates').put(m);});}""",list(gifts))
        else:
            self.page.evaluate("async ([gifts,v])=>{const s=await import('/pet/gift-storage.js?v='+v);await s.force('shiba',gifts);}",[list(gifts),APP_VERSION[1:]])
        self.f.evaluate("window.dispatchEvent(new Event('pageshow'))")

    def pending(self): return self.op('pending')['rows']
    def idle(self): self.f.wait_for_function('!__receiptProbe().locked')
    def inbox(self):
        self.f.locator('#gift-inbox').click()
        self.idle()
    def opened(self):
        expect(self.f.locator('#gift-content .gift-card h3').first).to_be_visible()
        self.f.wait_for_function('__receiptProbe().resultDisplayed&&!__receiptProbe().locked')
    def close(self):
        self.f.locator('#gift-close').click()
        expect(self.f.locator('#gift-dialog')).to_be_hidden()
        self.idle()
    def snapshot(self):
        if self.mode=='formal':
            return self.page.evaluate("""async()=>{const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});
              for(const m of d.petGiftStates){delete m.high;delete m.lease;}return d;}""")
        return self.page.evaluate("""async()=>{const db=await new Promise(r=>{const q=indexedDB.open('history-master-pet-gifts-trial-v1');q.onsuccess=()=>r(q.result)});
          try{return await new Promise(r=>{const tx=db.transaction(['meta','finds','results']);const out={};for(const n of ['meta','finds','results']){const q=tx.objectStore(n).getAll();q.onsuccess=()=>out[n]=q.result;}tx.oncomplete=()=>{delete out.meta[0].high;delete out.meta[0].lease;r(out)}})}finally{db.close()}}""")
    def evidence(self,name,**extra):
        OUT.mkdir(exist_ok=True)
        data={'mode':self.mode,'browser':self.browser.browser_type.name,'title':self.f.locator('#gift-title').inner_text(),
              'text':self.f.locator('#gift-content').inner_text(),'pending':self.pending(),
              'style':self.f.locator('#gift-title').evaluate("e=>({focused:document.activeElement===e,outline:getComputedStyle(e).outline,outlineStyle:getComputedStyle(e).outlineStyle})"),**extra}
        stem=f'{self.mode}-{name}-{self.browser.browser_type.name}'
        (OUT/(stem+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))
        self.page.screenshot(path=str(OUT/(stem+'.png')))
        print('Gift receipt '+stem+': '+json.dumps({'title':data['title'],'style':data['style']},ensure_ascii=False))
        return data

    def same_after_care_load(self,before,after):
        # Re-entry/load advances hunger/mood by wall time. All other fields,
        # including ownership, points, coins, receipts and histories stay exact.
        expected=copy.deepcopy(before)
        old=[p['pets'] for p in expected['petStates']] if self.mode=='formal' else [expected['meta'][0]['care']['pets']]
        new=[p['pets'] for p in after['petStates']] if self.mode=='formal' else [after['meta'][0]['care']['pets']]
        self.assertEqual(len(old),len(new))
        for a,b in zip(old,new):
            self.assertEqual(a.keys(),b.keys())
            for id in a:
                self.assertGreaterEqual(b[id]['updatedAt'],a[id]['updatedAt'])
                for key in ['fullness','mood']:
                    self.assertGreaterEqual(b[id][key],0);self.assertLessEqual(b[id][key],a[id][key])
                for key in ['fullness','mood','updatedAt']:a[id][key]=b[id][key]
        self.assertEqual(after,expected)

    def test_baseline_normal_ack_and_unseen_recovery(self):
        self.start(baseline=True);self.seed(('gift_macaron','gift_candy'))
        self.inbox();self.evidence('before-inbox',baseline=BASE)
        self.f.get_by_role('button',name='開ける',exact=True).first.click();self.opened()
        self.evidence('before-new',baseline=BASE)
        self.assertEqual(len(self.pending()),1)
        self.close();self.assertEqual(self.pending(),[])

        self.inbox();expect(self.f.locator('#gift-title')).to_have_text('未開封のプレゼント')
        self.page.emulate_media(reduced_motion='no-preference')
        self.f.get_by_role('button',name='開ける',exact=True).click();self.f.locator('.gift-shake').wait_for()
        self.close();saved=self.pending();self.assertEqual(len(saved),1)
        before=self.snapshot();self.inbox();self.opened()
        self.assertEqual(self.pending(),saved);self.assertEqual(self.snapshot(),before)
        data=self.evidence('before-recovery',baseline=BASE)
        self.assertEqual(data['title'],'プレゼントを開けたよ！')
        self.assertIn('1個ゲット！',data['text'])
        self.close();self.assertEqual(self.pending(),[])
        self.f.locator('#gift-book').click();self.idle();self.evidence('before-book',baseline=BASE)
        self.f.get_by_role('button',name='マカロン',exact=True).click();self.evidence('before-detail',baseline=BASE)

    def assert_recovery(self,receipt):
        self.opened()
        expect(self.f.locator('#gift-title')).to_have_text('前回の開封結果')
        expect(self.f.locator('.gift-result-total')).to_have_text(str(sum(g['count'] for g in receipt['groups']))+'個獲得済み')
        expect(self.f.locator('#gift-content')).to_contain_text('前回の結果を表示しています')
        expect(self.f.locator('#gift-content')).to_contain_text('開けた日時：')
        self.assertEqual(self.f.locator('.gift-shake').count(),0)
        self.assertEqual(self.f.evaluate('__receiptProbe().resultId'),receipt['id'])
        self.assertCountEqual(self.f.locator('.gift-count-badge').all_text_contents(),['×'+str(g['count']) for g in receipt['groups']])
        self.assertCountEqual(self.f.locator('.gift-card p').filter(has_text='累積所持').all_text_contents(),['累積所持 '+str(g['total'])+'個' for g in receipt['groups']])

    def test_single_mixed_ack_reopens_remaining_then_empty(self):
        self.start();self.seed(('gift_macaron','gift_candy','gift_donut','gift_cupcake'))
        self.inbox();self.f.get_by_role('button',name='開ける',exact=True).first.click();self.opened()
        expect(self.f.locator('#gift-title')).to_have_text('プレゼントを開けたよ！')
        expect(self.f.locator('.gift-result-total')).to_have_text('1個ゲット！')
        self.close();self.assertEqual(self.pending(),[])
        self.inbox();expect(self.f.locator('#gift-title')).to_have_text('未開封のプレゼント')
        expect(self.f.get_by_role('button',name='まとめて開ける（3個）')).to_be_visible()
        self.f.get_by_role('button',name='まとめて開ける').click();self.opened()
        receipt=self.pending()[0];self.assertEqual(len(receipt['groups']),3)
        before=self.snapshot();self.close();after=self.snapshot()
        key='petGiftResults' if self.mode=='formal' else 'results'
        before[key]=[];self.assertEqual(after,before)
        self.inbox();expect(self.f.locator('#gift-content')).to_have_text('まだプレゼントはありません。')
        self.close();self.assertEqual(self.pending(),[])

    def test_same_kind_bulk_ack_never_reappears(self):
        self.start();self.seed(('gift_macaron',)*5);self.inbox()
        self.f.get_by_role('button',name='まとめて開ける').click();self.opened()
        expect(self.f.locator('.gift-result-total')).to_have_text('5個ゲット！')
        expect(self.f.locator('.gift-count-badge')).to_have_text('×5')
        self.evidence('new-result');self.close();self.inbox()
        expect(self.f.locator('#gift-title')).to_have_text('未開封のプレゼント')
        expect(self.f.locator('#gift-content')).to_contain_text('まだプレゼントはありません')
        self.assertEqual(self.pending(),[])
        self.assertEqual(self.op('load')['meta']['counts']['gift_macaron']['count'],5)

    def test_animation_early_repeated_close_keeps_unseen_receipt(self):
        self.start();self.seed();self.inbox();self.page.emulate_media(reduced_motion='no-preference')
        self.f.evaluate('window.__receiptLateClose=true')
        self.f.get_by_role('button',name='開ける',exact=True).click();self.f.locator('.gift-shake').wait_for()
        self.f.evaluate("()=>{for(let i=0;i<4;i++){document.querySelector('#gift-close').click();document.querySelector('#gift-dialog').dispatchEvent(new Event('cancel',{cancelable:true}));}}")
        expect(self.f.locator('#gift-dialog')).to_be_hidden();self.idle()
        receipt=self.pending()[0];before=self.snapshot();self.inbox();self.assert_recovery(receipt)
        self.assertEqual(self.snapshot(),before);self.evidence('recovered-result')
        self.assertEqual(self.f.evaluate("__receiptCalls.filter(c=>c.method==='acknowledge').length"),0)
        self.close();self.assertEqual(self.pending(),[])

    def test_display_failure_close_protects_and_retry_never_reopens(self):
        self.start();self.seed();self.inbox()
        self.f.evaluate("""()=>{const append=Element.prototype.append;window.failGrid=true;
          Element.prototype.append=function(...nodes){if(this.id==='gift-content'&&window.failGrid&&nodes.some(n=>n.className==='gift-grid')){window.failGrid=false;throw Error('synthetic DOM failure');}return append.apply(this,nodes);};}""")
        self.f.get_by_role('button',name='開ける',exact=True).click()
        expect(self.f.locator('#gift-dialog-error')).to_contain_text('開封は保存済みです')
        receipt=self.pending()[0];before=self.snapshot()
        self.f.locator('#gift-dialog-retry').click();self.assert_recovery(receipt)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.f.evaluate("__receiptCalls.filter(c=>c.method==='openGifts').length"),1)
        self.close();self.assertEqual(self.pending(),[])

    def test_unshown_close_and_reload_hidden_leave_receipt(self):
        self.start();self.seed();self.inbox()
        self.f.evaluate("""()=>{const append=Element.prototype.append;window.failGrid=true;
          Element.prototype.append=function(...nodes){if(this.id==='gift-content'&&window.failGrid&&nodes.some(n=>n.className==='gift-grid')){window.failGrid=false;throw Error('synthetic DOM failure');}return append.apply(this,nodes);};}""")
        self.f.get_by_role('button',name='開ける',exact=True).click()
        expect(self.f.locator('#gift-dialog-error')).to_contain_text('開封は保存済みです')
        receipt=self.pending()[0];self.close();self.assertEqual(self.pending(),[receipt])
        self.inbox();self.assert_recovery(receipt)
        self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))")
        self.assertEqual(self.pending(),[receipt])
        self.f.evaluate("Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'))")
        self.page.reload();self.reenter();self.inbox();self.assert_recovery(receipt)
        self.close();self.assertEqual(self.pending(),[])

    def reenter(self):
        if self.mode=='formal':
            self.page.wait_for_function('appReady && formalPet?.epoch')
            self.page.evaluate("()=>{window.gift=(a,v)=>connectFormalPet(formalPet.frame.contentWindow).gift(a,v);}")
            self.f=self.page.locator('#pet iframe').element_handle().content_frame()
        else:
            self.f=self.page
        self.f.wait_for_function('window.__receiptProbe')

    def test_save_then_depart_before_result_returns(self):
        self.start();self.seed();self.inbox()
        # Hold only the already committed response, never the DB transaction.
        self.f.evaluate("window.__receiptHoldAfter='openGifts'")
        self.f.get_by_role('button',name='開ける',exact=True).click()
        self.f.wait_for_function("typeof window.__receiptRelease==='function'")
        receipt=self.pending()[0]
        self.assertFalse(self.f.evaluate('__receiptProbe().resultDisplayed'))
        self.page.reload();self.reenter();self.inbox();self.assert_recovery(receipt)
        self.assertEqual(self.pending(),[receipt]);self.close();self.assertEqual(self.pending(),[])

    def test_ack_commit_waits_and_repeated_close_is_single(self):
        self.start();self.seed();self.inbox();self.f.get_by_role('button',name='開ける',exact=True).click();self.opened()
        receipt=self.pending()[0];before=self.snapshot()
        self.f.evaluate("window.__receiptHold='acknowledge'")
        self.f.locator('#gift-close').click();self.f.wait_for_function("typeof window.__receiptRelease==='function'")
        self.f.evaluate("()=>{for(let i=0;i<5;i++){document.querySelector('#gift-close').click();document.querySelector('#gift-dialog').dispatchEvent(new Event('cancel',{cancelable:true}));}}")
        expect(self.f.locator('#gift-dialog')).to_be_visible();self.assertEqual(self.pending(),[receipt])
        self.assertEqual(self.f.evaluate("__receiptCalls.filter(c=>c.method==='acknowledge').length"),1)
        self.f.evaluate("window.__receiptHold=null;window.__receiptRelease()")
        expect(self.f.locator('#gift-dialog')).to_be_hidden();self.idle();self.assertEqual(self.pending(),[])
        before['petGiftResults' if self.mode=='formal' else 'results']=[]
        self.assertEqual(self.snapshot(),before)

    def test_ack_transaction_failure_retry_and_stale_callback(self):
        self.start();self.seed();self.inbox();self.f.get_by_role('button',name='開ける',exact=True).click();self.opened()
        receipt=self.pending()[0];before=self.snapshot()
        realm=self.page if self.mode=='formal' else self.f
        realm.evaluate("""()=>{const del=IDBObjectStore.prototype.delete;window.failAck=true;
          IDBObjectStore.prototype.delete=function(...args){const q=del.apply(this,args);if(window.failAck&&['petGiftResults','results'].includes(this.name)){const tx=this.transaction;queueMicrotask(()=>tx.abort());}return q;};}""")
        self.f.locator('#gift-close').click()
        expect(self.f.locator('#gift-dialog-retry')).to_be_visible()
        self.assertTrue(self.f.locator('#gift-dialog-error').inner_text())
        expect(self.f.locator('#gift-dialog')).to_be_visible();self.assertEqual(self.snapshot(),before)
        self.f.evaluate('()=>{window.oldAckRetry=__receiptRetry();}')
        realm.evaluate('window.failAck=false')
        self.f.locator('#gift-dialog-retry').click();expect(self.f.locator('#gift-dialog')).to_be_hidden();self.idle()
        self.assertEqual(self.pending(),[])
        self.f.locator('#gift-book').click();self.idle()
        self.f.evaluate('oldAckRetry()')
        expect(self.f.locator('#gift-dialog')).to_be_visible()
        expect(self.f.locator('#gift-title')).to_have_text('プレゼントずかん')
        self.assertEqual(self.f.evaluate("__receiptCalls.filter(c=>c.method==='acknowledge').length"),2)

    def test_multiple_pending_only_displayed_receipt_is_acknowledged(self):
        self.start();self.seed(('gift_macaron','gift_candy','gift_donut'))
        ids=self.op('snapshot')['ids']
        a=self.op('openGifts',ids[:1])['result'];b=self.op('openGifts',ids[1:2])['result']
        self.assertCountEqual([r['id'] for r in self.pending()],[a['id'],b['id']])
        before=self.snapshot();self.inbox();shown=self.pending()[0];self.assert_recovery(shown)
        self.close();remaining=self.pending();self.assertEqual(len(remaining),1)
        self.assertNotEqual(remaining[0]['id'],shown['id'])
        key='petGiftResults' if self.mode=='formal' else 'results'
        before[key]=remaining;self.assertEqual(self.snapshot(),before)
        self.inbox();self.assert_recovery(remaining[0]);self.close();self.assertEqual(self.pending(),[])
        self.inbox();expect(self.f.locator('#gift-title')).to_have_text('未開封のプレゼント')
        expect(self.f.get_by_role('button',name='まとめて開ける（1個）')).to_be_visible()

    def check_focus(self,name):
        self.f.locator('#gift-title').focus()
        scroll=self.page.evaluate('scrollY')
        style=self.f.locator('#gift-title').evaluate("e=>({focus:document.activeElement===e,outline:getComputedStyle(e).outlineStyle,label:e.closest('dialog').getAttribute('aria-labelledby')})")
        self.assertTrue(style['focus']);self.assertEqual(style['label'],'gift-title')
        if self.mode=='formal':self.assertEqual(style['outline'],'none')
        self.assertEqual(self.page.evaluate('scrollY'),scroll)
        self.page.keyboard.press('Tab')
        # The trial retains its keyboard-operable development <summary>.
        for _ in range(5):
            if self.f.evaluate('document.activeElement.tagName')=='BUTTON':break
            self.page.keyboard.press('Tab')
        focused=self.f.evaluate("({tag:document.activeElement.tagName,style:getComputedStyle(document.activeElement).outlineStyle,width:parseFloat(getComputedStyle(document.activeElement).outlineWidth)})")
        self.assertEqual(focused['tag'],'BUTTON');self.assertNotEqual(focused['style'],'none');self.assertGreater(focused['width'],0)
        self.f.locator('#gift-title').focus();self.evidence(name)

    def test_title_focus_all_screens_keyboard_and_layout(self):
        self.start();self.seed();self.inbox();self.check_focus('after-inbox')
        self.f.get_by_role('button',name='開ける',exact=True).click();self.opened();receipt=self.pending()[0]
        self.check_focus('after-new');self.page.reload();self.reenter();self.inbox();self.assert_recovery(receipt)
        self.check_focus('after-recovery');self.close()
        expect(self.f.locator('#gift-inbox')).to_be_focused()
        self.f.locator('#gift-book').click();self.idle();self.check_focus('after-book')
        self.f.get_by_role('button',name='マカロン',exact=True).click();self.check_focus('after-detail')
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700),(500,320)]:
            for scale in ['100%','200%']:
                with self.subTest(width=w,height=h,scale=scale):
                    self.page.set_viewport_size({'width':w,'height':h})
                    self.f.evaluate("scale=>document.documentElement.style.fontSize=scale",scale)
                    self.f.locator('#gift-close').scroll_into_view_if_needed()
                    self.assertLessEqual(self.f.evaluate('document.documentElement.scrollWidth'),self.f.evaluate('innerWidth')+1)
                    self.assertGreaterEqual(self.f.locator('#gift-close').bounding_box()['height'],44)
                    self.f.get_by_role('button',name='ずかんに戻る',exact=True).click();self.idle()
                    self.assertEqual(self.f.locator('#gift-content .gift-card').count(),25)
                    self.f.get_by_role('button',name='マカロン',exact=True).click()
        self.page.keyboard.press('Escape');expect(self.f.locator('#gift-dialog')).to_be_hidden();self.idle()
        expect(self.f.locator('#gift-book')).to_be_focused()

    def test_other_tab_ack_is_idempotent_and_does_not_reacquire(self):
        self.start();self.seed();self.inbox();self.f.get_by_role('button',name='開ける',exact=True).click();self.opened()
        receipt=self.pending()[0];before=self.snapshot()
        other=self.context.new_page()
        other.goto(self.url if self.mode=='formal' else self.url.replace('/index.html','/pet/gift-trial.html'))
        if self.mode=='formal':
            other.wait_for_function('appReady');other.evaluate("navigate('pet')")
            other.wait_for_function("typeof formalPet?.frame.contentDocument.querySelector('#gift-inbox')?.onclick==='function'")
            f=other.locator('#pet iframe').element_handle().content_frame()
        else:
            f=other;f.wait_for_function("typeof document.querySelector('#gift-inbox').onclick==='function'")
        f.locator('#gift-inbox').click();expect(f.locator('#gift-title')).to_have_text('前回の開封結果')
        expect(f.locator('.gift-result-total')).to_have_text('1個獲得済み')
        f.locator('#gift-close').click();expect(f.locator('#gift-dialog')).to_be_hidden()
        self.assertEqual(self.pending(),[]);self.close()
        before['petGiftResults' if self.mode=='formal' else 'results']=[]
        self.same_after_care_load(before,self.snapshot())
        self.inbox();expect(self.f.locator('#gift-content')).to_contain_text('まだプレゼントはありません')
        other.close()

    def test_recovery_keeps_new_ur_completion_and_committed_totals(self):
        self.start()
        if self.mode=='formal':
            self.page.evaluate("""async version=>{
              const s={profile:'test',epoch:null};await petOp('load',null,null,null,s);
              for(const [i,id] of ['shiba','sloth','bear'].entries())await petOp(i?'adopt':'adopt-free',id,null,crypto.randomUUID(),s);
              const {GIFTS}=await import('/pet/gift-config.js?v='+version);
              await runnerTransaction(['petStates','petTransactions','coinSpends','petGiftStates','petGiftDiscoveries'],(tx,d)=>{
                const p=d.petStates.find(p=>p.profile==='test'),now=Date.now(),start=now-7*86400000;
                const m=giftContract.initial('test',p.epoch,now);m.seen=GIFTS.map(g=>g.id);m.unopened=25;
                for(const name of ['petTransactions','coinSpends'])for(const t of d[name].filter(t=>t.profile==='test'&&t.game==='pet'))tx.objectStore(name).put({...t,at:new Date(start-86400000).toISOString()});
                GIFTS.forEach((g,i)=>tx.objectStore('petGiftDiscoveries').add({id:crypto.randomUUID(),profile:'test',giftId:g.id,petId:g.exclusive||'shiba',level:1,at:start+Math.floor(i/5)*86400000+i%5,mode:'active',opened:0}));
                tx.objectStore('petGiftStates').put(m);
              });profile='test';await navigate('pet');
            }""",APP_VERSION[1:]);self.reenter()
        else:
            self.page.evaluate("async v=>{const s=await import('/pet/gift-storage.js?v='+v);await s.configure(3,10);await s.collectionFixture(true);}",APP_VERSION[1:])
            self.f.evaluate("window.dispatchEvent(new Event('pageshow'))")
        self.inbox();self.f.get_by_role('button',name='まとめて開ける（25個）').click();self.opened()
        expect(self.f.locator('#gift-title')).to_have_text('25種類コンプリート！ おめでとう！')
        receipt=self.pending()[0];self.assertTrue(receipt['complete']);before=self.snapshot()
        self.page.reload();self.reenter();self.inbox();self.assert_recovery(receipt)
        expect(self.f.locator('#gift-content')).to_contain_text('25種類コンプリート！ おめでとう！')
        self.assertEqual(self.f.locator('.gift-new').count(),25)
        self.assertEqual(self.f.locator('.gift-card .gift-ur').filter(has_text='UR').count(),5)
        self.same_after_care_load(before,self.snapshot());self.evidence('recovered-completion')
        self.close();self.assertEqual(self.pending(),[])


class FormalReceiptTest(ReceiptCases,unittest.TestCase):
    mode='formal'

    def test_real_backup_restore_keeps_pending_and_rejects_old_iframe(self):
        import tempfile
        self.start();self.seed(('gift_macaron','gift_candy'))
        self.op('openGifts',self.op('snapshot')['ids']);receipt=self.pending()[0]
        self.page.evaluate('()=>{window.oldGiftBridge=connectFormalPet(formalPet.frame.contentWindow);}')
        with tempfile.TemporaryDirectory(prefix='pet207-backup-') as temp:
            with self.page.expect_download() as event:self.page.evaluate('()=>exportBackup()')
            target=Path(temp)/'synthetic-pending.json';event.value.save_as(target)
            data=json.loads(target.read_text())
            self.assertEqual(data['backupVersion'],12)
            self.assertEqual(data['data']['petGiftResults'],[receipt])
            self.page.evaluate("async()=>{await navigate('admin');document.querySelector('#admin-backup-group').open=true;document.querySelector('#backup-panel').classList.remove('hidden');}")
            self.page.locator('#backup-file').set_input_files(str(target))
            self.page.wait_for_function("document.querySelector('#backup-preview').textContent.startsWith('検査OK')")
            self.page.locator('#backup-restore').click();self.page.wait_for_function('!backingUp&&pendingRestore===null')
        self.assertTrue(self.page.evaluate("async id=>{try{await oldGiftBridge.gift('ack',id);return false}catch{return true}}",receipt['id']))
        self.page.evaluate("navigate('pet')");self.reenter();self.inbox();self.assert_recovery(receipt)
        self.assertEqual(self.pending(),[receipt]);self.snapshot();self.close();self.assertEqual(self.pending(),[])


class TrialReceiptTest(ReceiptCases,unittest.TestCase):
    mode='trial'


if __name__=='__main__': unittest.main()
