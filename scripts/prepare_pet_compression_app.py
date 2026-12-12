"""Prepare a PRIVATE benchmark app; preserve originals and shipping hashes.
python scripts/prepare_pet_compression_app.py /tmp/pet189-base /tmp/pet189-private/q85 /tmp/pet189-q85
"""
import argparse, shutil, subprocess, sys, tempfile
from pet_originals import extract
from pathlib import Path
from PIL import Image, ImageChops
ROOT=Path(__file__).resolve().parents[1]
def prepare(source,images,out):
 out=out.resolve()
 if out==ROOT or ROOT in out.parents or out.exists():raise ValueError('Use a new directory outside checkout')
 if len(list(images.glob('*/*.webp')))!=63:raise ValueError('Expected exactly 63 candidate frames')
 original_temp=tempfile.TemporaryDirectory()
 original_root=extract(Path(original_temp.name))
 for p in images.glob('*/*.webp'):
  with Image.open(p) as candidate, Image.open(original_root/'assets/pet'/p.relative_to(images)) as original:
   candidate.load();assert candidate.size==original.size==(512,512)
   assert ImageChops.difference(candidate.convert('RGBA').getchannel('A'),original.convert('RGBA').getchannel('A')).getbbox() is None
 shutil.copytree(source,out,ignore=shutil.ignore_patterns('.git','__pycache__'))
 for src in images.glob('*/*.webp'):shutil.copyfile(src,out/'assets/pet'/src.relative_to(images))
 subprocess.run([sys.executable,str(out/'scripts/pet_image_hashes.py'),'--write'],check=True)
 print(out)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('images',type=Path);p.add_argument('out',type=Path);a=p.parse_args();prepare(a.source,a.images,a.out)
