"""PR #196 review: isolated synthetic records; both browser engines run these tests."""
import json
import unittest
import question_import_test as base


class QuestionImportReviewTest(unittest.TestCase):
    setUpClass = classmethod(base.QuestionImportTest.setUpClass.__func__)
    tearDownClass = classmethod(base.QuestionImportTest.tearDownClass.__func__)
    tearDown = base.QuestionImportTest.tearDown

    def setUp(self):
        base.QuestionImportTest.setUp(self)
        self.page.set_default_timeout(10000)
        self.page.evaluate('''()=>{
          window.reviewRow=async(q,edits={})=>({...exportableQuestion(q),...edits,baseRevision:questionRevision(q),baseHash:await sha256Text(questionFingerprintSource(q))});
          window.reviewFile=rows=>({questionImportFormat:'history-master-question-import',formatVersion:1,schemaVersion:1,questions:rows});
          window.reviewPlan=async(rows,stored,settings=[])=>planQuestionImport(validateQuestionImportFile(reviewFile(rows),true),stored,settings);
        }''')

    def upload(self, name='approved.json', identity='SYN-NEW'):
        rows=self.page.evaluate('''id=>[ {...exportableQuestion(importedQuestions[0]),id,question:'合成の新規問題 '+id} ]''',identity)
        self.page.locator('#import-file').set_input_files({'name':name,'mimeType':'application/json','buffer':json.dumps({'schemaVersion':1,'questions':rows}).encode()})
        self.page.wait_for_function('name=>pendingQuestionUpdate?.fileName===name',arg=name)

    def open_import(self):
        if self.page.locator('#open-admin').is_visible():
            self.page.locator('#open-admin').click()
        self.page.locator('#toggle-import').click()

    def delay_save(self):
        self.page.evaluate('''()=>{
          window.reviewWrites=0;window.reviewPlans=0;window.reviewMessages=[];
          const planner=planQuestionImport,writer=writeQuestionUpdatePlan;
          planQuestionImport=async(...args)=>{if(updatingQuestions){reviewPlans++;await new Promise(r=>window.releaseReview=r);}return planner(...args);};
          writeQuestionUpdatePlan=async(...args)=>{reviewWrites++;return writer(...args);};
          confirm=message=>{reviewMessages.push(message);return true;};
          void applyQuestionUpdate();
        }''')
        self.page.wait_for_function('typeof releaseReview==="function"')
        self.assertTrue(self.page.locator('#import-file').is_disabled())
        self.assertTrue(self.page.locator('#import-apply').is_disabled())

    def test_save_target_is_fixed_before_await_and_rechecked(self):
        for event in [True,False,"generation","approved"]:
            self.page.reload();self.page.wait_for_function('appReady')
            self.open_import();self.upload();self.delay_save()
            self.page.evaluate('''event=>{
              if(typeof event==='boolean'){
                const dt=new DataTransfer();dt.items.add(new File(['{}'],'different.json',{type:'application/json'}));
                $('import-file').files=dt.files;
              }
              if(event===true)$('import-file').dispatchEvent(new Event('change'));
              if(event==='generation')questionImportGeneration++;
              if(event==='approved')pendingQuestionUpdate={...pendingQuestionUpdate};
              void applyQuestionUpdate();releaseReview();
            }''',event)
            self.page.wait_for_function('!updatingQuestions')
            self.assertEqual(self.page.evaluate('[reviewWrites,reviewPlans,reviewMessages.length]'),[0,1,0])
            self.assertIsNone(self.page.evaluate("readOne('questions','SYN-NEW')"))
            self.assertFalse(self.page.locator('#import-file').is_disabled())
            self.assertFalse(self.page.locator('#import-apply').is_disabled())
            self.assertIn('選び直',self.page.locator('#import-preview').inner_text())

    def test_double_press_filename_cancel_and_retry_unlock(self):
        self.open_import();self.upload('explicit-filename.json');self.delay_save()
        self.page.evaluate('void applyQuestionUpdate(); releaseReview()')
        self.page.wait_for_function('!updatingQuestions')
        self.assertEqual(self.page.evaluate('[reviewWrites,reviewPlans]'),[1,1])
        self.assertIn('explicit-filename.json',self.page.evaluate('reviewMessages[0]'))
        self.assertIsNotNone(self.page.evaluate("readOne('questions','SYN-NEW')"))
        # Restore the planner, then a cancelled confirmation leaves the inspected file usable.
        self.page.reload();self.page.wait_for_function('appReady');self.open_import();self.upload('cancel.json','SYN-CANCEL')
        self.page.evaluate('''()=>{window.cancelMessages=[];confirm=m=>{cancelMessages.push(m);return false;};void applyQuestionUpdate();}''')
        self.page.wait_for_function('!updatingQuestions')
        self.assertIsNone(self.page.evaluate("readOne('questions','SYN-CANCEL')"))
        self.assertFalse(self.page.locator('#import-file').is_disabled())
        self.assertFalse(self.page.locator('#import-apply').is_disabled())
        self.assertEqual(self.page.evaluate('pendingQuestionUpdate.fileName'),'cancel.json')
        self.page.evaluate('confirm=()=>true;void applyQuestionUpdate()')
        self.page.wait_for_function('!updatingQuestions')
        self.assertIsNotNone(self.page.evaluate("readOne('questions','SYN-CANCEL')"))

    def test_busy_export_discards_uninspected_file_and_old_preview(self):
        self.open_import();self.upload()
        self.page.evaluate('''()=>{
          updatingQuestions=true;
          const dt=new DataTransfer();dt.items.add(new File(['{}'],'uninspected.json'));$('import-file').files=dt.files;
          void previewQuestionUpdate();updatingQuestions=false;
        }''')
        self.assertEqual(self.page.evaluate("[$('import-file').files.length,pendingQuestionUpdate]"),[0,None])
        self.assertTrue(self.page.locator('#import-apply').is_hidden())
        self.assertIn('検査していません',self.page.locator('#import-preview').inner_text())
        self.assertEqual(self.page.locator('#question-update-diffs').inner_text(),'')

    def test_sample_deleted_scopes_and_multiple_matches(self):
        result=self.page.evaluate('''async()=>{
          const old=importedQuestions[0],sample=SAMPLE_QUESTIONS[0];
          const row=await reviewRow(old,exportableQuestion({...sample,id:old.id}));
          const visible=await reviewPlan([row],[old]);
          const hidden=[{id:sample.id,hidden:true}];
          const invisible=await reviewPlan([row],[old],hidden);
          const deleted={...sample,id:'SYN-DELETED',deleted:true};
          const add={...exportableQuestion(deleted),id:'SYN-ADD'};
          const newHidden=await reviewPlan([add],[old,deleted],hidden);
          const multi=await reviewPlan([row,add],[old,deleted],hidden);
          const tx=db.transaction('sampleSettings','readwrite');tx.objectStore('sampleSettings').put(hidden[0]);
          await new Promise((r,j)=>{tx.oncomplete=r;tx.onabort=j;});
          hiddenSampleIds.clear(); // stale cache must not influence the legacy update wrapper
          const legacy=await planQuestionUpdate(validateQuestionUpdateFile(reviewFile([row])&&{questionUpdateFormat:QUESTION_UPDATE_FORMAT,formatVersion:1,schemaVersion:1,questions:[row]}),[old,deleted]);
          return [visible.errors.length,invisible.changes.length,newHidden.duplicates.length,multi.errors.length,multi.changes.length,legacy.changes.length];
        }''')
        self.assertEqual(result,[1,1,1,2,0,1])

    def test_mixed_final_state_duplicates_swaps_and_update_similarity(self):
        result=self.page.evaluate('''async()=>{
          const a=importedQuestions[0],b={...a,id:'SYN-SECOND',q:'合成の別設問'},c={...b,id:'SYN-EXIST-DUP'};
          const ra=await reviewRow(a,exportableQuestion({...b,id:a.id}));
          const rb=await reviewRow(b,exportableQuestion({...a,id:b.id}));
          const swap=await reviewPlan([ra,rb],[a,b]);
          const same=await reviewPlan([ra,await reviewRow(b,{explanation:'変更した解説'})],[a,b]);
          const fresh={...exportableQuestion(b),id:'SYN-FRESH'};
          const mix=await reviewPlan([ra,fresh],[a,b,c]);
          const unconnected={...fresh,id:'SYN-UNRELATED',question:'無関係な合成問題'};
          const unrelated=await reviewPlan([unconnected,{...unconnected,id:'SYN-REPEATED'}],[a,b,c]);
          const near=await reviewPlan([await reviewRow(a,{question:b.q,correctAnswers:['2']})],[a,b]);
          return [swap.changes.length,swap.errors.length,same.errors.length,mix.errors.length,unrelated.additions.length,unrelated.duplicates.length,near.changes.length,near.similar.length];
        }''')
        self.assertEqual(result,[2,0,2,2,1,1,1,1])

    def test_all_row_errors_are_counted_and_preview_never_says_ok(self):
        self.open_import()
        data=self.page.evaluate('''async()=>{
          const q=importedQuestions[0],copy=id=>({...q,id,q:'合成の'+id});
          const extra=['SYN-HASH','SYN-DELETED','SYN-SAME','SYN-UPDATE','SYN-REV'].map(copy);
          extra[1].deleted=true;await saveNewQuestions(extra);await loadImportedQuestions();
          const rows=[{...await reviewRow(extra[4]),baseRevision:99},{...await reviewRow(extra[0]),baseHash:'0'.repeat(64)},
            await reviewRow(copy('SYN-MISSING')),await reviewRow(extra[1]),await reviewRow(SAMPLE_QUESTIONS[0]),
            {...exportableQuestion(q),id:'SYN-INVALID',baseRevision:1},
            {...exportableQuestion(q),id:'SYN-NEW',question:'合成の追加候補'},
            exportableQuestion(extra[2]),await reviewRow(extra[3],{explanation:'合成の修正版'}),
            {...exportableQuestion(q),id:'SYN-DUP'}];
          return reviewFile(rows);
        }''')
        self.page.locator('#import-file').set_input_files({'name':'errors.json','mimeType':'application/json','buffer':json.dumps(data).encode()})
        self.page.wait_for_function('pendingQuestionUpdate?.plan.total===10')
        counts=self.page.evaluate('''()=>{const p=pendingQuestionUpdate.plan;return [p.additions.length,p.changes.length,p.unchanged,p.duplicates.length,p.errors.length,p.total,p.resetCount,p.preserveCount];}''')
        self.assertEqual(counts,[1,1,1,1,6,10,0,1])
        text=self.page.locator('#import-preview').inner_text()
        self.assertNotIn('検査OK',text);self.assertIn('取り込み不可',text)
        for identity in ['SYN-REV','SYN-HASH','SYN-MISSING','SYN-DELETED','SYN-INVALID']:
            self.assertIn(identity,text)
        self.assertTrue(self.page.locator('#import-apply').is_hidden())
        result=self.page.evaluate('''async()=>{const before=await snapshotAllStores();let blocked=false;try{await writeQuestionUpdatePlan(pendingQuestionUpdate.plan)}catch{blocked=true}return [blocked,JSON.stringify(before)===JSON.stringify(await snapshotAllStores())];}''')
        self.assertEqual(result,[True,True])

    def test_mixed_real_synthetic_history_mastery_sessions_awards_coins_and_rollback(self):
        result=self.page.evaluate('''async()=>{
          const original=importedQuestions[0],preserve={...original,id:'SYN-PRESERVE',era:'E02',q:'合成の維持対象'},other={...original,id:'SYN-OTHER',era:'E03',q:'合成の対象外'};
          await saveNewQuestions([preserve,other]);
          const reportHash=await sha256Text(questionFingerprintSource(original));
          const tx=db.transaction([...db.objectStoreNames],'readwrite');
          for(const profile of ['student','test']) {
            tx.objectStore('questionFeedback').put({reportId:profile==='student'?'19600000-0000-4000-8000-000000000001':'19600000-0000-4000-8000-000000000002',questionId:original.id,questionRevision:1,questionHash:reportHash,questionSnapshot:{...exportableQuestion(original),deleted:false},reporterRole:'admin',sourceProfile:profile,category:'other',comment:'公開可能な合成の指摘',createdAt:'2020-01-01T00:00:00.000Z',status:'unreviewed',statusUpdatedAt:'2020-01-01T00:00:00.000Z'});
            for(const q of [original,preserve,other]) {
              tx.objectStore('progress').put({key:`${profile}:${q.id}`,profile,questionId:q.id,revision:1,attempts:2,streak:2,mastered:true,everWrong:false,lastAnsweredAt:'2020-01-01T00:00:00.000Z'});
              for(let attempt=0;attempt<2;attempt++)tx.objectStore('answers').add({profile,questionId:q.id,revision:1,selected:[0],correct:true,at:'2020-01-01T00:00:00.000Z'});
              tx.objectStore('sessions').put({key:`${profile}:${q.era}`,profile,era:q.era,questionId:q.id,revision:1,phase:'question',selected:[0],optionOrder:[0,1]});
            }
            tx.objectStore('awards').put({key:`${profile}:E01`,profile,era:'E01',earnedAt:'2020-01-01T00:00:00.000Z',questionCountAtEarn:CARD_MIN_QUESTIONS});
            for(const q of [original,preserve,other])for(const stage of COIN_STAGES){
              const key=coinClaimKey(profile,q.id,stage),at='2020-01-01T00:00:00.000Z';
              tx.objectStore('coinClaims').put({key,profile,questionId:q.id,stage,source:'reward',claimedAt:at});
              tx.objectStore('coinEvents').put({key,profile,questionId:q.id,stage,amount:COIN_REWARDS.basic[stage],difficulty:'basic',at});
            }
          }
          await new Promise((r,j)=>{tx.oncomplete=r;tx.onabort=j;});
          const before=await snapshotAllStores();
          validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,data:structuredClone(before)});
          await verifyFeedbackHashes(before.questionFeedback);
          const rows=[await reviewRow(original,{question:'合成の改訂設問'}),await reviewRow(preserve,{explanation:'合成の解説変更'}),{...exportableQuestion(other),id:'SYN-ADDITION',question:'合成の追加'}];
          let p=await reviewPlan(rows,before.questions,before.sampleSettings);
          const faulty=structuredClone(p);faulty.additions.push(faulty.additions[0]);
          let failed=false;try{await writeQuestionUpdatePlan(faulty)}catch{failed=true}
          const rolledBack=JSON.stringify(before)===JSON.stringify(await snapshotAllStores());
          await writeQuestionUpdatePlan(p);await loadImportedQuestions();
          const after=await snapshotAllStores();
          validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,data:structuredClone(after)});
          await verifyFeedbackHashes(after.questionFeedback);
          const both=['student','test'].map(profile=>{
            const progress=new Map(after.progress.filter(x=>x.profile===profile).map(x=>[x.questionId,x]));
            return [!!activeProgress(importedQuestions.find(q=>q.id===original.id),progress.get(original.id))?.mastered,
              activeProgress(importedQuestions.find(q=>q.id===preserve.id),progress.get(preserve.id)).mastered,
              !progress.has('SYN-ADDITION'),after.sessions.filter(s=>s.profile===profile).map(s=>s.questionId).sort()];
          });
          const protectedStores=Object.keys(before).filter(k=>!['questions','sessions'].includes(k)).every(k=>JSON.stringify(before[k])===JSON.stringify(after[k]));
          return {balances:await Promise.all(['student','test'].map(p=>getAvailableCoins(p))),failed,rolledBack,both,protectedStores,resets:p.resetCount,preserves:p.preserveCount};
        }''')
        self.assertEqual(result['balances'],[15,15])
        self.assertTrue(result['failed']);self.assertTrue(result['rolledBack']);self.assertTrue(result['protectedStores'])
        self.assertEqual([result['resets'],result['preserves']],[1,1])
        for profile in result['both']:
            self.assertEqual(profile,[False,True,True,['SYN-OTHER','SYN-PRESERVE']])

    def test_save_failure_unlocks_file_and_button_without_partial_writes(self):
        self.open_import();self.upload('failure.json')
        self.page.evaluate("writeQuestionUpdatePlan=async()=>{throw new Error('合成の保存障害')};void applyQuestionUpdate()")
        self.page.wait_for_function('!updatingQuestions')
        self.assertFalse(self.page.locator('#import-file').is_disabled())
        self.assertFalse(self.page.locator('#import-apply').is_disabled())
        self.assertIsNone(self.page.evaluate("readOne('questions','SYN-NEW')"))
        self.assertIsNone(self.page.evaluate('pendingQuestionUpdate'))
        self.assertIn('保存を中止',self.page.locator('#import-preview').inner_text())

    def test_large_image_keys_are_computed_once_per_record(self):
        result=self.page.evaluate("""async()=>{
          const old=importedQuestions[0],src='data:image/png;base64,'+btoa(String.fromCharCode(137,80,78,71,13,10,26,10)+'x'.repeat(48000));
          const rows=Array.from({length:100},(_,i)=>({...exportableQuestion(old),id:'SYN-IMAGE-'+i,question:'合成画像の設問 '+i,image:{src,alt:'合成の大きな画像データ'}}));
          const payload=reviewFile(rows),size=new Blob([JSON.stringify(payload)]).size;
          if(size>8*1024*1024)throw new Error('Test file exceeds limit');
          const original=duplicateQuestionKey;let calls=0;duplicateQuestionKey=q=>{calls++;return original(q)};
          const p=await reviewPlan(rows,[old]);
          return [p.additions.length,p.errors.length,calls<=101+SAMPLE_QUESTIONS.length,size<8*1024*1024];
        }""")
        self.assertEqual(result,[100,0,True,True])
