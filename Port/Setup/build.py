"""Compile the offline, single-file Windows x64 setup for Beta 4 Preview."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import tempfile

here = Path(__file__).resolve().parent
repo = here.parents[1]/"Beta1/GitHub"
dist = here.parent/"work"
icon = here.parent/"native/assets/Gamma.ico"
csc = Path(os.environ.get("WINDIR","C:/Windows"))/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"


def compile_setup(output, package, patch, manifest):
    if not output.resolve().is_relative_to(here) or output.is_symlink():
        raise ValueError("Quick Setup may write only inside Beta4/Setup")
    resources={"Disc.manifest":manifest,"Mark":repo/"media/gamma.png",
               "Black":repo/"Assets/GS06Exo2BlackItalic.ttf","SemiBold":repo/"Assets/GS06Exo2SemiBold.ttf",
               "Package.zip":package,"PrepareAssets.exe":here.parent/"native/out/PrepareAssets.exe"}
    refs=["System.Drawing","System.Windows.Forms","Microsoft.CSharp","System.IO.Compression",
          "System.IO.Compression.FileSystem","System.Core","System.Web.Extensions"]
    args=[str(csc),"/nologo","/target:winexe","/codepage:65001","/platform:x64","/optimize+"]
    args.extend("/r:"+ref+".dll" for ref in refs)
    args.extend("/resource:"+str(path)+","+name for name,path in resources.items())
    args.extend(["/win32icon:"+str(icon),"/out:"+str(output),"Art.cs","Setup.cs","Disc.cs","Options.cs",str(patch)])
    for path in [*resources.values(),patch,icon,csc]:
        if not path.is_file():
            raise FileNotFoundError(path)
    sp.run(args,cwd=here,env=dict(os.environ,TEMP=str(here),TMP=str(here)),check=True)


