#!/usr/bin/env python3
"""Install the third-party tools the checks need into git-ignored external/ (never committed):
  external/plaxtony/node_modules/plaxtony  Galaxy type checker (npm plaxtony 1.10.5, MIT)
  external/TriggerLibs                     Blizzard trigger library definitions from Talv/sc2-data-trigger (for checking only)
  external/kokoro/{kokoro-v1.0.onnx,voices-v1.0.bin}  Kokoro-82M TTS model (Apache-2.0)
  external/stormlib/libstorm.so            optional: StormLib, for MPQ format 3 archives (build from github.com/ladislav-zezula/StormLib)
Usage: python3 tools/sc2/fetch_external.py [--no-voice]"""
import argparse, os, subprocess, shutil, tempfile, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
EXT = os.path.join(ROOT, 'external')
KOKORO_BASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0'
KOKORO_FILES = ('kokoro-v1.0.onnx', 'voices-v1.0.bin')


def _download(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.part'
    req = urllib.request.Request(url, headers={'User-Agent': 'StarSkillForge-fetch-external/1.0'})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, 'wb') as out:
        shutil.copyfileobj(resp, out)
    os.replace(tmp, dest)


def _fetch_kokoro():
    existing_dirs = [os.environ.get('VSF_KOKORO_DIR', ''), os.path.join(EXT, 'kokoro'), os.path.expanduser('~/tts/kokoro')]
    for d in existing_dirs:
        if d and all(os.path.isfile(os.path.join(d, f)) for f in KOKORO_FILES):
            print('Kokoro TTS model already present in', d)
            return
    dest_dir = os.path.join(EXT, 'kokoro')
    os.makedirs(dest_dir, exist_ok=True)
    for name in KOKORO_FILES:
        dest = os.path.join(dest_dir, name)
        if not os.path.isfile(dest):
            url = f'{KOKORO_BASE}/{name}'
            print('Downloading', url)
            _download(url, dest)


def main():
    ap = argparse.ArgumentParser(description='Fetch external dependencies for StarSkillForge.')
    ap.add_argument('--no-voice', action='store_true', help='Skip downloading the ~350 MB Kokoro TTS model files')
    args = ap.parse_args()

    os.makedirs(EXT, exist_ok=True)
    p = os.path.join(EXT, 'plaxtony')
    if not os.path.isdir(os.path.join(p, 'node_modules', 'plaxtony')):
        os.makedirs(p, exist_ok=True)
        subprocess.run(['npm', 'install', '--prefix', p, 'plaxtony@1.10.5', 'vscode-languageserver-textdocument'], check=True)
    t = os.path.join(EXT, 'TriggerLibs')
    if not os.path.isdir(t):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(['git', 'clone', '--depth', '1', '--filter=blob:none', '--sparse', 'https://github.com/Talv/sc2-data-trigger', td], check=True)
            subprocess.run(['git', '-C', td, 'sparse-checkout', 'set', 'mods/core.sc2mod/base.sc2data/TriggerLibs'], check=True)
            shutil.copytree(os.path.join(td, 'mods', 'core.sc2mod', 'base.sc2data', 'TriggerLibs'), t)
    if not args.no_voice:
        _fetch_kokoro()
    if not os.path.exists(os.path.join(EXT, 'stormlib', 'libstorm.so')):
        print('StormLib not found: maps are written as MPQ format 0 (pure Python). For the Blizzard-style format 3 container build '
              'StormLib (https://github.com/ladislav-zezula/StormLib) and copy libstorm.so to external/stormlib/ or set VSF_STORMLIB.')
    print('external tools ready in', EXT)


if __name__ == '__main__': main()
