#!/usr/bin/env python3
"""Verify accepted bytes and independently decode every delivered WebP."""
import hashlib
import json
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
def verify():
    folder=ROOT/'assets/pet/gifts'
    meta=json.loads((folder/'metadata.json').read_text())
    assets=meta['assets']; assert len(assets)==27
    assert {p.name for p in folder.iterdir()}=={a['filename'] for a in assets}|{'metadata.json','quality_report.txt'}
    hashes=set(); total=0
    for a in assets:
        p=folder/a['filename']; b=p.read_bytes(); sha=hashlib.sha256(b).hexdigest()
        assert sha==a['sha256'] and len(b)==a['bytes'] and sha not in hashes, p
        hashes.add(sha); total+=len(b)
        assert b[:4]==b'RIFF' and b[8:12]==b'WEBP' and b[12:16]==b'VP8L', p
        with Image.open(p) as im:
            im.load(); assert im.format=='WEBP' and im.mode=='RGBA' and im.size==(512,512), p
            alpha=im.getchannel('A'); assert list(alpha.getbbox())==a['alpha_bbox'], p
            assert alpha.getextrema()==(a['alpha_min'],a['alpha_max'])==(0,255)
            for edge in [(0,0,512,1),(0,511,512,512),(0,0,1,512),(511,0,512,512)]:
                assert alpha.crop(edge).getextrema()==(0,0), p
    assert total==3918368
    renames={a['original_filename']:a['filename'] for a in assets if a['original_filename']!=a['filename']}
    assert renames=={'gift_fairy_tale_book.webp':'gift_fairy_book.webp','gift_pearl_necklace.webp':'gift_pearl.webp'}
    print(f'Gift assets: {len(assets)} verified, {total} bytes, unique SHA256, VP8L/RGBA/512, bbox, transparent edges; approved renames only.')
if __name__=='__main__': verify()
