"""Issue #202 compact before/after tables, retaining every sample and environment."""
import argparse
import gzip
import json
from pathlib import Path
import statistics as stats


def cell(values):
    return f'{stats.median(values):.0f} [{min(values):.0f}–{max(values):.0f}]'


def summarize(out, paths):
    out.mkdir(parents=True,exist_ok=True)
    rows={p.stem:json.loads(p.read_text()) for p in paths}
    lines=['# v1.7.94 / v1.7.95 同条件比較',
        'Linux上のChromium。各セルは中央値 [最小–最大]、時間ms。各条件5回。homeは学習ホームの入口クリック、adoptionはお迎えボタンクリックから測定。条件・限界はREADME.md参照。正常時のため自動復旧時間は対象外（別の障害試験のrecovery-timing.jsonに記録）。',
        '|入口/版|匹|通信|cache|n|最初の表示|選択個体お世話可|全画像完了|Resource件数|HTTP GET数|payload bytes|最大論理枠|最大HTTPハンドラー|失敗数|',
        '|---|---:|---|---|---:|---|---|---|---|---|---|---|---|---|']
    for p in paths:
        label=p.stem
        (out/(label+'.json.gz')).write_bytes(gzip.compress(p.read_bytes(),mtime=0))
        env=Path(str(p)+'.environment.json')
        (out/(label+'.environment.json')).write_bytes(env.read_bytes())
        data=rows[label]
        for count,net,cache in sorted({(r['count'],r['network'],r['cache']) for r in data}):
            group=[r for r in data if (r['count'],r['network'],r['cache'])==(count,net,cache)]
            assert len(group)==5,(label,count,net,cache,len(group))
            columns=[label,str(count),net,cache,str(len(group))]
            for key in ['first','operation','complete']:
                columns.append(cell([r[key] for r in group]))
            columns.extend([
                cell([len(r['resources']) for r in group]),
                cell([len([h for h in r['http'] if '/gifts/' not in h[0]]) for r in group]),
                cell([sum(h[2] for h in r['http'] if '/gifts/' not in h[0]) for r in group]),
                cell([r['logical_max'] for r in group]),
                cell([r['http_max'] for r in group]),
                cell([r['failures'] for r in group])])
            lines.append('|'+ '|'.join(columns)+'|')
    (out/'RESULTS.md').write_text('\n\n'.join(lines[:2])+'\n\n'+'\n'.join(lines[2:])+'\n')


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('out',type=Path);a.add_argument('paths',type=Path,nargs='+')
    args=a.parse_args();summarize(args.out,args.paths)
