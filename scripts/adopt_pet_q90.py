"""Adopt only the byte-exact approved Q90 set, after validating all 63 files."""
import argparse
import hashlib
from pathlib import Path
import shutil
from pet_originals import ROOT, approved

def adopt(source):
    rows=approved('q90')
    actual={str(p.relative_to(source)) for p in source.glob('*/*.webp')}
    if actual!=set(rows):raise ValueError('Incomplete/unexpected Q90 set')
    for key,row in rows.items():
        data=(source/key).read_bytes()
        if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('Unapproved Q90 bytes: '+key)
    for key in rows:shutil.copyfile(source/key,ROOT/'assets/pet'/key)
    print('63/63 approved Q90 SHA-256 and bytes matched; adopted')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path)
    adopt(parser.parse_args().source)
