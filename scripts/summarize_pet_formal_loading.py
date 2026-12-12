"""Summarize measured formal-entry runs (no estimates)."""
import argparse,json,statistics,gzip
from pathlib import Path
METRICS=['parentStart','db','iframe','iframeLoad','module','owned','first','all','operation','complete','nonselected','parent_db_duration','iframe_module_duration','logical_max','http_max','resource_overlap','resource_transfer_bytes','resource_encoded_bytes','js_heap']
def summarize(paths,out):
 out.mkdir(parents=True,exist_ok=True);lines=['# 正式入口 実測値','各セル: 中央値 [最小–最大]。時間はms、clickを0msとする累積時刻（durationは区間）。logical_maxは論理枠、http_maxはサムネイルを含む同時HTTPハンドラー数（TCP接続数ではない）、resource_overlapはキャラクターResource Timing期間の重なり（未所有サムネイル含む・物理通信数ではない）、resource_transfer_bytes/encoded_bytesはResource Timingの合計bytes（transferはブラウザー報告のヘッダー込み値）、js_heapは完了後JSヒープbytes（画像メモリ/peakではない）。nonselectedは非選択全匹ready、1匹は対象なし=0。','|候補|匹|通信|cache|n|'+'|'.join(METRICS)+'|画像HTTP GET/304/bytes/cache hits/失敗（中央値）|','|'+ '|'.join(['---']*(6+len(METRICS)))+'|'];allrows={}
 for path in paths:
  rows=json.loads(path.read_text());
  for r in rows:
   r['nonselected']=max([v for k,v in r['ready'].items() if k!=r['selected']],default=0)
   r.setdefault('http_max',None)
   r['resource_transfer_bytes']=sum(x['transfer'] for x in r['resources']);r['resource_encoded_bytes']=sum(x['encoded'] for x in r['resources'])
   r['parent_db_duration']=r['db']-r['parentStart'];r['iframe_module_duration']=r['module']-r['iframe']
  label=path.stem;allrows[label]=rows
  (out/(label+'.json.gz')).write_bytes(gzip.compress(path.read_bytes(),mtime=0))
  env=Path(str(path)+'.environment.json');(out/(label+'.environment.json')).write_bytes(env.read_bytes())
  keys=sorted({(r['count'],r['network'],r['cache']) for r in rows})
  for key in keys:
   rs=[r for r in rows if (r['count'],r['network'],r['cache'])==key];cells=[]
   for m in METRICS:
    vs=[r[m] for r in rs if r[m] is not None];
    if not vs: cells.append('未取得');continue
    cells.append(f'{statistics.median(vs):.0f} [{min(vs):.0f}–{max(vs):.0f}]')
   totals=[]
   for r in rs:
    http=[h for h in r['http'] if '/gifts/' not in h[0]]
    totals.append([len(http),sum(h[1]==304 for h in http),sum(h[2] for h in http),sum(x['transfer']==0 for x in r['resources']),r['failures']])
   stats='/'.join(str(round(statistics.median(t[i] for t in totals))) for i in range(5))
   lines.append('|'+ '|'.join([label,*map(str,key),str(len(rs)),*cells,stats])+'|')
 (out/'RESULTS.md').write_text('\n'.join(lines)+'\n');return allrows
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('out',type=Path);a.add_argument('paths',nargs='+',type=Path);s=a.parse_args();summarize(s.paths,s.out)
