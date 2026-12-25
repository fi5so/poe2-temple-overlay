"""Пакет для Microsoft Store: build\\store\\TempleOverlay.msix. Имя и издатель берутся из identity.json (их выдаёт Partner Center).

Сайт Temple Solver кладём внутрь: магазин не разрешает скачивать код после установки.
"""
import glob
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'build' / 'store'
SITE = OUT / 'site'
ident = json.loads((ROOT / 'store' / 'identity.json').read_text(encoding='utf-8'))
version = re.search(r"^VERSION = '([\d.]+)'", (ROOT / 'temple.py').read_text(encoding='utf-8'), re.M)[1]
KEEP = ('.mjs', '.webp', '.png', '.svg', '.css', '.html')

shutil.rmtree(OUT, ignore_errors=True)
SITE.mkdir(parents=True)
ask = urllib.request.Request(f"https://codeload.github.com/HonorCodes/a-temple-solver/tar.gz/{ident['solver']}", headers={'User-Agent': 'TempleOverlay'})
with tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(ask, timeout=60).read())) as tar:
    for f in tar:
        name = f.name.split('/', 1)[-1]
        if f.isfile() and '..' not in name and not name.startswith(('docs/', 'test')) and (name.endswith(KEEP) or name == 'LICENSE'):
            (SITE / name).parent.mkdir(parents=True, exist_ok=True)
            (SITE / name).write_bytes(tar.extractfile(f).read())

data = [f'--add-data={ROOT / name};.' for name in ('bridge.js', 'config.json', 'icon.ico', 'LICENSE')]
subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed', '--log-level=WARN', '--name=TempleOverlay',
                f'--icon={ROOT / "icon.ico"}', f'--specpath={OUT}', f'--workpath={OUT / "work"}', f'--distpath={OUT}',
                *data, f'--add-data={SITE};site', str(ROOT / 'temple.py')], check=True)

app = OUT / 'TempleOverlay'
(app / 'Assets').mkdir()
icon = Image.open(ROOT / 'icon.ico')
icon.size = max(icon.info['sizes'])
icon = icon.convert('RGBA')
for name, size in (('StoreLogo', 50), ('Square150', 150), ('Square44', 44), ('Square44.targetsize-44_altform-unplated', 44)):
    icon.resize((size, size), Image.LANCZOS).save(app / 'Assets' / f'{name}.png')
text = (ROOT / 'store' / 'AppxManifest.xml').read_text(encoding='utf-8')
for key, value in {'NAME': ident['name'], 'PUBLISHER': ident['publisher'], 'AUTHOR': ident['author'], 'TITLE': ident['title'], 'VERSION': version}.items():
    text = text.replace(f'@{key}@', value)
(app / 'AppxManifest.xml').write_text(text, encoding='utf-8')
tool = sorted(glob.glob(r'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe'))[-1]
subprocess.run([tool, 'pack', '/o', '/d', str(app), '/p', str(OUT / 'TempleOverlay.msix')], check=True, stdout=subprocess.DEVNULL)
print('ok', version, (OUT / 'TempleOverlay.msix').stat().st_size)
