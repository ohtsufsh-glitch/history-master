"""Record only runtime versions and the browser selection used by runner tests."""
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys

from playwright.sync_api import sync_playwright


with sync_playwright() as playwright:
    executable = os.environ.get('HISTORY_MASTER_BROWSER') or shutil.which('chromium')
    browser_path = executable or playwright.chromium.executable_path
    report = {
        'python': sys.version,
        'playwright': importlib.metadata.version('playwright'),
        'greenlet': importlib.metadata.version('greenlet'),
        'platform': platform.platform(),
        'runner_image': {key: os.environ.get(key) for key in ['ImageOS', 'ImageVersion', 'RUNNER_OS', 'RUNNER_ARCH']},
        'browser_selection': 'explicit executable' if executable else 'Playwright bundled headless shell',
        'browser_path': browser_path,
    }
    try:
        version = subprocess.run([browser_path, '--version'], capture_output=True, text=True, timeout=10)
        report['browser_version'] = version.stdout.strip() or version.stderr.strip()
        report['browser_version_exit_code'] = version.returncode
    except (OSError, subprocess.TimeoutExpired) as error:
        report['browser_version_error'] = str(error)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
