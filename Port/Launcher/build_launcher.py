from pathlib import Path
import os,subprocess as sp,hashlib
here=Path(__file__).parent.resolve()
root=here.parents[1]
csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
res={'Hero':root/'Launcher/menu.png','Fist':here.parent/'native/assets/Gamma.ico',
     'Sky':here/'Art/City.png','Brazil':here/'Art/Factory.png','Captions':here/'Art/Titles.tsv',
     'GammaMark':root/'Beta1/GitHub/media/gamma.png',
     'Title':root/'Launcher/Fonts/Oswald-700.ttf','Body':root/'Launcher/Fonts/RobotoCondensed-500.ttf'}
out=here/'Project GAMMA.exe'
def build():
    args=[str(csc),'/nologo','/target:winexe','/optimize+','/platform:x64','/codepage:65001',
      '/win32icon:'+str(res['Fist']),'/out:'+str(out),'/r:System.Drawing.dll','/r:System.Windows.Forms.dll',
      '/r:System.dll','/r:System.Core.dll']
    args.extend('/resource:'+str(file)+','+name for name,file in res.items())
    for lib in ('PresentationCore','WindowsBase'):args.append('/r:'+str(csc.parent/'WPF'/(lib+'.dll')))
    args.extend(['Settings.cs','Launcher.cs','Window.cs','Verify.cs','Pages.cs','Library.cs','Soundtrack.cs'])
    sp.run(args,cwd=here,check=True)
    print(out,hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':build()
