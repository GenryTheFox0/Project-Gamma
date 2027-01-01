"""Build the stand-alone *patch program*. A local Beta 4 v0.4.7 installation supplies all base content."""
import hashlib, json, os, re, struct, subprocess as sp, sys, zipfile
from pathlib import Path
from player_source import verified_player
HERE=Path(__file__).resolve().parent
BETA=HERE.parents[1]
ROOT=BETA.parent
COMM=ROOT/'Community-048'
BASE=ROOT/'Beta4/Play'
CAND=BETA/'Candidate'
WORK=HERE/'work'
PUBLISH=HERE/'Publish'
SDK=BETA/'Play-HD/SDK'
CSC=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
EXE=PUBLISH/'Gamma-1.0.0-Update-from-0.4.7.exe'
ZIP=PUBLISH/'Project-GAMMA-v1.0.0-Windows-x64-Update-from-v0.4.7.zip'
def require(x,msg):
    if not x: raise RuntimeError(msg)
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for buf in iter(lambda:f.read(1<<20),b''): h.update(buf)
    return h.hexdigest()
def compile_exe(output,refs,sources,resources,icon=None):
    cmd=[str(CSC),'/nologo','/target:winexe','/optimize+','/platform:x64','/codepage:65001','/out:'+str(output)]
    if icon:cmd.append('/win32icon:'+str(icon))
    cmd.extend('/r:'+str(s) for s in refs)
    cmd.extend('/resource:'+str(f)+','+k for k,f in resources.items())
    cmd.extend(str(f) for f in sources)
    sp.run(cmd,cwd=HERE,check=True)
def launcher():
    exe=WORK/'Project GAMMA.exe'
    src=HERE/'Launcher'
    art=COMM/'Launcher/Art'
    res={'Hero':ROOT/'Launcher/menu.png','Fist':COMM/'native/assets/Gamma.ico',
         'Sky':art/'City.png','Brazil':art/'Factory.png','Captions':art/'Titles.tsv',
         'GammaMark':ROOT/'Beta1/GitHub/media/gamma.png','Title':ROOT/'Launcher/Fonts/Oswald-700.ttf',
         'Body':ROOT/'Launcher/Fonts/RobotoCondensed-500.ttf'}
    refs=['System.IO.Compression.dll','System.Drawing.dll','System.Windows.Forms.dll','System.dll','System.Core.dll',
          CSC.parent/'WPF/PresentationCore.dll',CSC.parent/'WPF/WindowsBase.dll']
    compile_exe(exe,refs,[src/(a+'.cs') for a in ('Settings','Launcher','Window','Verify','Pages','Library','Soundtrack','HD','Layout')]+[HERE.parents[1]/'Studio/Canvas.cs'],res,res['Fist'])
    return exe
def delta(old,new,path):
    generator=WORK/'Delta.exe'
    if not generator.exists() or generator.stat().st_mtime < (HERE/'Delta.cs').stat().st_mtime:sp.run([CSC,'/nologo','/platform:x64','/out:'+str(generator),HERE/'Delta.cs'],check=True,cwd=HERE)
    if path.exists() and (WORK/'files.tsv').exists():
        prev=next((line.split('\t') for line in (WORK/'files.tsv').read_text().splitlines() if '\t'+path.name+'\t' in line),None)
        if prev and prev[2]==sha(old) and prev[5]==sha(path) and prev[6]==sha(new):return
    if path.exists():path.unlink()
    sp.run([generator,old,new,path],cwd=WORK,check=True)
    require(path.stat().st_size < (12<<20 if path.name=='0.delta' else 1<<20),'unexpectedly large delta')
def addresses():
    mapfile=CAND/'Beta5.map'
    exe=CAND/'GammaBeta4.exe'
    require(abs(mapfile.stat().st_mtime-exe.stat().st_mtime)<30,'regenerate matched linker map')
    rows=re.findall(rb'__imp__sub_([A-F0-9]{8})\s+([0-9a-f]{16})\s',mapfile.read_bytes())
    vals={int(k,16):int(v,16)-0x140000000 for k,v in rows}
    previous=(SDK/'addresses.bin').read_bytes()
    require(previous[:5]==b'GADR2' and vals.keys()==dict(struct.iter_unpack('<II',previous[5:])).keys(),'address keys changed')
    require(min(vals.values())>0 and max(vals.values())<exe.stat().st_size,'bad address')
    print('Address records',len(vals))
    return b'GADR2'+b''.join(struct.pack('<II',k,v) for k,v in sorted(vals.items()))
def tools(player):
    template=COMM/'PatchC/tools.zip'
    require(sha(template)=='f4e6fbb2fdb590d515704f69eb9dbfb569a06f92d3e4ae0fb756a5897077d36a','toolkit changed')
    names=set()
    with zipfile.ZipFile(template) as base, zipfile.ZipFile(WORK/'tools.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        def add(name,data):
            require('..' not in name and ':' not in name and name.lower() not in names and not name.lower().endswith(('.arc','.gdat','.dds','.sav','.xex','.log','.pdb','.tsv','.pem','.key','.ini','.mp3','.wav','.usm','.png','.iso','.blend')),name)
            names.add(name.lower())
            if name in ('SDK/Guide.md','SDK/Guide.ru.md','COMMUNITY.md','COMMUNITY.ru.md'):
                data=data.decode('utf-8-sig').replace('Community Test 1','1.0.0').replace('Тестовая сборка 1','1.0.0').replace('This editor writes Beta 4-compatible mod layouts.','This editor writes mod layouts compatible with GAMMA 1.0.0.').replace('Этот редактор собирает моды для Beta 4.','Этот редактор собирает моды для GAMMA 1.0.0.').encode()
            z.writestr(name,data)
        for key in base.namelist():
            if key=='SDK/addresses.bin':add(key,addresses())
            elif key.startswith('SDK/') and '/' not in key[4:]:add(key,(SDK/key[4:]).read_bytes())
            elif key.startswith(('SDK/Runtime/','licenses/SDK/')) or key in ('Gamma Studio.exe','COMMUNITY.md','COMMUNITY.ru.md'):add(key,base.read(key))
            else:raise ValueError(key)
        symbols=[]
        for f in sorted((SDK/'Symbols').glob('*')):
            if f.suffix.lower() not in ('.md','.py') or not f.is_file():continue
            data=f.read_bytes()
            require(not re.search(rb'[A-Za-z]:[\\/](?:Users|Hulk_XEX_GENRY|CodexLiveData)',data,re.I),'personal path in '+f.name)
            symbols.append(f.name);add('SDK/Symbols/'+f.name,data)
        require(set(symbols)=={'gamma_symbols.py','README.ru.md'},'Symbol helper and guide required')
        ps=(BETA/'native/assets/ps-prompts.bin').read_bytes()
        require(ps[:8]==b'GPC2\x15\0\0\0' and len(ps)==2163284,'PS glyph pack missing')
        add('Gamma/Assets/ps-prompts.bin',ps)
        add('README-V1.txt',(HERE/'Readme.txt').read_bytes())
        print('Toolkit',len(names),'files. Symbols',symbols)
    with zipfile.ZipFile(WORK/'tools.zip') as z:require(z.testzip() is None,'damaged tool zip')
def build():
    for d in (WORK,PUBLISH,HERE/'QA'):d.mkdir(exist_ok=True)
    os.environ['GAMMA_PLAYER']=str(CAND/'GammaBeta4.exe')
    player=verified_player()
    digest=sha(player)
    baseline=HERE/'baseline.tsv'
    require(sha(baseline)=='71ffdcf9cdd9c609e25a3f9555551bdae1b3e3bfd099c78a6b9d975c73b9c457','source manifest changed')
    rows=[line.split('\t') for line in baseline.read_text().splitlines()]
    require(len(rows)==263 and [r[0] for r in rows[:2]]==['Gamma/Direct/GAMMA.exe','Project GAMMA.exe'],'invalid manifest')
    for row,new in zip(rows[:2],[player,launcher()]):
        old=BASE/row[0]
        require(sha(old)==row[2],'baseline file mismatch '+row[0])
        path=WORK/row[4]
        delta(old,new,path)
        row[5:]=[sha(path),sha(new)]
        print(row[0],row[6],path.stat().st_size,flush=True)
    (WORK/'files.tsv').write_bytes('\n'.join('\t'.join(r) for r in rows).encode())
    tools(player)
    require(sha(player)==digest==rows[0][6],'Player changed during build')
    compile_exe(EXE,['System.Drawing.dll','System.Windows.Forms.dll','System.IO.Compression.dll','System.Core.dll'],
                [HERE/'Install.cs'],{f:WORK/f for f in ['files.tsv','0.delta','1.delta','tools.zip']})
    sp.run([EXE,'--verify',BASE,WORK/'verify'],cwd=HERE,check=True,timeout=300)
    with zipfile.ZipFile(ZIP,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        z.write(EXE,EXE.name);z.write(HERE/'Readme.txt','Readme.txt')
        z.writestr('SHA256.txt',sha(EXE)+'  '+EXE.name+'\r\n')
    with zipfile.ZipFile(ZIP) as z:require(z.testzip() is None and len(z.namelist())==3,'damaged release')
    (PUBLISH/'SHA256SUMS.txt').write_text(sha(ZIP)+'  '+ZIP.name+'\n',encoding='ascii')
    report={'player':digest,'launcher':rows[1][6],'installer':sha(EXE),'archive':sha(ZIP),'bytes':ZIP.stat().st_size,'verified_base_files':len(rows),'sdk_tools':sha(WORK/'tools.zip')}
    (HERE/'QA/result.json').write_text(json.dumps(report,indent=2))
    print(report)
if __name__=='__main__':build()


