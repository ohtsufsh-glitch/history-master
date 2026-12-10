import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('hashes',ROOT/'scripts/pet_image_hashes.py')
hashes=importlib.util.module_from_spec(spec);spec.loader.exec_module(hashes)
class ContentKeysTest(unittest.TestCase):
    def test_registration_and_stale_added_deleted_content(self):
        hashes.check()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);shutil.copytree(ROOT/'assets/pet',root/'assets/pet');shutil.copytree(ROOT/'pet',root/'pet')
            original=hashes.expected(root)
            (root/'index.html').write_text('const APP_VERSION = "v999.0.0";')
            self.assertEqual(hashes.expected(root),original)
            p=root/'assets/pet/shiba/sleep.webp';b=p.read_bytes();p.write_bytes(b+b'synthetic')
            self.assertNotEqual(hashes.expected(root)['shiba/sleep.webp'],original['shiba/sleep.webp'])
            with self.assertRaises(ValueError):hashes.check(root)
            p.write_bytes(b);p.unlink()
            with self.assertRaises(ValueError):hashes.expected(root)
            p.write_bytes(b);(p.parent/'unknown.webp').write_bytes(b)
            with self.assertRaises(ValueError):hashes.expected(root)
