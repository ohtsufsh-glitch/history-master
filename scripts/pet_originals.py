"""Immutable lossless source; never use shipping Q90 as compression input."""
import hashlib
import json
from pathlib import Path
import subprocess
ROOT = Path(__file__).resolve().parents[1]
COMMIT = '4b5a4dc57b92ec157c4a88f8dcd32e5a7142081d'

def approved(candidate):
    rows = json.loads((ROOT/'docs/pet-loading-189/capacity.json').read_text())['frames']
    result = {f"{r['pet']}/{r['frame']}.webp": r for r in rows if r['candidate'] == candidate}
    if len(result) != 63:
        raise ValueError('Expected 63 approved frames')
    return result

def extract(out):
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError('Extract immutable originals outside public checkout')
    paths = subprocess.check_output(['git','ls-tree','-r','--name-only',COMMIT,'assets/pet'],cwd=ROOT,text=True).splitlines()
    for path in paths:
        target = out/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(subprocess.check_output(['git','show',f'{COMMIT}:{path}'],cwd=ROOT))
    for key,row in approved('original').items():
        data = (out/'assets/pet'/key).read_bytes()
        if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256'] or data[12:16]!=b'VP8L':
            raise ValueError(f'Invalid immutable original: {key}')
    return out

if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('out',type=Path)
    extract(parser.parse_args().out)
