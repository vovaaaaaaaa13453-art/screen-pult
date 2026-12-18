import argparse, hashlib, os, shutil, subprocess, sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--dest',type=Path,default=Path(os.environ['LOCALAPPDATA'])/'Programs'/'ScreenPult')
p.add_argument('--no-shortcut',action='store_true')
p.add_argument('--no-start',action='store_true')
a=p.parse_args()
a.dest.mkdir(parents=True,exist_ok=True)
src=Path(getattr(sys,'_MEIPASS',Path(__file__).parent/'dist'))/'ScreenPult.exe'
dest=a.dest/'ScreenPult.exe'
temp=a.dest/'ScreenPult.exe.tmp'
shutil.copyfile(src,temp)
digest=lambda x: hashlib.sha256(x.read_bytes()).digest()
if digest(temp)!=digest(src):
 temp.unlink();raise RuntimeError('Installer copy failed integrity check')
temp.replace(dest)
if not a.no_shortcut:
 ps=r"""$w=New-Object -ComObject WScript.Shell; $l=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'Screen Pult.lnk')); $l.TargetPath=$env:SCREEN_PULT_INSTALL_DEST; $l.WorkingDirectory=(Split-Path $env:SCREEN_PULT_INSTALL_DEST); $l.Save()"""
 env=os.environ.copy();env['SCREEN_PULT_INSTALL_DEST']=str(dest.resolve())
 subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],env=env,check=True)
if not a.no_start:
 subprocess.Popen([str(dest.resolve())],cwd=dest.parent)
print(f'Installed: {dest}')
