"""Shipping Q90 checks, independent of immutable original RGB checks."""
import hashlib
import json
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import unittest
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pet_originals import extract, approved, COMMIT
import pet_image_hashes

class ShippingTest(unittest.TestCase):
    def test_all_approved_frames_and_registration(self):
        rows=approved('q90')
        original_rows=approved('original')
        self.assertTrue(all(rows[k]['sha256']!=original_rows[k]['sha256'] for k in rows))
        self.assertEqual(set(rows),set(pet_image_hashes.expected()))
        pet_image_hashes.check()
        original_config=subprocess.check_output(['git','show',f'{COMMIT}:pet/config.js'],cwd=ROOT,text=True)
        # Includes pose ordering, feet ratio, mouth anchors, and character settings.
        self.assertEqual((ROOT/'pet/config.js').read_text().split(pet_image_hashes.START)[0],
                         original_config.split(pet_image_hashes.START)[0])
        with tempfile.TemporaryDirectory() as tmp:
            original=extract(Path(tmp))
            for key,row in rows.items():
                with self.subTest(frame=key):
                    path=ROOT/'assets/pet'/key;data=path.read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(),row['sha256'])
                    self.assertEqual(len(data),row['bytes'])
                    self.assertIn(b'VP8 ',data)
                    with Image.open(path) as image, Image.open(original/'assets/pet'/key) as source:
                        image.load()
                        self.assertEqual((image.format,image.size,image.mode),('WEBP',(512,512),'RGBA'))
                        alpha=image.getchannel('A');base=source.getchannel('A')
                        self.assertEqual(alpha.tobytes(),base.tobytes())
                        self.assertEqual(alpha.getbbox(),base.getbbox())
            # Pose/feet/mouth metadata remains original, never rewritten for Q90.
            for src in (original/'assets/pet').glob('*/*.json'):
                self.assertEqual(src.read_bytes(),(ROOT/'assets/pet'/src.relative_to(original/'assets/pet')).read_bytes())
        self.assertEqual(sum(r['bytes'] for r in rows.values()),2329572)
        self.assertEqual(sum(r['bytes'] for k,r in rows.items() if k.endswith('/sleep.webp')),111376)
