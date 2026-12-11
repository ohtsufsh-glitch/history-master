"""Summarize reproducible HTTP-cache measurements, preserving raw samples."""
import argparse, gzip, json, statistics
from pathlib import Path

def span(values):
    return dict(median=statistics.median(values),minimum=min(values),maximum=max(values))
def summarize(source,dest):
    dest.mkdir(parents=True,exist_ok=True);summary=[];raw={}
    for variant in ['before','2','3','4']:
        path=source/f'pet187-final-{variant}.json';rows=json.loads(path.read_text())
        assert len(rows)==120,(variant,len(rows))
        assert all(r['failures']==0 for r in rows)
        raw[variant]=rows
        (dest/f'{variant}.json.gz').write_bytes(gzip.compress(path.read_bytes(),mtime=0))
        for count in [1,3]:
          for network in ['normal','bandwidth','latency']:
           for cache in ['cold','revisit','app-update','content-change']:
            group=[r for r in rows if (r['count'],r['network'],r['cache'])==(count,network,cache)]
            assert len(group)==5
            row=dict(variant=variant,count=count,network=network,cache=cache)
            for key in ['first','all','operation','complete']:row[key]=span([r[key] for r in group])
            row['http_requests']=span([len(r['http']) for r in group])
            row['body_bytes']=span([sum(h[2] for h in r['http']) for r in group])
            row['resource_transfer_bytes']=span([sum(h['transfer'] for h in r['resources']) for r in group])
            row['cache_hits']=span([sum(h['transfer']==0 for h in r['resources']) for r in group])
            row['http_304']=span([sum(h[1]==304 for h in r['http']) for r in group])
            row['failures']=sum(r['failures'] for r in group);summary.append(row)
    # URL invariants checked again from raw data, independent of instrumentation.
    for variant in ['2','3','4']:
      for count in [1,3]:
       for network in ['normal','bandwidth','latency']:
        for repeat in range(5):
         group={r['cache']:r for r in raw[variant] if (r['count'],r['network'],r['repeat'])==(count,network,repeat)}
         urls=lambda key:{r['url'] for r in group[key]['resources']}
         assert urls('cold')==urls('revisit')==urls('app-update')
         assert len(urls('cold') ^ urls('content-change'))==count*2
    (dest/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    (dest/'environment.json').write_text((source/'pet187-final-before.json.environment.json').read_text())
    def cell(r,k):
        d=r[k];return f"{d['median']:.0f} ({d['minimum']:.0f}–{d['maximum']:.0f})"
    text=['# 性能測定結果','', '単位ms、各セルは中央値（最小–最大）、各条件5回。HTTP件数・body bytes・transfer bytes・cache hit・304・失敗の範囲は results.json に記録。raw samples は各 json.gz。','']
    for variant,label in [('before','改善前'),('3','改善後・採用3並列')]:
        text += [f'## {label}','','|匹数|通信|キャッシュ|最初表示|全匹表示|選択個体操作可|全画像完了|HTTP件数|body bytes|cache hit|','|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
        for r in summary:
            if r['variant']!=variant:continue
            text.append('|'+ '|'.join([str(r['count']),r['network'],r['cache'],*[cell(r,k) for k in ['first','all','operation','complete','http_requests','body_bytes','cache_hits']]])+'|')
        text.append('')
    text += ['## 3匹・冷キャッシュの並列数比較','','|並列数|通信|最初表示|全匹表示|選択個体操作可|全画像完了|','|---|---|---:|---:|---:|---:|']
    for r in summary:
        if r['variant']=='before' or r['count']!=3 or r['cache']!='cold':continue
        text.append('|'+ '|'.join([r['variant'],r['network'],*[cell(r,k) for k in ['first','all','operation','complete']]])+'|')
    text+=['','## 採用3並列での初期表示改善率','']
    for net in ['normal','bandwidth','latency']:
        get=lambda v:next(r for r in summary if (r['variant'],r['count'],r['network'],r['cache'])==(v,3,net,'cold'))
        b,a=get('before'),get('3');gain=(1-a['all']['median']/b['all']['median'])*100
        text.append(f"- {net}: {b['all']['median']:.0f} → {a['all']['median']:.0f} ms、{gain:.1f}%短縮。")
    (dest/'RESULTS.md').write_text('\n'.join(text)+'\n')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('source',type=Path);a.add_argument('dest',type=Path);args=a.parse_args();summarize(args.source,args.dest)
