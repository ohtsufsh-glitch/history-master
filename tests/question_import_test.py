"""Issue #195: synthetic data only; atomic mixed imports and preview races."""
import json
import os
from pathlib import Path
import unittest
import question_editor_test as editor


class QuestionImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import functools
        import http.server
        import threading
        from playwright.sync_api import sync_playwright
        cls.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(editor.QuietHandler,directory=str(editor.ROOT)))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.playwright=sync_playwright().start()
        name=os.environ.get('IMPORT_BROWSER','chromium')
        args={}
        if name=='chromium':
            import shutil
            args['executable_path']=os.environ.get('HISTORY_MASTER_BROWSER') or shutil.which('chromium')
        cls.browser=getattr(cls.playwright,name).launch(**args)
        cls.url=f'http://127.0.0.1:{cls.server.server_port}/index.html'
    tearDownClass = classmethod(editor.QuestionEditorTest.tearDownClass.__func__)

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width':390,'height':844})
        self.page = self.context.new_page()
        self.page.goto(self.url)
        self.page.wait_for_function('appReady')
        self.page.on('dialog', lambda d:d.accept())
        self.page.evaluate('''async()=>{
          const q={id:'SYN-OLD',era:'E01',q:'合成の丸い箱はどれ？',options:['丸','四角'],answers:[0],why:'合成説明',revision:1};
          await saveNewQuestions([q]);await loadImportedQuestions();
        }''')

    def tearDown(self):
        self.context.close()

    def test_dispatch_and_limits(self):
        result=self.page.evaluate('''async()=>{
          const q=exportableQuestion(await readOne('questions','SYN-OLD'));
          const fresh={...q,id:'SYN-NEW',question:'合成の別の箱はどれ？'};
          let rejected=0;
          const base={schemaVersion:1,questions:[fresh]};
          for(const f of [
            {...base,questionImportFormat:'unknown',formatVersion:1},
            {...base,questionImportFormat:'history-master-question-import',formatVersion:2},
            {...base,questionImportFormat:'history-master-question-import',questionUpdateFormat:QUESTION_UPDATE_FORMAT,formatVersion:1},
            {...base,questions:[{...fresh,baseRevision:1}]},
            {...base,questions:[{...fresh,baseRevision:1,baseHash:'0'.repeat(64)}]},
            {...base,questions:[fresh,fresh]}, {...base,questions:[]},
            {...base,questions:Array(5001).fill(fresh)}
          ])try{validateQuestionImportFile(f)}catch{rejected++}
          const mixed={...base,questionImportFormat:'history-master-question-import',formatVersion:1};
          return [rejected,validateQuestionImportFile(base).length,validateQuestionImportFile(mixed).length];
        }''')
        self.assertEqual(result,[8,1,1])

    def test_mixed_commit_revision_history_and_reimport(self):
        result=self.page.evaluate('''async()=>{
          const old=await readOne('questions','SYN-OLD');
          const before=await snapshotAllStores();
          const row={...exportableQuestion(old),explanation:'合成の新しい解説',baseRevision:1,baseHash:await sha256Text(questionFingerprintSource(old))};
          const fresh={...exportableQuestion(old),id:'SYN-NEW',question:'合成の新しい箱はどれ？'};
          const entries=validateQuestionImportFile({questionImportFormat:'history-master-question-import',formatVersion:1,schemaVersion:1,questions:[row,fresh]});
          const plan=await planQuestionImport(entries,await readAll('questions'),await readAll('sampleSettings'));
          await writeQuestionUpdatePlan(plan);
          const after=await snapshotAllStores();
          const stalePlan=await planQuestionImport(entries,after.questions,after.sampleSettings);
          const stale=stalePlan.errors.some(e=>e.includes('SYN-OLD')&&e.includes('照合値'));
          return {add:plan.additions.length,update:plan.changes.length,reset:plan.resetCount,preserve:plan.preserveCount,revision:after.questions.find(q=>q.id==='SYN-OLD').revision,stale,
            protected:Object.keys(before).filter(k=>k!=='questions').every(k=>JSON.stringify(before[k])===JSON.stringify(after[k]))};
        }''')
        self.assertEqual(result,dict(add=1,update=1,reset=0,preserve=1,revision=1,stale=True,protected=True))

    def test_transaction_conflict_and_fault_roll_back_all(self):
        for fault in [False,True]:
            result=self.page.evaluate('''async fault=>{
              const old=await readOne('questions','SYN-OLD');
              const entries=validateQuestionImportFile({questionImportFormat:'history-master-question-import',formatVersion:1,schemaVersion:1,questions:[
                {...exportableQuestion(old),question:'合成の更新した箱はどれ？',baseRevision:questionRevision(old),baseHash:await sha256Text(questionFingerprintSource(old))},
                {...exportableQuestion(old),id:'SYN-NEW',question:'合成の新しい箱はどれ？'}]});
              const plan=await planQuestionImport(entries,await readAll('questions'),await readAll('sampleSettings'));
              if(fault)plan.additions.push(plan.additions[0]);
              else await saveNewQuestions([{...old,id:'SYN-RACE'}]);
              let rejected=false;try{await writeQuestionUpdatePlan(plan)}catch{rejected=true}
              return [rejected,!!await readOne('questions','SYN-NEW'),(await readOne('questions','SYN-OLD')).q===old.q];
            }''',fault)
            self.assertEqual(result,[True,False,True])

    def test_preview_no_write_conflict_and_file_race(self):
        self.page.locator('#open-admin').click()
        self.page.locator('#toggle-import').click()
        def upload(question_id):
            self.page.locator('#import-file').set_input_files({'name':question_id+'.json','mimeType':'application/json','buffer':json.dumps({'schemaVersion':1,'questions':[{'id':question_id,'eraId':'E01','question':'合成の'+question_id,'type':'single','options':[{'id':'a','text':'丸'},{'id':'b','text':'四角'}],'correctAnswers':['a'],'explanation':'合成説明'}]}).encode()})
        self.page.evaluate('''()=>{const original=File.prototype.text;File.prototype.text=async function(){if(this.name==='SYN-FIRST.json')await new Promise(r=>window.releaseFile=r);return original.call(this);}}''')
        upload('SYN-FIRST')
        self.page.wait_for_function('typeof releaseFile==="function"')
        upload('SYN-LAST')
        self.page.wait_for_function("pendingQuestionUpdate?.entries[0].updated.id==='SYN-LAST'")
        self.page.evaluate('releaseFile()')
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.evaluate('pendingQuestionUpdate.entries[0].updated.id'),'SYN-LAST')
        self.assertIsNone(self.page.evaluate("readOne('questions','SYN-LAST')"))
        self.page.locator('#import-apply').click()
        self.page.wait_for_function('!updatingQuestions')
        self.assertIsNotNone(self.page.evaluate("readOne('questions','SYN-LAST')"))
        self.assertIsNone(self.page.evaluate("readOne('questions','SYN-FIRST')"))

    def test_classification_conflicts_duplicates_and_update_limit(self):
        result=self.page.evaluate("""async()=>{
          const old=await readOne('questions','SYN-OLD');
          const entries=validateQuestionImportFile({schemaVersion:1,questions:[
            {...exportableQuestion(old),explanation:'競合する合成解説'},
            {...exportableQuestion(old),id:'SYN-DUP'},
            {...exportableQuestion(old),id:'SYN-SIM',correctAnswers:['2']}
          ]});
          const p=await planQuestionImport(entries,[old],[]);
          const many=Array.from({length:101},(_,i)=>({...old,id:'SYN-LIMIT-'+i,q:'合成の箱'+i}));
          const rows=[];for(const q of many)rows.push({updated:{...q,why:'別の説明'},baseRevision:1,baseHash:await sha256Text(questionFingerprintSource(q))});
          let limit=false;try{await planQuestionUpdate(rows,many)}catch(e){limit=e.message.includes('100問')}
          const hundred=await planQuestionUpdate(rows.slice(0,100),many);
          return [p.errors.length,p.duplicates.length,p.similar.length,p.additions.length,limit,hundred.changes.length];
        }""")
        self.assertEqual(result,[1,1,1,1,True,100])
