"""Generate PRIVATE candidates outside checkout; never alters shipping assets.
Usage: python scripts/compare_pet_compression.py /tmp/pet189-private
Pillow/libwebp: lossy RGB, quality 90/85/80/75, method 6, exact=True.
libwebp lossless alpha (alpha_quality default 100); decoded alpha verified exactly.
"""
import argparse, json, hashlib, shutil, io, tempfile
from pet_originals import extract
import numpy as np
from pathlib import Path
from PIL import Image, ImageChops, features, __version__
ROOT=Path(__file__).resolve().parents[1]
def run(out, qualities=(90,85,80,75)):
    out=out.resolve()
    if out==ROOT or ROOT in out.parents: raise ValueError('Output must be outside public checkout')
    out.mkdir(parents=True,exist_ok=True)
    temporary_source=tempfile.TemporaryDirectory()
    source=extract(Path(temporary_source.name))
    files=sorted(p for p in (source/'assets/pet').glob('*/*.webp') if p.parent.name != 'gifts');assert len(files)==63
    rows=[]
    for q in [None,*qualities]:
        label='original' if q is None else f'q{q}'
        for src in files:
            rel=src.relative_to(source/'assets/pet');dst=out/label/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            a=Image.open(src).convert('RGBA')
            if q is None: shutil.copyfile(src,dst)
            else:
                encoded=io.BytesIO();a.save(encoded,'WEBP',lossless=False,quality=q,alpha_quality=100,method=6,exact=True)
                temporary=dst.with_suffix('.tmp');temporary.write_bytes(encoded.getvalue());temporary.replace(dst)
            b=Image.open(dst).convert('RGBA');assert b.size==(512,512)
            assert ImageChops.difference(a.getchannel('A'),b.getchannel('A')).getbbox() is None
            # Alpha-weighted RGB MAE, excludes fully transparent RGB; not a quality verdict.
            pixels=np.asarray(a,dtype=np.int32); other=np.asarray(b,dtype=np.int32)
            alpha=pixels[:,:,3].astype(np.int64)
            total=3*alpha.sum();error=(np.abs(pixels[:,:,:3]-other[:,:,:3])*alpha[:,:,None]).sum()
            rows.append(dict(candidate=label,pet=rel.parts[0],frame=src.stem,bytes=dst.stat().st_size,alpha_equal=True,alpha_weighted_rgb_mae=error/total,sha256=hashlib.sha256(dst.read_bytes()).hexdigest()))
    summary={}
    baseline=sum(r['bytes'] for r in rows if r['candidate']=='original')
    for label in ['original',*[f'q{q}' for q in qualities]]:
        rs=[r for r in rows if r['candidate']==label];sizes=[r['bytes'] for r in rs]
        summary[label]=dict(total=sum(sizes),mean=sum(sizes)/63,min=min(sizes),max=max(sizes),sleep=sum(r['bytes'] for r in rs if r['frame']=='sleep'),reduction=1-sum(sizes)/baseline,characters={p:sum(r['bytes'] for r in rs if r['pet']==p) for p in ['shiba','sloth','bear']})
    report=dict(numpy=np.__version__,pillow=__version__,libwebp=features.version('webp'),settings=dict(method=6,exact=True,lossless=False,alpha_quality=100,resolution=[512,512]),summary=summary,frames=rows)
    (out/'capacity.json').write_text(json.dumps(report,indent=2))
    # Self-contained local gallery: normal 180px and iPad enlargement 512px,
    # bright/dark background, all frames; CSS loop provides short motion samples.
    html=['<!doctype html><meta charset="utf-8"><title>非公開 圧縮比較</title><style>body{font-family:sans-serif}section{display:flex;flex-wrap:wrap}figure{margin:8px}.tile{background:#fafafa}.dark{background:#222}img{width:180px}.large img{width:512px}.anim{position:relative;width:180px;height:180px}.anim img{position:absolute;opacity:0;animation:frame .8s steps(1) infinite}@keyframes frame{0%,24%{opacity:1}25%,100%{opacity:0}}</style><h1>原本と候補（未承認・非公開）</h1><p>各画像を通常180px/拡大512px、明暗背景で比較。動作は4歩行フレームを200msずつ再生。採用前にiPad実機で顔・毛並み・境界・足元・ちらつきを確認。</p>']
    for pet in ['shiba','sloth','bear']:
        for action,frames in {'walk':['walk_1','walk_2','walk_3','walk_4'],'back':['walk_back_1','walk_back_2','walk_back_3','walk_back_4'],'blink':['sit','sit_blink','sit','sit'],'eat':['eat_1','eat_2','eat_1','eat_2'],'pet':['pet_1','pet_2','pet_1','pet_2'],'jump':['jump_ready','jump_air','jump_air','jump_land']}.items():
            html.append(f'<h2>{pet} {action} animation</h2><section>')
            for label in summary:
                html.append(f'<figure>{label}')
                for bg in ['tile','tile dark']:
                    html.append(f'<div class="anim {bg}">'+''.join(f'<img style="animation-delay:{i*.2}s" src="{label}/{pet}/{frame}.webp">' for i,frame in enumerate(frames))+'</div>')
                html.append('</figure>')
            html.append('</section>')
        for src in [f for f in files if f.parent.name==pet]:
            html.append(f'<h3>{pet}/{src.stem}</h3><section>')
            for label in summary:
                path=f'{label}/{pet}/{src.name}'
                html.append(f'<figure>{label}<div class="tile"><img src="{path}"></div><div class="tile dark"><img src="{path}"></div><details><summary>512px拡大・明暗</summary><div class="tile large"><img src="{path}"></div><div class="tile dark large"><img src="{path}"></div></details></figure>')
            html.append('</section>')
    (out/'index.html').write_text(''.join(html))
    print(json.dumps(summary,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--qualities',nargs='+',type=int,choices=[90,85,80,75],default=[90,85,80,75]);a=p.parse_args();run(a.out,a.qualities)
