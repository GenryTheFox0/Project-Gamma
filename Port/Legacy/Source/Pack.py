"""Create Beta 1 from an existing, privately built Gamma runtime. No file discovery."""
from pathlib import Path
import hashlib,shutil,sys,re,zipfile,os
root=Path(__file__).resolve().parents[1]
src=Path(sys.argv[1]).resolve()
package=root/'Work/Package'
runtime=package/'Gamma/Direct'
runtime.mkdir(exist_ok=True,parents=True)
files=['incredible_hulk.exe','rexruntime.dll','rexgpu-xenos.dll','vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll','msvcp140_atomic_wait.dll','TracyClient.dll','LICENSE.txt','THIRD-PARTY-NOTICES.txt']
for f in files:
    b=((root/'Work/incredible_hulk.exe') if f=='incredible_hulk.exe' else src/f).read_bytes()
    if f in files[:3]:
        # Only the diagnostic __FILE__ prefix in our unsigned build. Keep string lengths and
        # terminators unchanged. Disallow private paths anywhere else.
        pattern=rb'[a-zA-Z]:[\\/][^\r\n\0"]{0,120}?[\\/]TRG[\\/]Dev[\\/]'
        def mapped(m):
            name=b'Gamma/'
            return name+(b'build'*(len(m[0])//5+2))[:len(m[0])-len(name)-1]+b'/'
        old=len(b);b,n=re.subn(pattern,mapped,b)
        assert len(b)==old and not re.search(rb'(?i)[a-z]:[\\/]Users[\\/]',b)
        print(f,'diagnostic source prefix count',n)
    (runtime/f).write_bytes(b)
if '--stage' in sys.argv:sys.exit(0)
art=['1.png','3.png','arrow0.png','arrow180.png','arrow270.png','arrow90.png','C.png','Dpad.png','E_mash.png','E.png','Enter.png','Esc.png','F.png','fx-signatures.bin','Gamma.ico','Gamma.png','GS06Exo2BlackItalic.ttf','GS06Exo2SemiBold.ttf','K.png','LS.png','M1_mash.png','M1.png','M2_mash.png','M2.png','OFL-Exo2.txt','Oswald-700.ttf','Oswald-OFL.txt','pc-prompts.bin','Q_mash.png','Q.png','R.png','RobotoCondensed-500.ttf','RobotoCondensed-OFL.txt','RS.png','Space_mash.png','Space.png','start.wav','switch.wav','Tab.png','tick.wav','cover.png','factory.png','alley.png','emergence.png']
outputs=['Project GAMMA.exe','README.txt','Gamma.version']+['Gamma/Direct/'+f for f in files]+['Gamma/Assets/'+f for f in art]
with zipfile.ZipFile(root/'Work/Package.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for s in outputs:
        f=package/s
        if not f.is_file():raise FileNotFoundError(f)
        z.write(f,s)
with zipfile.ZipFile(root/'Work/Package.zip') as z:
    assert z.testzip() is None and z.namelist()==outputs
    print('Packed',len(outputs),'entries')
