"""Create the editor distribution from the same audited input as the PC setup."""
from build_v1 import *
from pathlib import PurePosixPath
STAGE=HERE/'SDK-Standalone'
ARCHIVE=PUBLISH/'Project-GAMMA-v1.0.0-Mod-SDK-Windows-x64.zip'
OFFLINE=PUBLISH/'Project-GAMMA-v1.0.0-Windows-x64-Full-Setup.exe'

def sdk():
    require(sha(CAND/'GammaBeta4.exe')==json.loads((HERE/'QA/result.json').read_text())['player'],'Rebuild the V1 package first')
    require(sha(WORK/'tools.zip')==json.loads((HERE/'QA/result.json').read_text())['sdk_tools'],'SDK changed during build')
    STAGE.mkdir(exist_ok=True)
    require(STAGE.resolve().parent==HERE,'unexpected staging folder')
    targets={}
    with zipfile.ZipFile(WORK/'tools.zip') as kit:
        for entry in kit.namelist():
            if entry.startswith(('SDK/','licenses/SDK/')) or entry=='Gamma Studio.exe':
                targets[entry]=kit.read(entry)
    with zipfile.ZipFile(ROOT/'Beta4/work/Package.zip') as base:
        targets['Gamma World.exe']=base.read('Gamma World.exe')
        for file in base.namelist():
            if file.startswith('licenses/') and file.endswith('.txt'):
                targets[file]=base.read(file)
    targets['Start-here.txt']=(HERE/'SDK-Readme.txt').read_bytes()
    require(targets['SDK/addresses.bin']==addresses(),'Stale SDK symbols')
    require({'SDK/Symbols/README.ru.md','SDK/Symbols/gamma_symbols.py','SDK/Gamma SDK.exe','SDK/Runtime/python310.dll','SDK/Guide.md'}<=targets.keys(),'Insufficient SDK bundle')
    require(not any(k.endswith(('.log','.sav','.arc','.xex','.gdat','.dds','.png','.pk3','.pdb','.tsv','.wav','.mp3','.key','.ini','.csv','.pem','.blend','.iso')) for k in targets),'Out of scope resource')
    with zipfile.ZipFile(ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for k,b in sorted(targets.items()):
            dst=STAGE/k
            require(not PurePosixPath(k).is_absolute() and '..' not in k.split('/') and ':' not in k and dst.resolve().is_relative_to(STAGE),'unexpected path')
            dst.parent.mkdir(exist_ok=True,parents=True)
            if not dst.is_file() or dst.read_bytes()!=b:dst.write_bytes(b)
            z.writestr(k,b)
    with zipfile.ZipFile(ARCHIVE) as z:require(z.testzip() is None,'damaged release')
    (PUBLISH/'SHA256SUMS.txt').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in (OFFLINE,ZIP,ARCHIVE) if f.is_file()),encoding='ascii')
    print(ARCHIVE.name,len(targets),'files',ARCHIVE.stat().st_size,sha(ARCHIVE))
if __name__=='__main__':sdk()
