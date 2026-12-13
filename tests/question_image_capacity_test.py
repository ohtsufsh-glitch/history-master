"""容量境界と分割JSONの往復試験。教材データや個人データは使用しない。"""
import unittest
import question_editor_test as editor


class QuestionImageCapacityTest(unittest.TestCase):
    setUpClass=classmethod(editor.QuestionEditorTest.setUpClass.__func__)
    tearDownClass=classmethod(editor.QuestionEditorTest.tearDownClass.__func__)
    setUp=editor.QuestionEditorTest.setUp
    tearDown=editor.QuestionEditorTest.tearDown
    accept_dialog=editor.QuestionEditorTest.accept_dialog

    def test_single_128kib_accept_exact_and_reject_one_byte_over(self):
        result=self.page.evaluate("""() => {
          const header=String.fromCharCode(137,80,78,71,13,10,26,10);
          const make=n=>'data:image/png;base64,'+btoa(header+'X'.repeat(n-8));
          const cases=[];
          for(const bytes of [16,131071,131072,131073]) {
            let valid=true;
            try {validateQuestionImage({src:make(bytes),alt:'架空の画像'});}
            catch(e){valid=false;}
            cases.push({bytes,valid});
          }
          return {cases,max:MAX_QUESTION_IMAGE_BYTES};
        }""")
        self.assertEqual(result["max"],128*1024)
        self.assertEqual([(x["bytes"],x["valid"]) for x in result["cases"]],
                         [(16,True),(131071,True),(131072,True),(131073,False)])

    def test_total_20mib_exact_accept_and_one_base64_block_over_reject(self):
        result=self.page.evaluate("""() => {
          const header=String.fromCharCode(137,80,78,71,13,10,26,10);
          const make=n=>'data:image/png;base64,'+btoa(header+'X'.repeat(n-8));
          const full=make(MAX_QUESTION_IMAGE_BYTES);
          const limit=MAX_QUESTION_IMAGE_DATA_CHARS;
          const times=Math.floor(limit/full.length);
          const remaining=limit-times*full.length;
          const prefix='data:image/png;base64,';
          if((remaining-prefix.length)%4)throw Error('exact boundary requires new encoding plan');
          const tailBytes=(remaining-prefix.length)/4*3;
          const records=Array.from({length:times},()=>({image:{src:full,alt:'架空の図'}}));
          records.push({image:{src:make(tailBytes),alt:'架空の図'}})
          const total=records.reduce((sum,q)=>sum+q.image.src.length,0);
          assertQuestionImageBudget(records);
          let over=false;
          records[records.length-1]={image:{src:make(tailBytes+3),alt:'架空の図'}};
          try {assertQuestionImageBudget(records);}catch(e){over=true;}
          return {times,count:records.length,total,oneOver:over,cap:limit};
        }""")
        self.assertEqual(result["total"],20*1024*1024)
        self.assertEqual(result["total"],result["cap"])
        self.assertTrue(result["oneOver"])
        self.assertGreater(result["count"],100)

    def test_over_8mib_master_export_all_parts_parse_and_apply_update(self):
        result=self.page.evaluate("""async () => {
          const header=String.fromCharCode(137,80,78,71,13,10,26,10);
          const src='data:image/png;base64,'+btoa(header+'X'.repeat(MAX_QUESTION_IMAGE_BYTES-8));
          const records=Array.from({length:60},(_,i)=>({
            id:'CAP-SPLIT-'+String(i+1).padStart(3,'0'),era:'E01',
            q:'架空の分割書き出し試験 '+i,
            options:['記号甲','記号乙'],answers:[0],why:'画像同梱の試験',
            shuffleOptions:false,revision:1,difficulty:'basic',tag:'culture',
            image:{src,alt:'権利を持つ架空画像'}
          }));
          await saveNewQuestions([records[0]]);
          const priorRead=readAll,priorDownload=downloadPrivateJSON;
          const exports=[];
          try {
            readAll=async name=>name==='questions'?records:priorRead(name);
            downloadPrivateJSON=(obj,name)=>exports.push({obj,name});
            await exportQuestionMaster();
            const buttons=[...$('question-export-status').querySelectorAll('button')];
            for(const button of buttons)button.click();
          } finally {readAll=priorRead;downloadPrivateJSON=priorDownload;}
          const total=exports.reduce((n,x)=>n+x.obj.questions.length,0);
          const sizes=exports.map(x=>new Blob([JSON.stringify(x.obj,null,2)+'\\n']).size);
          const allValid=exports.every(x=>validateQuestionUpdateFile(JSON.parse(JSON.stringify(x.obj))).length===x.obj.questions.length);
          const input=structuredClone(exports[0].obj.questions.find(x=>x.id===records[0].id));
          input.image={...input.image,caption:'差分のある架空の更新'};
          const entries=validateQuestionUpdateFile({
            questionUpdateFormat:QUESTION_UPDATE_FORMAT,formatVersion:QUESTION_UPDATE_VERSION,
            schemaVersion:1,questions:[input]
          });
          const plan=await planQuestionUpdate(entries,await readAll('questions'));
          await writeQuestionUpdatePlan(plan);
          const updated=await readOne('questions',records[0].id);
          return {partCount:exports.length,total,sizes,allValid,
            filenames:exports.map(x=>x.name),modified:updated.image.caption,
            sameRevision:questionRevision(updated)===1,
            totalBytes:sizes.reduce((n,x)=>n+x,0)};
        }""")
        self.assertGreater(result["totalBytes"],8*1024*1024)
        self.assertGreater(result["partCount"],1)
        self.assertEqual(result["total"],60)
        self.assertTrue(all(n<=8*1024*1024 for n in result["sizes"]))
        self.assertTrue(result["allValid"])
        self.assertTrue(all(n.endswith(".json") for n in result["filenames"]))
        self.assertEqual(result["modified"],"差分のある架空の更新")
        self.assertTrue(result["sameRevision"])

    def test_backup_exact_40mib_accepted_and_one_byte_exceed_rejected(self):
        result=self.page.evaluate("""async () => {
          const cap=40*1024*1024;
          const data=Object.fromEntries(BACKUP_STORES.map(n=>[n,[]]));
          data.questions=[{syntheticPadding:''}];
          const reference={backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,
            exportedAt:'2026-11-30T00:00:00.000Z',data};
          const fixed=new Blob([JSON.stringify(reference,null,2)]).size;
          const padding='Z'.repeat(cap-fixed);
          data.questions[0].syntheticPadding=padding;
          const originalSnapshot=snapshotAllStores;
          const create=URL.createObjectURL;
          const click=HTMLAnchorElement.prototype.click;
          const seen=[];
          let clicks=0;
          try {
            snapshotAllStores=async()=>data;
            URL.createObjectURL=blob=>{seen.push(blob.size);return 'blob:synthetic-cap';};
            HTMLAnchorElement.prototype.click=function(){clicks++;};
            await exportBackup();
            const atCapNotice=$('notice').textContent;
            data.questions[0].syntheticPadding+='Z';
            await exportBackup();
            const overNotice=$('notice').textContent;
            return {cap,sizes:seen,clicks,atCapNotice,overNotice};
          }finally{
            snapshotAllStores=originalSnapshot;
            URL.createObjectURL=create;
            HTMLAnchorElement.prototype.click=click;
          }
        }""")
        self.assertEqual(result["sizes"],[40*1024*1024])
        self.assertEqual(result["clicks"],1)
        self.assertIn("バックアップの書き出し",result["atCapNotice"])
        self.assertIn("バックアップを書き出せません",result["overNotice"])

    def test_image_only_update_requires_extra_explicit_preserve_confirmation(self):
        status=self.page.evaluate("""async () => {
          const q={id:'CAP-PROGRESS-001',era:'E01',q:'架空の画像改訂',
            options:['記号甲','記号乙'],answers:[0],why:'架空の説明',revision:1};
          await saveNewQuestions([q]);await loadImportedQuestions();
          const base={...exportableQuestion(q),baseRevision:1,
            baseHash:await sha256Text(questionFingerprintSource(q)),
            image:{src:'data:image/png;base64,'+btoa(String.fromCharCode(137,80,78,71,13,10,26,10)+'z'.repeat(8)),
            alt:'架空の小画像'}};
          const entries=validateQuestionUpdateFile({
            questionUpdateFormat:QUESTION_UPDATE_FORMAT,formatVersion:1,schemaVersion:1,questions:[base]});
          const file=new File(['synthetic'],'synthetic-image-update.json',{type:'application/json'});
          const dt=new DataTransfer();dt.items.add(file);$('import-file').files=dt.files;
          pendingQuestionUpdate={entries,plan:await planQuestionImport(entries,await readAll("questions"),await readAll("sampleSettings")),file:$('import-file').files[0],fileName:file.name,generation:questionImportGeneration};
          const prev=confirm,messages=[];
          try {
            confirm=msg=>{messages.push(msg);return messages.length===1;};
            await applyQuestionUpdate();
          }finally{confirm=prev;pendingQuestionUpdate=null;}
          const saved=await readOne('questions',q.id);
          return {messages,unchanged:!saved.image,revision:questionRevision(saved)};
        }""")
        self.assertEqual(len(status["messages"]),2)
        self.assertIn("習得判定",status["messages"][1])
        self.assertIn("resetProgressOnImageChange",status["messages"][1])
        self.assertTrue(status["unchanged"])
        self.assertEqual(status["revision"],1)
