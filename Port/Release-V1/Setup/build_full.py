"""Rebuild the V1 offline installer from the vetted Beta 4 tooling, with the V1 runtime and SDK."""
from build_v1 import *
FULL=HERE/'Full'
OUT=PUBLISH/'Project-GAMMA-v1.0.0-Windows-x64-Full-Setup.exe'
WORKZIP=WORK/'Full.zip'
FULL.mkdir(exist_ok=True)
os.environ['GAMMA_PLAYER']=str(CAND/'GammaBeta4.exe')
player=verified_player()
meta=json.loads((HERE/'QA/result.json').read_text())
require(sha(player)==meta['player'] and sha(WORK/'Project GAMMA.exe')==meta['launcher'],'Rebuild patch first')
require(sha(WORK/'tools.zip')==meta['sdk_tools'],'Invalid bundle')
base=ROOT/'Beta4/work/Package.zip'
require(sha(base)=='0bab11e4f02714cea59474d52dadc52953cc62f87598d1c04d98822579f57573','baseline')
for name in ['Art','Setup','Disc','Options','PatchRU']:
    s=(COMM/'Setup'/(name+'.cs')).read_text(encoding="utf-8-sig")
    s=s.replace('Beta 4 Preview','1.0.0').replace('0.4.7.0','1.0.0.0').replace('BETA  4','V1.0')
    (FULL/(name+'.cs')).write_text(s,encoding='utf-8')
with zipfile.ZipFile(base) as old, zipfile.ZipFile(WORK/'tools.zip') as kit, zipfile.ZipFile(WORKZIP,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as z:
    for name in old.namelist():
        if name.startswith('SDK/') or name in ('Gamma/Direct/GAMMA.exe','Project GAMMA.exe','Gamma Studio.exe','README.txt','Gamma.version'): continue
        require(not name.lower().endswith(('.arc','.gdat','.xex','.sav','.log','.pdb','.tsv','.pem','.key','.usm','.iso','.blend')),name)
        z.writestr(name,old.read(name))
    for name in kit.namelist():
        if name!='README-V1.txt':z.writestr(name,kit.read(name))
    z.write(player,'Gamma/Direct/GAMMA.exe')
    z.write(WORK/'Project GAMMA.exe','Project GAMMA.exe')
    z.writestr('Gamma.version',b'1.0.0\r\n')
    z.write(HERE/'Full-Readme.txt','README.txt')
    require(len(z.namelist())==len(set(n.lower() for n in z.namelist())),'duplicate path')
with zipfile.ZipFile(WORKZIP) as z:
    require(z.testzip() is None,'bad package')
    require(z.read('Gamma.version').strip()==b'1.0.0' and z.read('Gamma/Direct/GAMMA.exe')==player.read_bytes(),'bad player')
    require('SDK/Symbols/symbols.tsv' not in z.namelist() and 'SDK/Symbols/gamma_symbols.py' in z.namelist(),'symbols')
    print('full contents',len(z.namelist()),flush=True)
fund=ROOT/'Beta1/GitHub'
res={'Disc.manifest':ROOT/'Beta4/Publication-0.4.7/Main/Source/Disc.manifest','Mark':fund/'media/gamma.png','Black':fund/'Assets/GS06Exo2BlackItalic.ttf','SemiBold':fund/'Assets/GS06Exo2SemiBold.ttf','Package.zip':WORKZIP,'PrepareAssets.exe':ROOT/'Beta4/native/out/PrepareAssets.exe'}
refs=[a+'.dll' for a in ('System.Drawing','System.Windows.Forms','Microsoft.CSharp','System.IO.Compression','System.IO.Compression.FileSystem','System.Core','System.Web.Extensions')]
compile_exe(OUT,refs,[FULL/(a+'.cs') for a in ('Art','Setup','Disc','Options','PatchRU')],res,COMM/'native/assets/Gamma.ico')
for mode in ('--preview','--options-preview'):
    screenshot=HERE/'QA'/(mode[2:]+'.png')
    if screenshot.exists():screenshot.unlink()
    sp.run([OUT,mode,screenshot,'--ui-english'],check=True,cwd=HERE,timeout=40)
    require(screenshot.stat().st_size>10000,'preview missing')
(PUBLISH/'SHA256SUMS.txt').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in (ZIP,OUT) if f.exists()),encoding='ascii')
print(OUT,OUT.stat().st_size,sha(OUT),flush=True)

