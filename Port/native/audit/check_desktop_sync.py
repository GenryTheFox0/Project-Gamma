import subprocess as sp
from pathlib import Path
import tempfile
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='Gamma-sync-') as name:
    exe=Path(name)/'sync.exe'
    sp.run(['clang++','-std=c++20','-O2','-I',str(here.parent),str(here/'check_desktop_sync.cpp'),'-o',str(exe),'-lsynchronization'],cwd=name,check=True)
    sp.run([exe],cwd=name,check=True,timeout=25)
