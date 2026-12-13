"""P5/P6: synthetic formal IndexedDB, backup and real iframe UI."""
import json
import time
import unittest
from pathlib import Path
from playwright.sync_api import expect
import pet_formal_test as formal

class FormalGiftTest(unittest.TestCase):
    setUpClass=classmethod(formal.FormalPetTest.setUpClass.__func__)
    tearDownClass=classmethod(formal.FormalPetTest.tearDownClass.__func__)
    setUp=formal.FormalPetTest.setUp
    tearDown=formal.FormalPetTest.tearDown
    ready=formal.FormalPetTest.ready
    install=formal.FormalPetTest.install
    def start(self):
        self.install()
        self.page.evaluate("async()=>{await petOp('adopt-free','shiba');await navigate('pet');}")
        self.page.wait_for_function("formalPet?.epoch && formalPet.frame.contentDocument.querySelector('#save-status')?.textContent===''")
        self.page.evaluate("()=>{window.gift= (action,arg)=>connectFormalPet(formalPet.frame.contentWindow).gift(action,arg)}")
    def seed(self,n=3):
        self.page.evaluate("""async n=>{
          await runnerTransaction(['petStates','petGiftStates','petGiftDiscoveries'],(tx,d)=>{
            const p=d.petStates.find(p=>p.profile==='student'),now=Date.now();
            const m=giftContract.initial(p.profile,p.epoch,now);m.unopened=n;m.seen=['gift_macaron'];m.days[Math.floor((now+32400000)/86400000)]={active:n,inactive:0};
            for(let i=0;i<n;i++)tx.objectStore('petGiftDiscoveries').add({id:crypto.randomUUID(),profile:p.profile,giftId:'gift_macaron',petId:'shiba',level:1,at:now,mode:'active',opened:0});
            tx.objectStore('petGiftStates').put(m);
          });return gift('heartbeat');
        }""",n)
        self.page.evaluate("formalPet.frame.contentWindow.dispatchEvent(new Event('pageshow'))")
    def test_formal_box_open_receipt_backup_and_isolation(self):
        self.start();self.seed()
        frame=self.page.frame_locator('iframe')
        frame.locator('#gift-chest').wait_for(state='visible')
        self.assertEqual(frame.locator('#gift-chest-count').inner_text(),'3')
        self.assertEqual(frame.locator('#gift-tools').count(),0)
        self.assertEqual(frame.locator('#gift-dialog-dev').count(),0)
        frame.locator('#gift-chest').click();frame.get_by_role('button',name='開ける',exact=True).first.click()
        frame.locator('.gift-card h3').wait_for();self.assertIn('NEW',frame.locator('#gift-content').inner_text())
        self.assertEqual(frame.locator('#gift-chest-count').inner_text(),'2')
        frame.locator('#gift-close').click()
        self.page.evaluate("async()=>{const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});await replaceAllStores(d);}")
        self.assertEqual(self.page.evaluate("async()=>{const d=await snapshotAllStores();return [d.petGiftDiscoveries.length,d.petGiftStates.find(x=>x.profile==='student').unopened,d.petGiftStates.find(x=>x.profile==='test')?.unopened??0]}"),[3,2,0])
        self.assertTrue(self.page.evaluate("async()=>{try{await gift('open',[])}catch{return true}}"))
    def test_corrupt_backup_rejected_and_legacy_warning(self):
        self.start();self.seed()
        r=self.page.evaluate("""async()=>{const d=await snapshotAllStores();let rejected=0;for(const edit of [d=>d.petGiftDiscoveries[0].profile='evil',d=>d.petGiftDiscoveries[0].giftId='unknown',d=>d.petGiftStates[0].unopened++,d=>d.petGiftDiscoveries.push(d.petGiftDiscoveries[0]),d=>d.petGiftDiscoveries[0].mode='forced',d=>d.petGiftDiscoveries[0].level=11,d=>d.petGiftDiscoveries[0].giftId='gift_crown',d=>d.petGiftDiscoveries[0].extra=true,d=>d.petGiftStates[0].counts={gift_macaron:{count:1}},d=>d.petGiftStates[0].complete=true,d=>d.petGiftStates[0].celebrated=true,d=>d.petGiftStates[0].seen=[],d=>d.petGiftStates[0].offlineNotice=99,d=>d.petGiftStates[0].lease={owner:'old'},d=>d.petGiftStates[0].high=0,d=>d.petGiftStates[0].schema=2,d=>d.petGiftStates[0].lastOpen=123]){const c=structuredClone(d);edit(c);try{validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:c})}catch{rejected++}}
          await gift('open',(await gift('snapshot')).ids.slice(0,1));const opened=await snapshotAllStores();let receiptsRejected=0;for(const edit of [r=>r.ids=[],r=>r.groups[0].count++,r=>r.groups[0].isNew=false,r=>r.groups[0].total++,r=>r.complete=true,r=>r.profile='test',r=>r.extra=true,r=>r.at--]){const c=structuredClone(opened);edit(c.petGiftResults[0]);try{validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:c})}catch{receiptsRejected++}}
          const legacy=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:d});return {rejected,receiptsRejected,note:petRestoreNote(legacy),empty:legacy.petGiftDiscoveries.length};}""")
        self.assertEqual(r['rejected'],17);self.assertEqual(r['receiptsRejected'],8);self.assertEqual(r['empty'],0);self.assertIn('未確認',r['note']);self.assertIn('保存',r['note'])
    def test_approved_layout_sizes_and_screenshots(self):
        self.start();self.seed(1);frame=self.page.frame_locator('iframe')
        output=Path('/tmp/pet-gift-formal-captures');output.mkdir(exist_ok=True)
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700),(500,320)]:
            self.page.set_viewport_size({'width':w,'height':h})
            self.page.wait_for_function("formalPet.frame.contentDocument.documentElement.hasAttribute('data-formal-landscape')===(innerWidth>innerHeight)&&Math.abs(parseFloat(formalPet.frame.contentDocument.documentElement.style.getPropertyValue('--formal-vh'))-(visualViewport?.height||innerHeight))<1")
            if w<760:self.assertTrue(frame.locator('#room').evaluate("e=>e.getBoundingClientRect().bottom<=document.querySelector('.actions').getBoundingClientRect().top+1"))
            self.assertEqual(frame.locator('.care-layout').evaluate("e=>[...e.children].filter(e=>['room','gift-entry','care-status'].includes(e.id)||e.classList.contains('actions')).map(e=>e.id||'actions')"),['room','actions','gift-entry','care-status'])
            frame.locator('#gift-chest').wait_for(state='visible')
            frame.locator('#gift-inbox').scroll_into_view_if_needed()
            position=self.page.evaluate('scrollY')
            frame.locator('#gift-inbox').click();frame.locator('#gift-dialog').wait_for(state='visible')
            self.assertAlmostEqual(self.page.evaluate('scrollY'),position,delta=1)
            b=frame.locator('#gift-close').bounding_box();self.assertLessEqual(b['y']+b['height'],h+1)
            frame.locator('#gift-close').click();self.page.screenshot(path=str(output/f'{w}x{h}.png'),full_page=True)
    def test_long_term_capacity(self):
        self.start()
        results=self.page.evaluate("""async()=>{
          const wait=fn=>new Promise((resolve,reject)=>{const start=performance.now();const check=()=>{if(fn())resolve();else if(performance.now()-start>15000)reject(new Error('render timeout'));else setTimeout(check,10)};check()});
          const output=[];for(const years of [1,5,10]){
            closeFormalPet();const now=Date.now(),start=now-years*365*86400000,profiles=['student','test'];
            await runnerTransaction(['petStates','petTransactions','petGiftStates','petGiftDiscoveries','petGiftResults','coinSpends'],(tx,d)=>{
              for(const name of ['petGiftStates','petGiftDiscoveries','petGiftResults'])tx.objectStore(name).clear();
              for(const profile of profiles){const old=d.petStates.find(p=>p.profile===profile),p=old||petContract.emptyState(profile);if(!p.pets.shiba)p.pets={shiba:structuredClone(d.petStates[0].pets.shiba)};p.selectedPetId='shiba';tx.objectStore('petStates').put(p);
                for(const name of ['petTransactions','coinSpends']){for(const t of d[name].filter(t=>t.profile===profile&&t.game==='pet'))tx.objectStore(name).delete(t.id);}
                const id=crypto.randomUUID(),at=new Date(start-86400000).toISOString();tx.objectStore('petTransactions').put({id,profile,game:'pet',action:'adopt-free',petId:'shiba',itemId:null,amount:0,at});tx.objectStore('coinSpends').put({id,profile,game:'pet',amount:0,at});
                const m=giftContract.initial(profile,p.epoch,now);m.seen=['gift_macaron'];m.unopened=years*365*7;
                for(let day=0;day<years*365;day++)for(let k=0;k<7;k++){const at=start+day*86400000+k,id=crypto.randomUUID(),mode=k<5?'active':'inactive';tx.objectStore('petGiftDiscoveries').add({id,profile,giftId:'gift_macaron',petId:'shiba',level:1,at,mode,opened:0});const j=Math.floor((at+32400000)/86400000);if(j>=Math.floor((now+32400000)/86400000)-1){const used=m.days[j]??={active:0,inactive:0};used[mode]++;}}
                tx.objectStore('petGiftStates').put(m);
              }
            });
            let t=performance.now();const d=await snapshotAllStores(),backupMs=performance.now()-t,bytes=new Blob([JSON.stringify({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d})]).size;
            t=performance.now();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});const validateMs=performance.now()-t;
            const p=d.petStates.find(p=>p.profile==='student'),session={profile:'student',epoch:p.epoch,owner:crypto.randomUUID()},op=(a,v)=>giftContract.operate(db,session,()=>true,a,v,true);
            t=performance.now();await op('heartbeat');const discoveryMs=performance.now()-t;
            t=performance.now();await op('load');const bookMs=performance.now()-t;
            t=performance.now();await op('inbox');const inboxMs=performance.now()-t;
            const ids=(await op('snapshot')).ids;t=performance.now();await op('open',ids);const openMs=performance.now()-t;
            const opened=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:opened});
            t=performance.now();await replaceAllStores(d);const restoreMs=performance.now()-t;
            await navigate('pet');await wait(()=>formalPet?.frame.contentDocument.querySelector('#gift-book')?.onclick);
            const doc=formalPet.frame.contentDocument;t=performance.now();doc.querySelector('#gift-book').click();await wait(()=>doc.querySelector('#gift-content progress'));
            await Promise.all([...doc.querySelectorAll('#gift-content img')].map(i=>i.decode().catch(()=>{})));await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));const bookDisplayMs=performance.now()-t;
            const storage=await navigator.storage.estimate();output.push({years,finds:d.petGiftDiscoveries.length,bytes,backupMs,validateMs,restoreMs,discoveryMs,bookMs,bookDisplayMs,inboxMs,openMs,dbUsage:storage.usage});
          }return output;
        }""")
        Path('/tmp/pet-gift-formal-performance.json').write_text(json.dumps(results,indent=2))
        self.assertEqual(results[-1]['finds'],51100)
        for r in results:self.assertLess(r['bytes'],40*1024*1024)
    def test_atomic_failure_profile_reset_and_nonowner_time(self):
        self.start();self.seed()
        r=self.page.evaluate("""async()=>{
          const before=await snapshotAllStores(),ids=(await gift('snapshot')).ids;
          const put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(v){if(this.name==='petGiftDiscoveries')throw new Error('synthetic failure');return put.call(this,v)};
          let failed=false;try{await gift('open',ids)}catch{failed=true}finally{IDBObjectStore.prototype.put=put}
          const after=await snapshotAllStores();const unchanged=JSON.stringify(before)===JSON.stringify(after);
          await performReset({test:true});const kept=(await readAll('petGiftDiscoveries')).length===3;
          await performReset({hideSamples:true});const hiddenKept=(await readAll('petGiftDiscoveries')).length===3;
          await performReset({student:true});const empty=(await readAll('petGiftDiscoveries')).length===0;
          return {failed,unchanged,kept,hiddenKept,empty};
        }""")
        self.assertEqual(r,dict(failed=True,unchanged=True,kept=True,hiddenKept=True,empty=True))
    def test_real_parent_discovery_and_child_cannot_choose_time_or_item(self):
        self.start()
        r=self.page.evaluate("""async()=>{
          await runnerTransaction(['petGiftStates','petTransactions','coinSpends','petStates'],(tx,d)=>{const settled=Date.now()-5000;for(const p of d.petStates)tx.objectStore('petStates').put({...p,pets:Object.fromEntries(Object.entries(p.pets).map(([id,pet])=>[id,{...pet,updatedAt:settled,strokeDay:Math.floor((settled+32400000)/86400000)}]))});const at=new Date(settled-5000).toISOString();for(const name of ['petTransactions','coinSpends'])for(const t of d[name].filter(t=>t.game==='pet'))tx.objectStore(name).put({...t,at});const m=d.petGiftStates[0];m.high=settled;m.lease={owner:formalPet.owner,observedAt:m.high,until:Date.now()+15000};m.days={};tx.objectStore('petGiftStates').put(m)});
          const random=Math.random;Math.random=()=>0;let a;try{a=await gift('heartbeat')}finally{Math.random=random}
          let rejected=0;for(const action of ['force','configure','simulate','grant','reset'])try{await gift(action,{giftId:'gift_crown',profile:'test',now:0})}catch{rejected++}
          const rows=await readAll('petGiftDiscoveries'),again=await gift('heartbeat');
          const backup=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:backup});
          return {n:a.added.length,again:again.added.length,rejected,profiles:[...new Set(rows.map(f=>f.profile))],hidden:!JSON.stringify(a).includes('gift_macaron')};
        }""")
        self.assertEqual(r,dict(n=5,again=0,rejected=5,profiles=['student'],hidden=True))
    def test_v11_all_nineteen_store_contents_survive_upgrade(self):
        import subprocess
        old=subprocess.check_output(['git','show','df1b3b16956e35599fc5f9847fdbf4380c5c8f78:index.html'],cwd=formal.base.ROOT,text=True)
        self.page.route('**/v11-migration.html',lambda route:route.fulfill(status=200,content_type='text/html',body=old))
        self.page.evaluate("async()=>{db.close();await new Promise((resolve,reject)=>{const q=indexedDB.deleteDatabase(DB_NAME);q.onsuccess=resolve;q.onerror=()=>reject(q.error)})}")
        self.page.goto(self.url.replace('/index.html','/v11-migration.html'));self.ready()
        r=self.page.evaluate("""async()=>{
          const names=[...db.objectStoreNames];if(names.length!==19)throw new Error('expected v11');
          await new Promise((resolve,reject)=>{const tx=db.transaction(names,'readwrite');for(const name of names){const store=tx.objectStore(name);if(name==='petStates')store.put({schemaVersion:1,profile:'student',epoch:crypto.randomUUID(),selectedPetId:null,pets:{}});else {const row={syntheticMigration:true};row[store.keyPath]='synthetic-'+name;if(store.autoIncrement)delete row[store.keyPath];store.put(row);}}tx.oncomplete=resolve;tx.onabort=()=>reject(tx.error)});
          const before=await snapshotAllStores();db.close();const g=await import('/pet/gift-formal.js');
          const newer=await new Promise((resolve,reject)=>{const q=indexedDB.open(DB_NAME,12);q.onupgradeneeded=()=>g.upgrade(q.result,q.transaction);q.onsuccess=()=>resolve(q.result);q.onerror=()=>reject(q.error)});
          const after=await new Promise((resolve,reject)=>{const tx=newer.transaction(names,'readonly'),requests=names.map(n=>[n,tx.objectStore(n).getAll()]);tx.oncomplete=()=>resolve(Object.fromEntries(requests.map(([n,q])=>[n,q.result])));tx.onabort=()=>reject(tx.error)});
          const total=newer.objectStoreNames.length;newer.close();return {unchanged:names.every(n=>JSON.stringify(before[n])===JSON.stringify(after[n])),old:names.length,total};
        }""")
        self.assertEqual(r,dict(unchanged=True,old=19,total=22))
    def test_other_tab_open_sync_and_fixed_bulk_targets(self):
        self.start();self.seed()
        second=self.context.new_page();second.goto(self.url);second.wait_for_function('appReady')
        second.evaluate("async()=>{await navigate('pet');}")
        second.wait_for_function("formalPet?.epoch && formalPet.frame.contentDocument.querySelector('#gift-chest')?.hidden===false")
        ids=self.page.evaluate("()=>gift('snapshot')")['ids']
        r=second.evaluate("async ids=>connectFormalPet(formalPet.frame.contentWindow).gift('open',ids.slice(0,1))",ids)
        self.assertEqual(r['meta']['unopened'],2)
        self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#gift-chest-count').textContent==='2'")
        one=self.page.evaluate("ids=>gift('open',ids)",ids)
        self.assertEqual(one['result']['groups'][0]['count'],2)
        self.assertFalse(one['result']['groups'][0]['isNew'])
        self.page.evaluate("formalPet.frame.contentWindow.dispatchEvent(new Event('pageshow'))")
        self.page.frame_locator('iframe').locator('#gift-chest').wait_for(state='hidden')
        self.assertEqual(len(self.page.evaluate("()=>gift('pending')")['rows']),2)
        second.close()
    def test_capture_formal_results_book_completion_and_restore_preview(self):
        # Fixed screenshot fixtures; natural parent draws are tested separately.
        self.page.evaluate('()=>{Math.random=()=>.999999}')
        self.start();self.seed()
        output=Path('/tmp/pet-gift-formal-captures');output.mkdir(exist_ok=True)
        frame=self.page.frame_locator('iframe')
        frame.locator('#sprite').wait_for(state='visible')
        self.page.evaluate("async()=>{const r=await gift('load');r.added=[{id:'synthetic-marker',petId:'shiba',mode:'active'}];formalPet.frame.contentWindow.dispatchEvent(new CustomEvent('gift-saved',{detail:r}))}")
        frame.locator('.gift-marker').wait_for();self.page.screenshot(path=str(output/'discovery.png'),full_page=True)
        frame.locator('#gift-inbox').click();frame.get_by_role('button',name='開ける',exact=True).first.click();frame.locator('.gift-card h3').wait_for()
        self.page.screenshot(path=str(output/'single.png'),full_page=True);frame.locator('#gift-close').click()
        frame.locator('#gift-inbox').click();frame.get_by_role('button',name='まとめて開ける（2個）').click();frame.locator('.gift-card h3').wait_for()
        self.page.screenshot(path=str(output/'bulk.png'),full_page=True);frame.locator('#gift-close').click()
        frame.locator('#gift-book').click();frame.locator('progress').last.wait_for();self.page.screenshot(path=str(output/'book.png'),full_page=True);frame.locator('#gift-close').click()
        self.page.evaluate("""async()=>{
          const test={profile:'test',epoch:null};await petOp('load',null,null,null,test);for(const [i,id] of ['shiba','sloth','bear'].entries())await petOp(i?'adopt':'adopt-free',id,null,crypto.randomUUID(),test);
          const {GIFTS}=await import('/pet/gift-config.js?v=1.7.85');
          await runnerTransaction(['petStates','petGiftStates','petGiftDiscoveries','petTransactions','coinSpends'],(tx,d)=>{
            const p=d.petStates.find(p=>p.profile==='test'),now=Date.now(),start=now-7*86400000,m=giftContract.initial('test',p.epoch,now);m.seen=GIFTS.map(g=>g.id);m.unopened=25;
            for(const name of ['petTransactions','coinSpends'])for(const t of d[name].filter(t=>t.profile==='test'&&t.game==='pet'))tx.objectStore(name).put({...t,at:new Date(start-86400000).toISOString()});
            GIFTS.forEach((g,i)=>tx.objectStore('petGiftDiscoveries').put({id:crypto.randomUUID(),profile:'test',giftId:g.id,petId:g.exclusive||'shiba',level:1,at:start+Math.floor(i/5)*86400000+i%5,mode:'active',opened:0}));tx.objectStore('petGiftStates').put(m);
          });profile='test';await navigate('pet');
        }""")
        self.page.wait_for_function("formalPet?.epoch && formalPet.frame.contentDocument.querySelector('#gift-chest-count')?.textContent==='25'")
        frame.locator('#gift-inbox').click();frame.get_by_role('button',name='まとめて開ける（25個）').click();frame.get_by_role('heading',name='25種類コンプリート！ おめでとう！').wait_for();frame.locator('.gift-card h3').first.wait_for()
        self.page.screenshot(path=str(output/'complete.png'),full_page=True);frame.locator('#gift-close').click()
        backup=self.page.evaluate("async()=>{const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data});return {backupFormat:BACKUP_FORMAT,backupVersion:12,data}}")
        self.page.locator('#open-admin').click()
        if not self.page.locator('#admin-backup-group').evaluate('e=>e.open'):self.page.locator('#admin-backup-group > summary').click()
        self.page.locator('#toggle-backup').click()
        with self.page.expect_download() as event:self.page.locator('#backup-export').click()
        backup=json.loads(Path(event.value.path()).read_text())
        self.assertEqual(backup['backupVersion'],12);self.assertEqual(len(backup['data']['petGiftDiscoveries']),28)
        for version,name in [(12,'backup-preview'),(11,'legacy-warning')]:
            backup['backupVersion']=version
            self.page.locator('#backup-file').set_input_files({'name':f'synthetic-v{version}.json','mimeType':'application/json','buffer':json.dumps(backup).encode()})
            self.page.wait_for_function("document.querySelector('#backup-preview').textContent.startsWith('検査OK')")
            self.page.locator('#backup-preview').scroll_into_view_if_needed();self.page.screenshot(path=str(output/(name+'.png')),full_page=True)
    def test_queued_heartbeats_keep_observation_during_long_open(self):
        self.start()
        r=self.page.evaluate("""async()=>{
          await gift('heartbeat');const random=Math.random;Math.random=()=>0;
          try{
            const blocker=new Promise((resolve,reject)=>{const tx=db.transaction(['petGiftStates'],'readwrite'),store=tx.objectStore('petGiftStates'),until=Date.now()+17000;const loop=()=>{const q=store.get('student');q.onsuccess=()=>{if(Date.now()<until)loop()}};loop();tx.oncomplete=resolve;tx.onabort=()=>reject(tx.error)});
            const observations=[];const timer=setInterval(()=>observations.push(gift('heartbeat')),5000);
            await blocker;clearInterval(timer);const reports=await Promise.all(observations);await gift('heartbeat');
            const rows=await readAll('petGiftDiscoveries');return {n:rows.length,modes:[...new Set(rows.map(f=>f.mode))],reports:reports.length};
          }finally{Math.random=random}
        }""")
        self.assertGreaterEqual(r['reports'],3);self.assertEqual(r['n'],5);self.assertEqual(r['modes'],['active'])
    def test_async_gift_restore_failure_rolls_back_all_stores(self):
        self.start();self.seed()
        result=self.page.evaluate("""async()=>{
          closeFormalPet();await runnerTransaction(['petGiftStates'],()=>{});
          const before=await snapshotAllStores(),put=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(v){const r=put.call(this,v);if(this.name==='petGiftDiscoveries')this.add(v);return r;};
          let failed=false;try{await replaceAllStores(before)}catch{failed=true}finally{IDBObjectStore.prototype.put=put}
          const after=await snapshotAllStores();return {failed,unchanged:JSON.stringify(before)===JSON.stringify(after)};
        }""")
        self.assertEqual(result,dict(failed=True,unchanged=True))
    def test_formal_save_retry_preserves_box_and_focus_after_last_open(self):
        self.start();self.seed(1);frame=self.page.frame_locator('iframe')
        frame.locator('#gift-chest').click()
        self.page.evaluate("()=>{window.originalGiftAdd=IDBObjectStore.prototype.add;IDBObjectStore.prototype.add=function(v){if(this.name==='petGiftResults')throw new Error('synthetic write failure');return originalGiftAdd.call(this,v)}}")
        frame.get_by_role('button',name='開ける',exact=True).click();frame.locator('#gift-dialog-retry').wait_for(state='visible')
        self.assertEqual(frame.locator('#gift-chest-count').inner_text(),'1')
        self.page.evaluate('()=>{IDBObjectStore.prototype.add=originalGiftAdd}')
        frame.locator('#gift-dialog-retry').click();frame.locator('.gift-card h3').wait_for()
        frame.locator('#gift-chest').wait_for(state='hidden');frame.locator('#gift-close').click()
        # Closing acknowledges the result in IndexedDB before restoring focus.
        expect(frame.locator('#gift-dialog')).to_be_hidden()
        expect(frame.locator('#gift-inbox')).to_be_focused()
    def test_maximum_restored_open_time_cannot_create_invalid_timestamp(self):
        self.start();self.seed(2)
        result=self.page.evaluate("""async()=>{
          const ids=(await gift('snapshot')).ids;await gift('open',ids.slice(0,1));closeFormalPet();await runnerTransaction(['petGiftStates'],()=>{});
          await runnerTransaction(['petGiftStates','petGiftDiscoveries','petGiftResults'],(tx,d)=>{
            for(const m of d.petGiftStates)if(m.profile==='student')tx.objectStore('petGiftStates').put({...m,lastOpen:8640000000000000});
            for(const f of d.petGiftDiscoveries)if(f.opened)tx.objectStore('petGiftDiscoveries').put({...f,openedAt:8640000000000000});
            for(const r of d.petGiftResults)tx.objectStore('petGiftResults').put({...r,at:8640000000000000});
          });
          const before=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:before});
          const p=before.petStates.find(p=>p.profile==='student');let refused=false;
          try{await giftContract.operate(db,{profile:p.profile,epoch:p.epoch,owner:crypto.randomUUID()},()=>true,'open',ids.slice(1),true)}catch{refused=true}
          return {refused,unchanged:JSON.stringify(before)===JSON.stringify(await snapshotAllStores())};
        }""")
        self.assertEqual(result,dict(refused=True,unchanged=True))
