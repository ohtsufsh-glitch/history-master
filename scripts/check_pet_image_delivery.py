#!/usr/bin/env python3
"""Read-only audit of the public Pages deployment, independent of the PR preview."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request
from pet_originals import approved

ROOT=Path(__file__).resolve().parents[1]
BASE='https://ohtsufsh-glitch.github.io/history-master/'

def fetch(path):
    with urllib.request.urlopen(BASE+path,timeout=25) as response:
        if response.status != 200:raise ValueError('unexpected HTTP status: '+str(response.status))
        return response.status,response.headers.get('Content-Type'),response.read()

def manifest(version):
    # Explicit reviewed release mapping. Unknown releases fail closed.
    releases = {'v1.7.88': 'original'}
    releases['v1.7.89'] = 'q90'
    releases['v1.7.90'] = 'q90'
    releases['v1.7.91'] = 'q90'
    releases['v1.7.92'] = 'q90'
    releases['v1.7.93'] = 'q90'
    releases['v1.7.94'] = 'q90'
    releases['v1.7.95'] = 'q90'
    releases['v1.7.96'] = 'q90'
    releases['v1.7.97'] = 'q90'
    releases['v1.7.98'] = 'q90'
    releases['v1.7.99'] = 'q90'
    releases['v1.7.100'] = 'q90'
    releases['v1.7.101'] = 'q90'
    releases['v1.7.102'] = 'q90'
    releases['v1.7.103'] = 'q90'
    releases['v1.7.104'] = 'q90'
    releases['v1.7.105'] = 'q90'
    releases['v2.0.0'] = 'q90'
    if version not in releases:
        raise ValueError('unapproved deployed version: '+version)
    return approved(releases[version])

def validate_image(body, kind, row):
    if kind != 'image/webp' or len(body) != row['bytes'] or hashlib.sha256(body).hexdigest() != row['sha256']:
        raise ValueError('deployed MIME/size/content mismatch')

def main():
    results=[];errors=[];version=None
    try:
        _,_,page=fetch('')
        version=re.search(rb'const APP_VERSION = "(v\d+\.\d+\.\d+)";',page)[1].decode()
        expected_assets=manifest(version)
        for path in ['pet/','pet/formal.html','pet/gift-trial.html','pet/pet.js','pet/storage.js']:
            status,kind,body=fetch(path+('' if path.endswith('/') else '?v='+version[1:]))
            refs=re.findall(rb'\?v=(\d+\.\d+\.\d+)',body)
            results.append(dict(path=path,status=status,type=kind,versions=sorted(set(v.decode() for v in refs))))
            if not refs or any(v.decode()!=version[1:] for v in refs):errors.append('identifier mismatch: '+path)
        # The deployed main may still use the previous loader until this PR is merged.
        _,_,config=fetch('pet/config.js?v='+version[1:])
        match=re.search(rb'export const PET_IMAGE_HASHES = Object.freeze\((\{.*?\})\);',config,re.S)
        hashes=json.loads(match[1]) if match else None
        expected_hashes={key:row['sha256'] for key,row in expected_assets.items()}
        if hashes != expected_hashes:raise ValueError('deployed character hash registration/content mismatch')
        refs=re.findall(rb'\?v=(\d+\.\d+\.\d+)',config)
        if any(v.decode()!=version[1:] for v in refs):raise ValueError('identifier mismatch: config')
        def image(path):
            key=path.removeprefix('assets/pet/')
            query='?asset='+hashes[key] if hashes is not None else '?v='+version[1:]
            url=BASE+path+query
            try:
                status,kind,body=fetch(path+query)
                validate_image(body,kind,expected_assets[key])
                if hashes is not None and hashlib.sha256(body).hexdigest()!=hashes[key]:raise ValueError('deployed content hash mismatch')
                return dict(path=path,url=url,status=status,type=kind,bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),matches=True)
            except Exception as error:return dict(path=path,url=url,error=str(error))
        paths=['assets/pet/'+key for key in sorted(expected_assets)]
        assert len(paths)==63
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:images=list(pool.map(image,paths))
        results.extend(images)
        errors.extend(item for item in images if not item.get('matches') or item.get('type')!='image/webp')
    except Exception as error:
        errors.append(str(error))
    report=dict(base=BASE,deployed_version=version,results=results,errors=errors)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(deployed_version=version,checked=len(results),errors=errors),ensure_ascii=False))
    return bool(errors)

if __name__=='__main__':raise SystemExit(main())
