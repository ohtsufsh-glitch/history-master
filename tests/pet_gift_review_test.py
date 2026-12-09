"""PR184 final review: real parent clock/backup and exact export capacity.
All fixtures and downloads are synthetic and isolated to temporary contexts.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import pet_gift_formal_test as gifts
import pet_formal_test as formal

BRIDGE="""()=>{
  const b=connectFormalPet(formalPet.frame.contentWindow);
  window.reviewCare=(action,id=null,target=null)=>b.transact(action,id,0,0,target,crypto.randomUUID());
  window.reviewGift=(action,arg)=>b.gift(action,arg);
  window.reviewSetClock=at=>{window.reviewRealNow??=Date.now;window.reviewNow=at;Date.now=()=>reviewNow};
  window.reviewRestoreClock=()=>{if(window.reviewRealNow)Date.now=reviewRealNow};
}"""

class GiftReviewTest(unittest.TestCase):
    setUpClass=classmethod(formal.FormalPetTest.setUpClass.__func__)
    tearDownClass=classmethod(formal.FormalPetTest.tearDownClass.__func__)
    setUp=formal.FormalPetTest.setUp
    tearDown=formal.FormalPetTest.tearDown
    ready=formal.FormalPetTest.ready
    install=formal.FormalPetTest.install

    def boot(self,page=None):
        page=page or self.page
        page.evaluate("async()=>{profile='test';await navigate('pet')}")
        page.wait_for_function("formalPet?.epoch&&formalPet.frame.contentDocument.querySelector('#gift-book')?.onclick&&formalPet.frame.contentDocument.querySelector('#save-status')?.textContent===''")
        page.evaluate(BRIDGE)

    def download(self,name):
        with self.page.expect_download(timeout=60000) as event:
            self.page.evaluate('()=>exportBackup()')
        target=Path(self.temp)/name;event.value.save_as(target)
        return target

    def restore(self,path):
        self.page.evaluate("async()=>{if(document.querySelector('#admin').classList.contains('hidden'))await navigate('admin');document.querySelector('#admin-backup-group').open=true;document.querySelector('#backup-panel').classList.remove('hidden')}")
        self.page.locator('#backup-file').set_input_files(str(path))
        self.page.wait_for_function("name=>{const t=document.querySelector('#backup-preview').textContent;return t.startsWith('検査OK')&&t.includes(name)}",arg=path.name,timeout=60000)
        self.page.locator('#backup-restore').click()
        self.page.wait_for_function('!backingUp&&pendingRestore===null',timeout=60000)

    def setup_temp(self):
        temporary=tempfile.TemporaryDirectory(prefix='pet-review-');self.addCleanup(temporary.cleanup);self.temp=temporary.name

    def assert_clock(self):
        result=self.page.evaluate("""async()=>{const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data:d});
          const p=d.petStates.find(p=>p.profile==='test'),m=d.petGiftStates.find(m=>m.profile==='test');
          return {aligned:m.high>=Math.max(...Object.values(p.pets).map(p=>p.updatedAt)),valid:d.petGiftDiscoveries.every(f=>f.at>=Date.parse(d.petTransactions.find(t=>t.profile===f.profile&&t.petId===f.petId&&t.action!=='buy').at)),high:m.high,finds:d.petGiftDiscoveries.length};}""")
        self.assertTrue(result['aligned']);self.assertTrue(result['valid']);return result

    def test_future_clock_rollback_multitab_adoption_and_actual_roundtrip(self):
        self.setup_temp();self.install();self.boot()
        wall=self.page.evaluate('Date.now()');future=wall+3*86400000
        self.page.evaluate("async t=>{reviewSetClock(t);await reviewCare('adopt-free','shiba')}",wall)
        other=self.context.new_page();other.goto(self.url);other.wait_for_function('appReady');self.boot(other)
        other.evaluate("async t=>{reviewSetClock(t);const r=Math.random;Math.random=()=>.999999;try{await reviewCare('buy','meal','shiba')}finally{Math.random=r}}",future)
        # Both windows return to the real clock; care must remain monotonic.
        self.page.evaluate("async t=>{reviewSetClock(t);await reviewCare('adopt','bear')}",wall)
        other.evaluate("async t=>{reviewSetClock(t);await reviewCare('adopt','sloth');await reviewCare('stroke',null,'shiba')}",wall)
        before=self.assert_clock();self.assertGreaterEqual(before['high'],future)
        self.assertEqual(other.evaluate("async()=>{const p=(await readAll('petStates')).find(p=>p.profile==='test');return p.pets.shiba.strokes}"),0)
        # Backward heartbeats cannot draw or renew a lease.
        self.page.evaluate("()=>reviewGift('heartbeat')");other.evaluate("()=>reviewGift('heartbeat')")
        self.assertEqual(self.assert_clock()['finds'],before['finds'])
        self.page.evaluate("async t=>{reviewSetClock(t);const r=Math.random;let i=0;Math.random=()=>[0,.999,.5][i++%3];try{await reviewGift('heartbeat')}finally{Math.random=r}}",future+1000)
        other.evaluate("async t=>{reviewSetClock(t);await reviewGift('heartbeat');await reviewCare('buy','ball','bear')}",future+1000)
        lease=self.page.evaluate("async()=>JSON.stringify((await readAll('petGiftStates')).find(m=>m.profile==='test').lease)")
        other.evaluate("()=>reviewGift('heartbeat')")
        self.assertEqual(other.evaluate("async()=>JSON.stringify((await readAll('petGiftStates')).find(m=>m.profile==='test').lease)"),lease)
        self.page.evaluate("async t=>{reviewSetClock(t);const r=Math.random;let i=0;Math.random=()=>[0,.999,.5][i++%3];try{await reviewGift('heartbeat');await reviewGift('heartbeat')}finally{Math.random=r}}",future+6000)
        counts=self.page.evaluate("async()=>{const rows=(await readAll('petGiftDiscoveries')).filter(f=>f.profile==='test');return {active:rows.filter(f=>f.mode==='active').length,inactive:rows.filter(f=>f.mode==='inactive').length,newPets:rows.filter(f=>f.petId!=='shiba').length}}")
        self.assertEqual(counts,dict(active=5,inactive=2,newPets=7));self.assert_clock()
        self.page.evaluate('()=>reviewRestoreClock()');other.evaluate('()=>reviewRestoreClock()');other.close()
        path=self.download('clock-v12.json');self.restore(path);self.assert_clock()

    def test_future_care_v11_upgrade_and_legacy_restore_roundtrips(self):
        self.setup_temp()
        old=subprocess.check_output(['git','show','df1b3b16956e35599fc5f9847fdbf4380c5c8f78:index.html'],cwd=formal.base.ROOT,text=True)
        self.page.evaluate("async()=>{db.close();await new Promise((r,j)=>{const q=indexedDB.deleteDatabase(DB_NAME);q.onsuccess=r;q.onerror=()=>j(q.error)})}")
        self.page.route('**/review-v11.html',lambda route:route.fulfill(status=200,content_type='text/html',body=old))
        self.page.goto(self.url.replace('/index.html','/review-v11.html'));self.ready()
        future=self.page.evaluate("""async()=>{const wall=Date.now(),future=wall+3*86400000,real=Date.now,s={profile:'test',epoch:null};
          const op=(action,id=null,target=null)=>runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays'],(tx,d)=>petContract.apply(tx,d,s,{action,id,target,transactionId:crypto.randomUUID()},availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'test'))).then(r=>{s.epoch=r.record.epoch;return r});
          await op('load');await op('adopt-free','shiba');Date.now=()=>future;try{await op('buy','meal','shiba')}finally{Date.now=real}return future;}""")
        legacy=self.download('future-v11.json')
        self.page.goto(self.url);self.ready();self.assertEqual(self.page.evaluate('db.version'),12)
        self.boot();self.assertGreaterEqual(self.assert_clock()['high'],future)
        self.page.evaluate("()=>reviewCare('adopt','bear')");self.assert_clock()
        migrated=self.download('upgraded-v12.json');self.restore(migrated);self.assert_clock()
        self.restore(legacy);self.boot();self.assertGreaterEqual(self.assert_clock()['high'],future)
        self.page.evaluate("()=>reviewCare('adopt','sloth')");self.assert_clock()
        restored=self.download('legacy-restored-v12.json');self.restore(restored);self.assert_clock()

    def test_v12_restores_care_floor_above_old_gift_high(self):
        self.setup_temp();self.install();self.boot()
        wall=self.page.evaluate('Date.now()');future=wall+4*86400000
        self.page.evaluate("async t=>{await reviewCare('adopt-free','shiba');reviewSetClock(t);const r=Math.random;Math.random=()=>.999999;try{await reviewCare('buy','meal','shiba')}finally{Math.random=r;reviewRestoreClock()}}",future)
        exported=self.download('future-good.json');backup=json.loads(exported.read_text())
        # Valid fixture representing the pre-review v12 migration/restore state.
        for m in backup['data']['petGiftStates']:
            if m['profile']=='test':m['high']=wall;m['days']={}
        old=Path(self.temp)/'old-v12-future-care.json';old.write_text(json.dumps(backup,ensure_ascii=False,indent=2))
        self.restore(old);self.boot();self.assertGreaterEqual(self.assert_clock()['high'],future)
        self.page.evaluate("()=>reviewCare('adopt','bear')");self.assert_clock()
        actual=self.download('fixed-v12.json');self.restore(actual);self.assert_clock()
    def test_exact_export_capacity_unopened_opened_mixed_and_pending_stress(self):
        self.setup_temp();self.install()
        self.page.evaluate("""()=>{
          window.reviewDigest=async d=>{
            const normalized={...d,petStates:d.petStates.map(({epoch,...p})=>p),petGiftStates:d.petGiftStates.map(({epoch,high,days,lease,...m})=>m)};
            const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(normalized)));
            return [...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join('');
          };
        }""")
        results=[]
        for years,condition in [(y,c) for y in [1,5,10] for c in ['unopened','opened','mixed']]+[(10,'all_pending_individual'),(10,'all_pending_individual_large_learning')]:
            print(f'capacity {years}y {condition}',flush=True)
            stats=self.page.evaluate("""async ({years,condition})=>{
              closeFormalPet();const data=plushFixture([]),now=Date.now(),day=86400000,end=Math.floor((now+32400000)/day)*day-32400000,start=end-years*365*day;
              const {initialCare}=await import('/pet/care.js?v=1.7.85'),{reveal}=await import('/pet/gift-opening.js?v=1.7.85');
              // Existing learning: 2,000 answers (20,000 in the extra stress),
              // with progress/cards/sessions/rewards/review events retained.
              const templates=data.answers;data.answers=[];
              for(const profile of ['student','test']){
                const template=templates.find(a=>a.profile===profile);
                for(let i=0;i<(condition.endsWith('large_learning')?10000:1000);i++)data.answers.push({...template,id:data.answers.length+1});
                const p=petContract.emptyState(profile),{coins,...care}=initialCare(now);p.pets={shiba:{...care,petId:'shiba'}};p.selectedPetId='shiba';data.petStates.push(p);
                const id=crypto.randomUUID(),at=new Date(start-day).toISOString();data.petTransactions.push({id,profile,game:'pet',action:'adopt-free',petId:'shiba',itemId:null,amount:0,at});data.coinSpends.push({id,profile,game:'pet',amount:0,at});
                const m=giftContract.initial(profile,p.epoch,now,p);m.seen=['gift_macaron'];m.unopened=years*365*7;
                for(let d=0;d<years*365;d++)for(let k=0;k<7;k++){
                  const i=d*7+k,at=start+d*day+12*3600000+k,f={id:crypto.randomUUID(),profile,giftId:'gift_macaron',petId:'shiba',level:1,at,mode:k<5?'active':'inactive',opened:0};
                  const j=Math.floor((at+32400000)/day);if(j>=Math.floor((now+32400000)/day)-1){const used=m.days[j]??={active:0,inactive:0};used[f.mode]++;}
                  if(condition==='opened'||condition.startsWith('all_pending_individual')||condition==='mixed'&&i%3!==0){
                    const receipt=reveal(m,[f],at+1000,crypto.randomUUID(),profile);m.lastOpen=receipt.at;
                    if(condition.startsWith('all_pending_individual')||condition==='mixed'&&i%3===2)data.petGiftResults.push(receipt);
                  }
                  data.petGiftDiscoveries.push(f);
                }data.petGiftStates.push(m);
              }
              validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data});await replaceAllStores(data);
              const saved=await snapshotAllStores();window.reviewExpectedDigest=await reviewDigest(saved);
              const expectedBytes=new Blob([JSON.stringify({backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,exportedAt:new Date().toISOString(),data:saved},null,2)]).size;
              window.reviewActualBytes=null;window.reviewIndent=null;window.reviewURLs=0;
              const stringify=JSON.stringify,create=URL.createObjectURL;
              window.reviewRestoreExportMonitor=()=>{JSON.stringify=stringify;URL.createObjectURL=create};
              JSON.stringify=function(o,replacer,space){const text=stringify.call(this,o,replacer,space);if(o?.backupFormat===BACKUP_FORMAT){reviewActualBytes=new TextEncoder().encode(text).length;reviewIndent=space;window.reviewOversizeText=reviewActualBytes>40*1024*1024?text:null}return text};
              URL.createObjectURL=function(blob){reviewURLs++;return create.call(this,blob)};
              return {years,condition,expectedBytes,finds:saved.petGiftDiscoveries.length,opened:saved.petGiftDiscoveries.filter(f=>f.opened).length,unopened:saved.petGiftStates.reduce((n,m)=>n+m.unopened,0),receipts:saved.petGiftResults.length,answers:saved.answers.length};
            }""",dict(years=years,condition=condition))
            if stats['expectedBytes']<=40*1024*1024:
                path=self.download(f'{years}-{condition}.json')
                stats['downloadBytes']=path.stat().st_size
                self.assertEqual(path.stat().st_size,stats['expectedBytes'])
                actual=self.page.evaluate('()=>({bytes:reviewActualBytes,indent:reviewIndent,urls:reviewURLs})')
                self.page.evaluate('()=>reviewRestoreExportMonitor()')
                self.assertEqual(actual,dict(bytes=stats['expectedBytes'],indent=2,urls=1))
                self.restore(path)
                check=self.page.evaluate("""async()=>{const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data});return {same:(await reviewDigest(data))===reviewExpectedDigest,stores:Object.keys(data).length}}""")
                self.assertEqual(check,dict(same=True,stores=22));stats['exportRestore']='success'
            else:
                self.page.evaluate('()=>exportBackup()')
                actual=self.page.evaluate('()=>({bytes:reviewActualBytes,indent:reviewIndent,urls:reviewURLs})')
                self.page.evaluate('()=>reviewRestoreExportMonitor()')
                self.assertEqual(actual,dict(bytes=stats['expectedBytes'],indent=2,urls=0))
                self.assertTrue(self.page.evaluate('async()=>await reviewDigest(await snapshotAllStores())===reviewExpectedDigest'))
                # Feed the exact serializer output to preview as a synthetic
                # oversized input; export itself created no download URL.
                with self.page.expect_download(timeout=60000) as event:
                    self.page.evaluate("()=>{const url=URL.createObjectURL(new Blob([reviewOversizeText],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='synthetic-overlimit.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}")
                oversized=Path(self.temp)/'synthetic-overlimit.json';event.value.save_as(oversized)
                self.page.evaluate("async()=>{if(document.querySelector('#admin').classList.contains('hidden'))await navigate('admin');document.querySelector('#admin-backup-group').open=true;document.querySelector('#backup-panel').classList.remove('hidden')}")
                self.page.locator('#backup-file').set_input_files(str(oversized))
                self.page.wait_for_function("document.querySelector('#backup-preview').textContent.includes('40MB以下')")
                self.assertTrue(self.page.locator('#backup-restore').is_hidden())
                self.assertTrue(self.page.evaluate('async()=>pendingRestore===null&&(await reviewDigest(await snapshotAllStores()))===reviewExpectedDigest'))
                stats['exportRestore']='blocked_over_40MiB_data_unchanged'
            stats['serializedBytes']=actual['bytes']
            print(f"capacity bytes={stats['serializedBytes']} status={stats['exportRestore']}",flush=True)
            results.append(stats)
        browser=os.environ.get('PET_BROWSER','chromium')
        Path(f'/tmp/pet-gift-review-capacity-{browser}.json').write_text(json.dumps(results,indent=2)+'\n')
        # Report any size problem rather than raising/changing the existing limit.
        self.assertEqual(len(results),11)
        for row in results[:9]:self.assertEqual(row['exportRestore'],'success')
        self.assertEqual(results[6]['finds'],51100)
