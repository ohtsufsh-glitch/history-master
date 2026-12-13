"""Image-question compatibility and display. Only generated dummy pixels and synthetic records."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import question_editor_test as editor

PNG="iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAFElEQVR4nGP8/+kSAwwwMSABFA4AZvgCyav+4oQAAAAASUVORK5CYII="
SRC="data:image/png;base64,"+PNG

class QuestionImageTest(unittest.TestCase):
    setUpClass=classmethod(editor.QuestionEditorTest.setUpClass.__func__)
    tearDownClass=classmethod(editor.QuestionEditorTest.tearDownClass.__func__)
    setUp=editor.QuestionEditorTest.setUp
    tearDown=editor.QuestionEditorTest.tearDown
    accept_dialog=editor.QuestionEditorTest.accept_dialog

    def entry(self, identity="TEST-IMAGE-001", image=True, multiple=False):
        q={"id":identity,"eraId":"E01","question":"架空の画像テスト問題",
           "type":"multiple" if multiple else "single",
           "options":[{"id":"A","text":"架空の甲"},{"id":"B","text":"架空の乙"},{"id":"C","text":"架空の丙"}],
           "correctAnswers":["A","B"] if multiple else ["A"],
           "explanation":"学習教材でない自作ダミー。","difficulty":"basic","tag":"culture"}
        if image:q["image"]={"src":SRC,"alt":"淡い黄色のダミー画像","caption":"動作確認"}
        return q

    def test_legacy_single_multiple_and_reject_unsafe_images(self):
        plain=self.page.evaluate("q=>validateImportObject({schemaVersion:1,questions:[q]})[0]",self.entry(image=False))
        self.assertNotIn("image",plain)
        for multiple in [False,True]:
            data=self.page.evaluate("q=>validateImportObject({schemaVersion:1,questions:[q]})[0]",self.entry(multiple=multiple))
            self.assertEqual(data["image"]["alt"],"淡い黄色のダミー画像")
            self.assertEqual(len(data["answers"]),2 if multiple else 1)
        for image in [None,{"src":"https://example.com/a.png","alt":"説明"},
                      {"src":"data:image/svg+xml;base64,AAAA","alt":"説明"},
                      {"src":SRC,"alt":""},{"src":SRC,"alt":"説明","caption":""},
                      {"src":"data:image/png;base64,AAA","alt":"説明"}]:
            q=self.entry();q["image"]=image
            self.assertTrue(self.page.evaluate("q=>{try{validateImportObject({schemaVersion:1,questions:[q]});return false}catch{return true}}",q))

    def test_new_import_zoom_close_no_image_and_failed_decode(self):
        record=self.page.evaluate("""async entry=>{
          const q=validateImportObject({schemaVersion:1,questions:[entry]})[0];
          await saveNewQuestions([q]);await loadImportedQuestions();
          currentQuestion=q;currentEra=q.era;selected=[];optionOrder=[0,1,2];
          currentSession={key:'student:E01',phase:'question'};phase='question';quizReady=true;
          renderQuestion();return await readOne('questions',q.id);
        }""",self.entry())
        self.assertEqual(record["image"]["src"],SRC)
        self.page.locator("#question-image").wait_for(state="visible")
        self.assertTrue(self.page.locator("#choices button").count()>=3)
        for w,h in [(375,667),(390,844),(844,390),(820,1180),(1024,768),(507,768)]:
            self.page.set_viewport_size(dict(width=w,height=h))
            self.assertTrue(self.page.locator("#question-image-open").evaluate("(e)=>e.getBoundingClientRect().right<=innerWidth+1"))
        self.page.locator("#question-image-open").click()
        self.assertTrue(self.page.locator("#question-image-dialog").evaluate("e=>e.open"))
        self.assertEqual(self.page.locator("#question-image-large").get_attribute("alt"),"淡い黄色のダミー画像")
        self.page.locator("#question-image-close").click()
        self.assertFalse(self.page.locator("#question-image-dialog").evaluate("e=>e.open"))
        self.page.evaluate("""()=>{const q={...currentQuestion};delete q.image;currentQuestion=q;renderQuestion();}""")
        self.assertFalse(self.page.locator("#question-image-area").is_visible())
        broken="data:image/png;base64,"+base64.b64encode(base64.b64decode(PNG)[:20]).decode()
        self.page.evaluate("""src=>{currentQuestion={...currentQuestion,image:{src,alt:'テスト画像'}};renderQuestion();}""",broken)
        self.page.wait_for_function("!document.querySelector('#question-image-error').hidden")
        self.assertEqual(self.page.locator("#choices button").count(),3)
        self.page.locator("#choices button").first.click()
        self.assertEqual(self.page.evaluate("selected"),[0])

    def test_update_add_change_remove_progress_policy_and_roundtrip(self):
        result=self.page.evaluate("""async entry=>{
          const q=validateImportObject({schemaVersion:1,questions:[entry]})[0];
          await saveNewQuestions([q]);await loadImportedQuestions();
          // 実際の習得状態を保存し、画像変更後もレコードが維持されるか調べる。
          const record={key:'student:'+q.id,profile:'student',questionId:q.id,revision:1,
            attempts:2,streak:2,mastered:true,everWrong:false,lastAnsweredAt:'2026-01-01T00:00:00.000Z'};
          await new Promise((resolve,reject)=>{
            const tx=db.transaction('progress','readwrite');tx.objectStore('progress').put(record);
            tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);
          });
          const before=await readAll('progress');
          const prepare=async (base,modify,reset=false)=>{
            const a={...exportableQuestion(base),baseRevision:questionRevision(base),baseHash:await sha256Text(questionFingerprintSource(base))};
            modify(a);
            const entries=validateQuestionUpdateFile({questionUpdateFormat:QUESTION_UPDATE_FORMAT,formatVersion:1,schemaVersion:1,questions:[{...a,...(reset?{resetProgressOnImageChange:true}:{})}]});
            const plan=await planQuestionUpdate(entries,await readAll('questions'));
            if(plan.changes.length!==1)throw Error('missing change');
            await writeQuestionUpdatePlan(plan);return {plan:plan.changes[0],saved:await readOne('questions',base.id)};
          };
          const added=await prepare(q,a=>{a.image={src:window.testSrc,alt:'追加した画像'};});
          const changed=await prepare(added.saved,a=>{a.image={...a.image,caption:'説明を変更'};});
          const removed=await prepare(changed.saved,a=>{delete a.image;});
          const flagged=await prepare(removed.saved,a=>{a.image={src:window.testSrc,alt:'別の問題画像'};},true);
          const after=await readAll('progress');
          const backup=JSON.parse(JSON.stringify(await snapshotAllStores()));
          const output=exportableQuestion(flagged.saved);
          return {added:{semantic:added.plan.semanticChange,revision:added.saved.revision},
            changed:{semantic:changed.plan.semanticChange,revision:changed.saved.revision},
            removed:{semantic:removed.plan.semanticChange,hasImage:!!removed.saved.image},
            flagged:{semantic:flagged.plan.semanticChange,revision:flagged.saved.revision},
            progressSame:JSON.stringify(before)===JSON.stringify(after),
            savedProgress:after.find(p=>p.questionId===entry.id),
            oldProgressIsActive:!!activeProgress(flagged.saved,after.find(p=>p.questionId===entry.id)),
            outputImage:output.image?.src===window.testSrc,backupImage:backup.questions.find(x=>x.id===entry.id).image?.src===window.testSrc};
        }""".replace("window.testSrc","'"+SRC+"'"),self.entry(identity="TEST-IMAGE-002",image=False))
        self.assertFalse(result["added"]["semantic"])
        self.assertFalse(result["changed"]["semantic"])
        self.assertFalse(result["removed"]["semantic"])
        self.assertFalse(result["removed"]["hasImage"])
        self.assertTrue(result["flagged"]["semantic"])
        self.assertEqual(result["flagged"]["revision"],2)
        self.assertTrue(result["progressSame"])
        self.assertEqual(result["savedProgress"]["streak"],2)
        self.assertFalse(result["oldProgressIsActive"])
        self.assertTrue(result["outputImage"])
        self.assertTrue(result["backupImage"])


    def test_file_input_import_and_backups_validate_image_and_old_format(self):
        import json
        entry=self.entry(identity="TEST-IMAGE-FILE")
        raw=json.dumps({"schemaVersion":1,"questions":[entry]},ensure_ascii=False).encode("utf-8")
        self.page.locator("#toggle-import").click()
        self.page.locator("#import-file").set_input_files({
            "name":"synthetic-image.json","mimeType":"application/json","buffer":raw})
        self.page.wait_for_function("pendingQuestionUpdate!==null")
        self.assertEqual(len(self.page.evaluate("pendingQuestionUpdate.plan.additions")),1)
        self.page.locator("#import-apply").click()
        # The preview clears before the import finishes refreshing the dashboard.
        # Restore ignores requests while that import is still in progress.
        self.page.wait_for_function("pendingQuestionUpdate===null && !updatingQuestions")
        got=self.page.evaluate("id=>readOne('questions',id)",entry["id"])
        self.assertEqual(got["image"]["src"],SRC)
        status=self.page.evaluate("""async id=>{
          const q=await readOne('questions',id),data=Object.fromEntries(BACKUP_STORES.map(s=>[s,[]]));
          data.questions=[q];
          data.coinMeta=[{id:COIN_MIGRATION_KEY,migratedAt:'2026-01-01T00:00:00.000Z',legacyClaims:0}];
          const current=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,data});
          const legacy=Object.fromEntries(BACKUP_STORES.map(s=>[s,[]]));
          const old={...q};delete old.image;legacy.questions=[old];
          legacy.coinMeta=[{id:COIN_MIGRATION_KEY,migratedAt:'2026-01-01T00:00:00.000Z',legacyClaims:0}];
          const previous=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:9,data:legacy});
          return {image:current.questions[0].image,oldHasImage:!!previous.questions[0].image};
        }""",entry["id"])
        self.assertEqual(status["image"]["src"],SRC)
        self.assertFalse(status["oldHasImage"])
        restored=self.page.evaluate("""async id=>{
          const q=await readOne('questions',id),data=Object.fromEntries(BACKUP_STORES.map(n=>[n,[]]));
          data.questions=[q];
          data.coinMeta=[{id:COIN_MIGRATION_KEY,migratedAt:'2026-01-01T00:00:00.000Z',legacyClaims:0}];
          pendingRestore=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,data});
          await applyRestore();
          return {image:(await readOne('questions',id))?.image,source:pendingRestore};
        }""",entry["id"])
        self.assertEqual(restored["image"]["src"],SRC)
        self.assertIsNone(restored["source"])

    def test_local_encoder_outputs_valid_private_image_field(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"dummy.png"
            source.write_bytes(base64.b64decode(PNG))
            command=[sys.executable,str(Path(__file__).resolve().parents[1]/"scripts"/"encode_question_image.py"),
                     str(source),"--alt","公開可能な自作テスト画像","--caption","ダミー"]
            generated=json.loads(subprocess.check_output(command,text=True))
            self.assertEqual(generated["image"]["src"],SRC)
            self.assertEqual(generated["image"]["alt"],"公開可能な自作テスト画像")
            self.assertEqual(generated["image"]["caption"],"ダミー")


    def test_grading_gate_retry_stale_events_and_history(self):
        for multiple in [False, True]:
            self.page.evaluate("""async entry=>{
              const q=validateImportObject({schemaVersion:1,questions:[entry]})[0];
              await saveNewQuestions([q]);await loadImportedQuestions();
              currentQuestion=QUESTIONS.find(x=>x.id===q.id);currentEra=q.era;
              currentSession={key:'student:E01',profile:'student',era:q.era,questionId:q.id,revision:1,phase:'question',selected:[],optionOrder:[0,1,2]};
              await writeSession(currentSession,await readOne('sessions','student:E01'));
              phase='question';quizReady=true;currentProgress=null;selected=[...q.answers];optionOrder=[0,1,2];renderQuestion();
            }""",self.entry(identity='TEST-GATE-'+str(multiple),multiple=multiple))
            self.page.wait_for_function('questionImageReady()')
            self.assertFalse(self.page.locator('#check').is_disabled())
            result=self.page.evaluate("""async()=>{
              const before=JSON.stringify(await snapshotAllStores());
              renderQuestionImage(currentQuestion);const old=$('question-image');const late=old.onload;
              updateChoices();const loading=$('check').disabled;
              await grade();const unchangedLoading=before===JSON.stringify(await snapshotAllStores());
              old.onerror();await grade();const unchangedError=before===JSON.stringify(await snapshotAllStores());
              const failed=$('check').disabled&&!$('question-image-retry').hidden;
              $('question-image-retry').click();late();
              const staleBlocked=!questionImageReady();
              return {loading,unchangedLoading,unchangedError,failed,staleBlocked};
            }""")
            self.assertTrue(all(result.values()),result)
            self.page.wait_for_function('questionImageReady()')
            self.page.evaluate("""()=>{
              show("home");show("quiz");renderQuestion();
            }""")
            self.page.wait_for_function("questionImageReady()")
            self.page.evaluate("""()=>{
              const late=$('question-image').onerror;
              currentQuestion={...currentQuestion};delete currentQuestion.image;renderQuestion();late();
            }""")
            self.assertFalse(self.page.locator('#check').is_disabled())
            self.page.evaluate("restoreQuiz(currentEra)")
            self.page.wait_for_function('questionImageReady()')
            self.page.evaluate("()=>{selected=[...currentQuestion.answers];updateChoices();}")
            self.page.evaluate('grade()')
            self.page.wait_for_function("phase==='result'")

    def test_same_id_image_metadata_is_warned_without_overwrite(self):
        entry=self.entry()
        self.page.evaluate("""async entry=>{await saveNewQuestions(validateImportObject({schemaVersion:1,questions:[entry]}));await loadImportedQuestions();}""",entry)
        entry['image']['alt']='変更した説明'
        self.page.locator('#import-file').set_input_files({'name':'synthetic.json','mimeType':'application/json','buffer':json.dumps({'schemaVersion':1,'questions':[entry]}).encode()})
        self.page.wait_for_function("document.querySelector('#import-preview').textContent.includes('エラー・競合 1問')")
        self.assertEqual(self.page.evaluate('pendingQuestionUpdate.plan.errors.length'),1)
        self.assertEqual(self.page.evaluate("async()=> (await readOne('questions','TEST-IMAGE-001')).image.alt"),'淡い黄色のダミー画像')
