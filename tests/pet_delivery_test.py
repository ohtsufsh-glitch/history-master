import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import check_pet_image_delivery as audit
from pet_originals import COMMIT
import subprocess
import json

class DeliveryTest(unittest.TestCase):
    def test_old_new_and_unknown_releases(self):
        for version,candidate in [('v1.7.88','original'),('v1.7.89','q90'),('v1.7.90','q90'),('v1.7.91','q90'),('v1.7.92','q90'),('v1.7.93','q90'),('v1.7.94','q90'),('v1.7.95','q90'),('v1.7.96','q90'),('v1.7.97','q90'),('v1.7.98','q90'),('v1.7.99','q90'),('v1.7.100','q90'),('v1.7.101','q90'),('v1.7.102','q90'),('v1.7.103','q90'),('v1.7.104','q90'),('v1.7.105','q90')]:
            rows=audit.manifest(version)
            self.assertEqual(len(rows),63)
            for key,row in rows.items():
                body=(subprocess.check_output(['git','show',f'{COMMIT}:assets/pet/{key}'],cwd=ROOT) if candidate=='original' else (ROOT/'assets/pet'/key).read_bytes())
                audit.validate_image(body,'image/webp',row)
                for bad,kind in [(body+b'x','image/webp'),(bytes([body[0]^1])+body[1:],'image/webp'),(body,'text/html')]:
                    with self.assertRaises(ValueError):audit.validate_image(bad,kind,row)
        with self.assertRaises(ValueError):audit.manifest('v1.7.999')

    def test_full_audit_and_invalid_identifiers(self):
        for version in ['v1.7.88','v1.7.89','v1.7.90','v1.7.91','v1.7.92','v1.7.93','v1.7.94','v1.7.95','v1.7.96','v1.7.97','v1.7.98','v1.7.99','v1.7.100','v1.7.101','v1.7.102','v1.7.103','v1.7.104','v1.7.105']:
            rows=audit.manifest(version)
            hashes={k:v['sha256'] for k,v in rows.items()}
            def fetch(path):
                if not path:return 200,'text/html',f'const APP_VERSION = "{version}";'.encode()
                if path.startswith('assets/pet/'):
                    key=path.split('?')[0].removeprefix('assets/pet/')
                    body=(subprocess.check_output(['git','show',f'{COMMIT}:assets/pet/{key}'],cwd=ROOT) if version=='v1.7.88' else (ROOT/'assets/pet'/key).read_bytes())
                    return 200,'image/webp',body
                if path.startswith('pet/config.js'):
                    return 200,'text/javascript',('export const PET_IMAGE_HASHES = Object.freeze('+json.dumps(hashes)+');').encode()
                return 200,'text/html',f'?v={version[1:]}'.encode()
            with patch.object(audit,'fetch',fetch),patch.object(sys,'argv',['audit']):
                self.assertFalse(audit.main())
            def bad_identifier(path):
                return (200,'text/javascript',b'?v=0.0.0') if path.startswith('pet/storage.js') else fetch(path)
            with patch.object(audit,'fetch',bad_identifier),patch.object(sys,'argv',['audit']):
                self.assertTrue(audit.main())
            hashes['shiba/sleep.webp']='0'*64
            with patch.object(audit,'fetch',fetch),patch.object(sys,'argv',['audit']):
                self.assertTrue(audit.main())
