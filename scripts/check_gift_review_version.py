#!/usr/bin/env python3
"""Normal version policy, with the explicitly approved, narrowly scoped P1 review exception."""
import os
import subprocess
from check_app_version import git, check_versions, is_app_path
from bump_app_version import find_version
BASE = 'bd22f40d31a780307d2c69bc76d94ae6b8091bb2'
if os.environ.get('GIFT_P1_REVIEW') != '1':
    print(check_versions('origin/main','HEAD'))
else:
    assert git('rev-parse','origin/main').strip() == BASE, 'Exception requires the approved main commit'
    for ref in ['origin/main','HEAD']:
        assert find_version(git('show',f'{ref}:index.html'))['version']=='v1.7.82'
    paths=git('diff','--name-only','origin/main','HEAD').splitlines()
    assert {p for p in paths if is_app_path(p)} == {'pet/gifts.js','pet/gift-config.js'}
    subprocess.run(['node','tests/pet_gifts_refactor_test.mjs'],check=True)
    print('OK: approved P1 review exception; v1.7.82 unchanged, exact accepted-model equivalence verified, only two pure model files differ.')
