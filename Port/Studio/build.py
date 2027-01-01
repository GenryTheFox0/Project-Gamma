"""Build the portable Windows x64 Project GAMMA mod manager."""
from pathlib import Path
import os,subprocess
here = Path(__file__).resolve().parent
assets = here.parents[1]/"Gamma/Assets"
compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
target = here/"Gamma Studio.exe"
subprocess.run([compiler,"/nologo","/optimize+","/target:winexe","/platform:x64","/codepage:65001",
    "/r:System.Drawing.dll","/r:System.Windows.Forms.dll","/r:System.Web.Extensions.dll","/r:System.Core.dll",
    "/win32icon:"+str(assets/"Gamma.ico"),"/resource:"+str(assets/"GS06Exo2BlackItalic.ttf")+",Display",
    "/out:"+str(target),"Canvas.cs","Library.cs","Studio.cs"],cwd=here,env=dict(os.environ,TEMP=str(here),TMP=str(here)),check=True)
print(target, target.stat().st_size)

