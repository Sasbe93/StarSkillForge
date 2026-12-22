#!/usr/bin/env python3
"""Install the third-party tools the checks need into git-ignored external/ (never committed):
  external/plaxtony/node_modules/plaxtony  Galaxy type checker (npm plaxtony 1.10.5, MIT)
  external/TriggerLibs                     Blizzard trigger library definitions from Talv/sc2-data-trigger (for checking only)
  external/stormlib/libstorm.so            optional: StormLib, for MPQ format 3 archives (build from github.com/ladislav-zezula/StormLib)
Usage: python3 tools/sc2/fetch_external.py"""
import os, subprocess, shutil, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); EXT = os.path.join(ROOT, 'external')

def main():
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
    if not os.path.exists(os.path.join(EXT, 'stormlib', 'libstorm.so')):
        print('StormLib not found: maps are written as MPQ format 0 (pure Python). For the Blizzard-style format 3 container build '
              'StormLib and copy libstorm.so to external/stormlib/ or set VSF_STORMLIB.')
    print('external tools ready in', EXT)

if __name__ == '__main__': main()
