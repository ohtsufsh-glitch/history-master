"""Synthetic PR #196 before/after benchmark; never opens a user's database."""
import argparse
import base64
import functools
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASELINE='bbd38c2ab0da02e6e07a3790cd93daf14a396f57'


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--browser',choices=['chromium','webkit'],default='chromium')
    parser.add_argument('--sizes',default='1024,5000')
    parser.add_argument('--repeats',type=int,default=1)
    parser.add_argument('--revisions',default='before,after')
    parser.add_argument('--modes',default='new,existing,mixed')
    parser.add_argument('--images',default='plain,image')
    parser.add_argument('--baseline-large-modes',default='new',help='Bound the slow old planner; all after cases always run')
    args=parser.parse_args()
    report={'baseline':BASELINE,'after':'working tree / CI head','browser':args.browser,'repeats':args.repeats,'baselineLargeModes':args.baseline_large_modes,'conditions':'fresh browser context per case, synthetic data, preview includes JSON parse/validation/plan/DOM; save includes replan/confirmation/IDB commit/UI refresh; wall times in ms','results':[]}
    # Valid public 1x1 PNG. Repeated image coverage stays below the 8MiB JSON budget.
    png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='
    with tempfile.TemporaryDirectory(prefix='history-import-perf-') as temp:
        directory=Path(temp)
        for revision in ['before','after']:
            tree=directory/revision;tree.mkdir()
            for item in ROOT.iterdir():
                if item.name not in ['index.html','.git']:(tree/item.name).symlink_to(item,target_is_directory=item.is_dir())
            content=subprocess.check_output(['git','show',f'{BASELINE}:index.html'],cwd=ROOT) if revision=='before' else (ROOT/'index.html').read_bytes()
            (tree/'index.html').write_bytes(content)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=temp))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                launch={}
                if args.browser=='chromium':launch['executable_path']=os.environ.get('HISTORY_MASTER_BROWSER') or shutil.which('chromium')
                browser=getattr(pw,args.browser).launch(**launch)
                for count in map(int,args.sizes.split(',')):
                    for image in [value=='image' for value in args.images.split(',')]:
                        for mode in args.modes.split(','):
                            for revision in args.revisions.split(','):
                                if revision=='before' and count>1024 and mode not in args.baseline_large_modes.split(','):
                                    continue
                                for repeat in range(args.repeats):
                                    context=browser.new_context(viewport={'width':820,'height':1180})
                                    page=context.new_page()
                                    page.goto(f'http://127.0.0.1:{server.server_port}/{revision}/index.html');page.wait_for_function('appReady')
                                    result=page.evaluate('''async config=>{
                                      const {count,image,mode,png}=config;
                                      const q=(id)=>({id,era:'E01',q:'合成性能検証 '+id,options:['架空の丸','架空の四角'],answers:[0],why:'公開可能な合成説明',revision:1,...(image?{image:{src:png,alt:'合成の1ピクセル'}}:{})});
                                      const stored=mode==='new'?[]:Array.from({length:count},(_,i)=>q('PERF-OLD-'+i));
                                      if(stored.length)await saveNewQuestions(stored);await loadImportedQuestions();
                                      const updated=mode==='mixed'?Math.min(100,count):0;
                                      const rows=[];
                                      for(let i=0;i<updated;i++)rows.push({...exportableQuestion(stored[i]),explanation:'合成の更新後説明',baseRevision:1,baseHash:await sha256Text(questionFingerprintSource(stored[i]))});
                                      for(let i=updated;i<count;i++)rows.push(exportableQuestion(q('PERF-NEW-'+i)));
                                      const payload=JSON.stringify({questionImportFormat:'history-master-question-import',formatVersion:1,schemaVersion:1,questions:rows});
                                      const file=new File([payload],'synthetic-performance.json',{type:'application/json'});
                                      if(file.size>8*1024*1024)throw new Error('Benchmark file exceeds 8MiB');
                                      const dt=new DataTransfer();dt.items.add(file);$('import-file').files=dt.files;
                                      let duplicateCalls=0,promptCalls=0;
                                      const dk=duplicateQuestionKey,pk=promptKey;
                                      duplicateQuestionKey=q=>{duplicateCalls++;return dk(q);};promptKey=q=>{promptCalls++;return pk(q);};
                                      const start=performance.now();await previewQuestionUpdate();const previewMs=performance.now()-start;
                                      if(!pendingQuestionUpdate)throw new Error($('import-preview').textContent);
                                      const plan=pendingQuestionUpdate.plan;
                                      if(plan.errors.length||plan.additions.length!==count-updated||plan.changes.length!==updated)throw new Error('Wrong import classification');
                                      if(config.revision==='after'&&(duplicateCalls>stored.length+count+SAMPLE_QUESTIONS.length||promptCalls>stored.length+count+SAMPLE_QUESTIONS.length))throw new Error('Keys were regenerated per comparison');
                                      const previewDuplicateCalls=duplicateCalls,previewPromptCalls=promptCalls;
                                      confirm=()=>true;
                                      const saveStart=performance.now();await applyQuestionUpdate();const saveMs=performance.now()-saveStart;
                                      const saved=await readAll('questions');
                                      if(saved.length!==stored.length+count-updated)throw new Error('Save count mismatch: '+$('import-preview').textContent);
                                      return {previewMs,saveMs,fileBytes:file.size,stored:stored.length,added:count-updated,updated,previewDuplicateCalls,previewPromptCalls,saved:saved.length};
                                    }''',{'count':count,'image':image,'mode':mode,'png':png,'revision':revision})
                                    row={'revision':revision,'count':count,'image':image,'mode':mode,'repeat':repeat,**result}
                                    report['results'].append(row)
                                    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
                                    print(json.dumps(row),flush=True)
                                    context.close()
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':
    main()
