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
        if mode == 'trial':
            self.ui.locator('#toy').click()
            for item, cost in [('ball', 40), ('plush', 60)]:
                expect(self.ui.locator(f'[data-item={item}]').locator('..').locator('p').first).to_have_text(f'{cost}枚')
            self.ui.locator('#shop-cancel').click()
        self.ui.locator('#food').click()
        if mode == 'trial':
            for item, cost in [('meal', 30), ('snack', 40), ('feast', 60)]:
                expect(self.ui.locator(f'[data-item={item}]').locator('..').locator('p').first).to_have_text(f'{cost}枚')
        expect(self.ui.locator('#shop-save-retry')).to_be_hidden()
        self.realm.evaluate('window.uiFailWrite=true')
        self.ui.locator('[data-item="meal"]').click()
        expect(self.ui.locator('#shop-message')).to_contain_text('保存できません')
        retry=self.ui.locator('#shop-save-retry')
        expect(retry).to_be_visible()
        expect(self.ui.locator('#save-retry')).to_be_visible()
        if mode == 'formal':
            expect(self.ui.locator('#coins')).to_have_text('確認できません')
            expect(self.ui.locator('#shop-coins')).to_have_text('確認できません')
        else:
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
        expect(self.ui.locator('#shop-coins')).to_have_text(coins)
        expect(self.ui.locator('[data-item="meal"]')).to_be_enabled()
        self.ui.locator('[data-item="meal"]').click()
        expect(self.ui.locator('#shop')).to_be_hidden()
        remaining = int(coins.removesuffix('枚').replace(',', '')) - 30
        self.assertEqual(self.ui.locator('#coins').inner_text(),
                         f'{remaining:,}枚' if mode == 'formal' else f'{remaining}枚')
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




class GiftAcquisitionUITest(unittest.TestCase):
    """Issue 185: real opening UI and saved receipt agree in both supported entries."""
    setUpClass = classmethod(formal.FormalPetTest.setUpClass.__func__)
    tearDownClass = classmethod(formal.FormalPetTest.tearDownClass.__func__)
    setUp = formal.FormalPetTest.setUp
    tearDown = formal.FormalPetTest.tearDown
    ready = formal.FormalPetTest.ready
    install = formal.FormalPetTest.install
    start = GiftUIReviewTest.start

    def begin(self, mode):
        self.mode = mode
        self.page.add_init_script('Math.random=()=>.999999')
        self.page.evaluate('Math.random=()=>.999999')
        self.start(mode)
        self.page.emulate_media(reduced_motion='reduce')
        self.doc = self.page.frames[1] if mode == 'formal' else self.page
        expect(self.ui.locator('#gift-inbox')).to_have_accessible_name('プレゼント（0）')
        expect(self.ui.locator('#gift-book')).to_have_accessible_name('プレゼントずかん（0／25）')
        expect(self.ui.get_by_role('status').and_(self.ui.locator('#gift-notice'))).to_have_count(1)
        if mode != 'formal':
            self.page.evaluate("async v=>window.giftStore=await import('/pet/gift-storage.js?v='+v)", APP_VERSION[1:])

    def add(self, gifts):
        # Only synthetic histories. Formal fixtures remain valid v12 backup records.
        if self.mode == 'formal':
            self.page.evaluate("""async gifts=>{
              await runnerTransaction(['petGiftStates','petGiftDiscoveries'],(tx,d)=>{
                const m=d.petGiftStates.find(x=>x.profile==='student');let now=Math.max(m.high,Date.now());
                for(const giftId of gifts){let day=Math.floor((now+32400000)/86400000);
                  if((m.days[day]?.active||0)===5){now+=86400000;day++;}
                  m.days[day]??={active:0,inactive:0};
                  tx.objectStore('petGiftDiscoveries').put({id:crypto.randomUUID(),profile:m.profile,giftId,petId:'shiba',level:1,at:now,mode:'active',opened:0});
                  m.unopened++;m.days[day].active++;if(!m.seen.includes(giftId))m.seen.push(giftId);}
                m.high=now;m.lease=null;const recent=Math.floor((now+32400000)/86400000)-1;
                m.days=Object.fromEntries(Object.entries(m.days).filter(([d])=>+d>=recent));
                tx.objectStore('petGiftStates').put(m);
              });
            }""", gifts)
        else:
            self.page.evaluate("g=>giftStore.force('shiba',g)", gifts)
        self.doc.evaluate("window.dispatchEvent(new Event('pageshow'))")
        expect(self.ui.locator('#gift-inbox-count')).to_have_text(str(self.state()['meta']['unopened']))

    def state(self):
        if self.mode == 'formal':
            return self.page.evaluate("""async()=>{const d=await snapshotAllStores();
              validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});
              return {meta:d.petGiftStates.find(x=>x.profile==='student'),rows:d.petGiftResults.filter(x=>x.profile==='student')};}""")
        return self.page.evaluate("""async v=>{const s=await import('/pet/gift-storage.js?v='+v);
          return s.transaction((m,{results,save})=>{const q=results.getAll();q.onsuccess=()=>save({rows:q.result});},Date.now(),false,true);}""",APP_VERSION[1:])

    def open(self, single=False):
        self.ui.locator('#gift-inbox').tap()
        name = '開ける' if single else 'まとめて開ける'
        self.ui.get_by_role('button',name=name,exact=single).first.click()
        expect(self.ui.locator('.gift-result-total')).to_be_visible()

    def check(self, counts, totals=None, recovered=False):
        totals = totals or counts
        expect(self.ui.locator('.gift-result-total')).to_have_text(f'{sum(counts)}個'+('獲得済み' if recovered else 'ゲット！'))
        expect(self.ui.locator('.gift-result-summary p').nth(1)).to_have_text(f'{len(counts)}種類のプレゼントを'+('獲得済み' if recovered else '獲得'))
        cards=self.ui.locator('#gift-content .gift-card')
        expect(cards).to_have_count(len(counts))
        self.assertCountEqual(cards.locator('.gift-count-badge').all_text_contents(),[f'×{n}' for n in counts])
        self.assertCountEqual(cards.locator('.gift-count-badge').evaluate_all("es=>es.map(e=>e.getAttribute('aria-label'))"),[f'今回 {n}個獲得' for n in counts])
        self.assertCountEqual(cards.locator('p').filter(has_text='累積所持').all_text_contents(),[f'累積所持 {n}個' for n in totals])
        m=self.state()['meta']
        expect(self.ui.locator('#gift-inbox-count')).to_have_text(str(m['unopened']))
        expect(self.ui.locator('#gift-book-count')).to_have_text(f"{len(m['counts'])}／25")
        self.assertEqual(sum(x['count'] for x in m['counts'].values()),sum(sum(x['pets'].values()) for x in m['counts'].values()))
        for receipt in self.state()['rows']:
            for group in receipt['groups']:
                self.assertLessEqual(group['total'],m['counts'][group['giftId']]['count'])
        self.assertTrue(any(sorted(g['count'] for g in r['groups'])==sorted(counts) and sorted(g['total'] for g in r['groups'])==sorted(totals) for r in self.state()['rows']))
        self.assertEqual(self.doc.evaluate('document.querySelector("#gift-dialog").scrollTop'),0)

    def close(self):
        self.ui.locator('#gift-close').click()
        expect(self.ui.locator('#gift-dialog')).not_to_be_visible()

    def capture(self, name):
        import os
        from pathlib import Path
        out=Path(os.environ.get('GIFT_UI_CAPTURES','/tmp/pet-gift-ui-captures'))
        out.mkdir(parents=True,exist_ok=True)
        self.page.evaluate('window.scrollTo(0,0)')
        if self.mode=='formal':
            self.doc.wait_for_function('Math.abs(document.documentElement.scrollHeight-innerHeight)<2')
        self.page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        self.page.screenshot(path=str(out/f'{self.mode}-{name}.png'),full_page=True)

    def acquisitions(self,mode):
        self.begin(mode)
        self.add(['gift_macaron']*5);self.open();self.check([5])
        expect(self.ui.locator('.gift-new')).to_have_text('NEW')
        self.assertEqual(self.state()['meta']['counts']['gift_macaron']['count'],5)
        self.capture('same-five')
        before=self.state()['rows'];self.page.reload()
        if mode=='formal':
            self.page.wait_for_function('appReady && formalPet?.epoch')
            self.doc=self.page.frames[1]
        else:
            self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
            self.page.evaluate("async v=>window.giftStore=await import('/pet/gift-storage.js?v='+v)", APP_VERSION[1:])
        self.ui.locator('#gift-inbox').click();self.check([5],recovered=True)
        self.assertEqual(self.state()['rows'],before)
        self.close();expect(self.ui.locator('#gift-inbox')).to_be_focused()
        self.assertEqual(self.state()['rows'],[])
        self.add(['gift_macaron']*2+['gift_candy']);self.open();self.check([2,1],[7,1]);self.capture('mixed')
        self.close()
        self.add(['gift_candy','gift_donut','gift_cupcake']);self.open();self.check([1,1,1],[2,1,1]);self.close()
        self.add(['gift_macaron']);self.open(single=True);self.check([1],[8]);self.close()
        self.assertEqual(self.state()['meta']['unopened'],0)
        expect(self.ui.locator('#gift-inbox')).to_be_enabled()
        self.ui.locator('#gift-inbox').press('Enter')
        expect(self.ui.locator('#gift-content')).to_contain_text('まだプレゼントはありません')
        expect(self.ui.locator('.gift-result-summary')).to_have_count(0)
        self.close()

    def test_formal_acquisitions_reload_and_cumulative(self): self.acquisitions('formal')
    def test_trial_acquisitions_reload_and_cumulative(self): self.acquisitions('trial')

    def retry(self,mode):
        self.begin(mode);self.add(['gift_macaron']*2+['gift_candy'])
        self.ui.locator('#gift-inbox').click()
        expect(self.ui.get_by_role('button',name='まとめて開ける')).to_be_visible()
        if mode=='formal':
            self.page.evaluate("""()=>{window.giftAdd=IDBObjectStore.prototype.add;IDBObjectStore.prototype.add=function(...a){if(this.name==='petGiftResults')throw Error('synthetic failure');return giftAdd.apply(this,a)}}""")
        else:self.page.evaluate('giftStore.injectFailure(true)')
        self.ui.get_by_role('button',name='まとめて開ける').click()
        expect(self.ui.locator('#gift-dialog-retry')).to_be_visible()
        expect(self.ui.locator('.gift-result-summary')).to_have_count(0)
        self.assertEqual(self.state()['meta']['unopened'],3)
        if mode=='formal':self.page.evaluate('()=>{IDBObjectStore.prototype.add=giftAdd}')
        else:self.page.evaluate('giftStore.injectFailure(false)')
        self.ui.locator('#gift-dialog-retry').press('Enter');self.check([2,1])
        self.assertEqual(len(self.state()['rows']),1)
        self.assertEqual(sum(x['count'] for x in self.state()['meta']['counts'].values()),3)
        self.close();self.assertEqual(self.state()['rows'],[])

    def test_formal_save_failure_retry(self): self.retry('formal')
    def test_trial_save_failure_retry(self): self.retry('trial')

    def race(self,mode):
        self.begin(mode);self.add(['gift_macaron']*5)
        self.ui.locator('#gift-inbox').click()
        expect(self.ui.get_by_role('button',name='まとめて開ける（5個）')).to_be_visible()
        second=self.context.new_page()
        if mode=='formal':
            second.goto(self.url);second.wait_for_function('appReady')
            second.evaluate("navigate('pet')");second.wait_for_function('formalPet?.epoch')
            second.evaluate("async()=>{const b=connectFormalPet(formalPet.frame.contentWindow),ids=(await b.gift('snapshot')).ids;await b.gift('open',ids.slice(0,3));}")
        else:
            second.goto(self.url.replace('/index.html','/pet/gift-trial.html'))
            second.evaluate("async v=>{const s=await import('/pet/gift-storage.js?v='+v);await s.load();await s.openGifts((await s.snapshot()).ids.slice(0,3));}",APP_VERSION[1:])
        # Keep the displayed 5-box bulk button; only 2 boxes can now commit here.
        self.ui.get_by_role('button',name='まとめて開ける（5個）').click();self.check([2],[5])
        self.assertEqual(sorted(sum(g['count'] for g in r['groups']) for r in self.state()['rows']),[2,3])
        self.close()
        # The older receipt is still available through the enabled zero-count entry.
        self.ui.locator('#gift-inbox').click();self.check([3],[3],recovered=True);self.close()
        self.add(['gift_candy']);self.ui.locator('#gift-inbox').click()
        expect(self.ui.get_by_role('button',name='まとめて開ける（1個）')).to_be_visible()
        if mode=='formal':
            second.evaluate("async()=>{const b=connectFormalPet(formalPet.frame.contentWindow);await b.gift('open',(await b.gift('snapshot')).ids);}")
        else:
            second.evaluate("async v=>{const s=await import('/pet/gift-storage.js?v='+v);await s.openGifts((await s.snapshot()).ids);}",APP_VERSION[1:])
        self.ui.get_by_role('button',name='まとめて開ける（1個）').click()
        expect(self.ui.locator('#gift-content')).to_contain_text('別の画面で開封済みです。')
        expect(self.ui.locator('.gift-result-summary')).to_have_count(0)
        self.ui.get_by_role('button',name='確定済み結果を確認').click();self.check([1],recovered=True);self.close();second.close()

    def test_formal_other_tab_changes_actual_count(self): self.race('formal')
    def test_trial_other_tab_changes_actual_count(self): self.race('trial')

    def geometry(self,mode):
        self.begin(mode);self.add(['gift_macaron'])
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700),(500,320)]:
            with self.subTest(mode=mode,width=w,height=h):
                self.page.set_viewport_size({'width':w,'height':h})
                if mode=='formal':
                    self.page.wait_for_function("formalPet.frame.contentDocument.documentElement.hasAttribute('data-formal-landscape')===(innerWidth>innerHeight)&&Math.abs(parseFloat(formalPet.frame.contentDocument.documentElement.style.getPropertyValue('--formal-vh'))-innerHeight)<1")
                for size in ['100%','200%']:
                    self.doc.evaluate('s=>document.documentElement.style.fontSize=s',size)
                    self.ui.locator('#gift-inbox').scroll_into_view_if_needed()
                    self.doc.wait_for_function("document.documentElement.scrollWidth<=innerWidth+1")
                    self.assertEqual(self.ui.locator('.care-layout').evaluate("e=>[...e.children].filter(e=>['room','gift-entry','care-status'].includes(e.id)||e.classList.contains('actions')).map(e=>e.id||'actions')"),['room','actions','gift-entry','care-status'])
                    self.assertTrue(self.doc.evaluate("""()=>['gift-inbox','gift-book'].every(id=>{
                      const e=document.getElementById(id),r=e.getBoundingClientRect();return r.height>=44&&e.scrollWidth<=e.clientWidth+1&&e.scrollHeight<=e.clientHeight+1;})"""))
                    self.ui.locator('#gift-book').press('Space' if size=='100%' else 'Enter');expect(self.ui.locator('.gift-card')).to_have_count(25)
                    self.ui.locator('#gift-close').scroll_into_view_if_needed()
                    try:
                        if mode=='formal':
                            self.doc.wait_for_function("document.querySelector('#gift-dialog').getBoundingClientRect().bottom<=innerHeight+1")
                        self.close()
                    except Exception:
                        # Preserve the real click and all assertions; expose iframe hit-test geometry.
                        import json
                        print('gift-close geometry',json.dumps({
                            'width':w,'height':h,'font':size,
                            'outer':self.page.evaluate("({scrollY,innerHeight,frame:document.querySelector('iframe')?.getBoundingClientRect().toJSON()})"),
                            'inner':self.doc.evaluate("({scrollY,innerHeight,body:document.body.getBoundingClientRect().toJSON(),button:document.querySelector('#gift-close').getBoundingClientRect().toJSON(),dialog:document.querySelector('#gift-dialog').getBoundingClientRect().toJSON()})")
                        }))
                        raise
                    expect(self.ui.locator('#gift-book')).to_be_focused()
                self.doc.evaluate("document.documentElement.style.fontSize='100%'")
                if w>=390 and w!=500:
                    self.assertTrue(self.ui.locator('#gift-entry').evaluate("e=>{const a=e.querySelector('#gift-inbox').getBoundingClientRect(),b=e.querySelector('#gift-book').getBoundingClientRect();return Math.abs(a.top-b.top)<1&&a.height<=72&&b.height<=72}"))
                if mode=='formal' and (w,h) in [(390,844),(1180,820)]:self.capture(f'{w}x{h}')
        self.page.set_viewport_size({'width':390,'height':844})
        # The same DOM nodes must survive observed discovery, opening and a real 5s tick.
        self.doc.evaluate("window.entryArt=[document.querySelector('#gift-inbox img'),document.querySelector('#gift-book svg')]")
        self.add(['gift_candy']);self.open();self.check([1,1]);self.close()
        self.page.wait_for_timeout(5200)
        self.assertTrue(self.doc.evaluate("entryArt[0]===document.querySelector('#gift-inbox img')&&entryArt[0].naturalWidth>0&&entryArt[1]===document.querySelector('#gift-book svg')"))
        expect(self.ui.locator('#gift-inbox')).to_have_accessible_name('プレゼント（0）')
        expect(self.ui.locator('#gift-book')).to_have_accessible_name('プレゼントずかん（2／25）')
        self.capture('entries')
        self.add(['gift_macaron']*5);self.open()
        for w,h in [(320,900),(500,320),(844,390),(390,844)]:
            self.page.set_viewport_size({'width':w,'height':h})
            for size in ['100%','200%']:
                self.doc.evaluate('s=>document.documentElement.style.fontSize=s',size)
                self.ui.locator('.gift-count-badge').scroll_into_view_if_needed()
                self.assertTrue(self.ui.locator('.gift-count-badge').evaluate("e=>{const b=e.getBoundingClientRect(),c=e.closest('.gift-card').getBoundingClientRect();return b.left>=c.left&&b.right<=c.right&&b.top>=c.top&&b.bottom<=c.bottom}"))
                self.assertTrue(self.ui.locator('#gift-dialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
        self.close()

    def test_formal_geometry_icons_keyboard_and_heartbeat(self): self.geometry('formal')
    def test_trial_geometry_icons_keyboard_and_heartbeat(self): self.geometry('trial')


if __name__ == '__main__': unittest.main()
