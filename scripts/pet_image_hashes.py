"""Generate/check content keys for the 63 approved character frames (stdlib only)."""
import argparse, hashlib, json, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
START='// BEGIN GENERATED PET IMAGE HASHES\n'
END='// END GENERATED PET IMAGE HASHES\n'
def expected(root=ROOT):
    source=(root/'pet/config.js').read_text()
    frames=re.findall(r"'([^']+)'",source.split('frames: Object.freeze([')[1].split('])')[0])
    paths={f'{pet}/{frame}.webp' for pet in ['shiba','sloth','bear'] for frame in frames}
    actual={str(p.relative_to(root/'assets/pet')) for p in (root/'assets/pet').glob('*/*.webp') if p.parent.name != 'gifts'}
    if len(paths)!=63 or paths!=actual: raise ValueError(f'frame registration mismatch: {paths ^ actual}')
    return {p:hashlib.sha256((root/'assets/pet'/p).read_bytes()).hexdigest() for p in sorted(paths)}
def generated(root=ROOT):
    return START+'export const PET_IMAGE_HASHES = Object.freeze('+json.dumps(expected(root),indent=2)+');\n'+END
def check(root=ROOT):
    source=(root/'pet/config.js').read_text()
    if START not in source or source[source.index(START):source.index(END)+len(END)]!=generated(root):
        raise ValueError('stale/missing content keys; run python scripts/pet_image_hashes.py --write')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--write',action='store_true');args=a.parse_args()
    if args.write:
        p=ROOT/'pet/config.js';s=p.read_text();s=s[:s.index(START)] if START in s else s;p.write_text(s+generated())
    check();print('OK: 63 character content keys match image bytes')
