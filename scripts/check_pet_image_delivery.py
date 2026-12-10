#!/usr/bin/env python3
"""Read-only audit of the public Pages deployment, independent of the PR preview."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
BASE='https://ohtsufsh-glitch.github.io/history-master/'

def fetch(path):
    with urllib.request.urlopen(BASE+path,timeout=25) as response:
        return response.status,response.headers.get('Content-Type'),response.read()

def main():
    results=[];errors=[]
    try:
        _,_,page=fetch('')
        version=re.search(rb'const APP_VERSION = "(v\d+\.\d+\.\d+)";',page)[1].decode()
        for path in ['pet/','pet/pet.js','pet/storage.js']:
            status,kind,body=fetch(path+('' if path.endswith('/') else '?v='+version[1:]))
            refs=re.findall(rb'\?v=(\d+\.\d+\.\d+)',body)
            results.append(dict(path=path,status=status,type=kind,versions=sorted(set(v.decode() for v in refs))))
            if not refs or any(v.decode()!=version[1:] for v in refs):errors.append('identifier mismatch: '+path)
        # The deployed main may still use the previous loader until this PR is merged.
        _,_,config=fetch('pet/config.js?v='+version[1:])
        match=re.search(rb'export const PET_IMAGE_HASHES = Object.freeze\((\{.*?\})\);',config,re.S)
        hashes=json.loads(match[1]) if match else None
        if hashes is not None and len(hashes)!=63:errors.append('deployed character hash registration mismatch')
        def image(path):
            key=path.removeprefix('assets/pet/')
            query='?asset='+hashes[key] if hashes is not None else '?v='+version[1:]
            url=BASE+path+query
            try:
                status,kind,body=fetch(path+query)
                expected=(ROOT/path).read_bytes()
                if hashes is not None and hashlib.sha256(body).hexdigest()!=hashes[key]:raise ValueError('deployed content hash mismatch')
                return dict(path=path,url=url,status=status,type=kind,bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),matches=body==expected)
            except Exception as error:return dict(path=path,url=url,error=str(error))
        paths=[str(path.relative_to(ROOT)) for id in ['shiba','sloth','bear'] for path in sorted((ROOT/'assets/pet'/id).glob('*.webp'))]
        assert len(paths)==63
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:images=list(pool.map(image,paths))
        results.extend(images)
        errors.extend(item for item in images if not item.get('matches') or item.get('type')!='image/webp')
    except Exception as error:
        version=None;errors.append(str(error))
    report=dict(base=BASE,deployed_version=version,results=results,errors=errors)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(deployed_version=version,checked=len(results),errors=errors),ensure_ascii=False))
    return bool(errors)

if __name__=='__main__':raise SystemExit(main())
