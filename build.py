# -*- coding: utf-8 -*-
"""一键打包：python build.py [--no-clean]"""
import os, sys, shutil, subprocess

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(ROOT, '图标快速修改.py')
NAME = '图标快速修改'
BIN = 'IconFix'


def main():
    args = [
        sys.executable, '-m', 'PyInstaller',
        '--noconfirm', '--onefile', '--console',
        '--name', BIN,
        '--icon', os.path.join(ROOT, 'app.ico'),
        '--hidden-import', 'win32com.client',
        '--hidden-import', 'pythoncom',
        '--hidden-import', 'win32timezone',
        '--hidden-import', 'pywintypes',
        '--exclude-module', 'numpy',
        '--exclude-module', 'pandas',
        '--exclude-module', 'matplotlib',
        '--exclude-module', 'scipy',
        '--exclude-module', 'IPython',
        '--exclude-module', 'pytest',
        '--exclude-module', 'unittest',
        '--distpath', os.path.join(ROOT, 'dist'),
        '--workpath', os.path.join(ROOT, 'build'),
        '--specpath', ROOT,
        APP,
    ]
    if '--no-clean' not in sys.argv:
        args.insert(3, '--clean')
    print('>>>', ' '.join(args[2:]), '\n')
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode:
        return r.returncode

    built = os.path.join(ROOT, 'dist', BIN + '.exe')
    exe = os.path.join(ROOT, 'dist', NAME + '.exe')
    shutil.copy2(built, exe)
    os.remove(built)
    size = os.path.getsize(exe) / 1024 / 1024
    print(f'\n>>> 产物 {exe}  {size:.1f} MB')

    print('\n>>> 自检')
    r = subprocess.run([exe, '--selftest'], cwd=ROOT)
    if r.returncode:
        print('\n>>> 自检失败，产物不要发布')
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())