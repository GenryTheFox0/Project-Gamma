"""Create the pinned Windows build base required by GAMMA. The player's disc is local only."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess as sp,sys
PORT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PORT/'native'))
from gamma_workspace import build_root
import gamma_edition as edition
ROOT=build_root()
TOOLS=PORT/'tools'
BUILD=ROOT/'build'
# Europe builds keep the real code in disc. The adapters read its USA view from source.
SOURCE=ROOT/('disc' if edition.EUROPE else 'source')
XEX=SOURCE/'xexrecomp_port/assets/default.xex'
SDK=BUILD/'_deps/hulk_xex_sdk-src'
REV='d6c85d4a291321123245977afc91ab1a3cdcdcd8'
SDK_REV='f1893f38e089cff4c3e60e44d6e0c8a8f0a0066e'
GAME_SHA=edition.PROFILE['xex']
PATCH_SHA='cfb877953d211bd3387edebcc92c8bc2ff2ea914b7275fdd0524a308e1701137'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def run(*cmd,cwd=ROOT):
    print('>',sp.list2cmdline([str(i) for i in cmd]),flush=True)
    sp.run(cmd,cwd=cwd,check=True)
def git_out(tree,*args):
    return sp.check_output(['git','-C',str(tree),*args],text=True).strip()
def checkout(path,repo,rev):
    url='https://github.com/'+repo+'.git'
    if not path.exists() or not any(path.iterdir()):
        path.mkdir(parents=True,exist_ok=True)
        run('git','init','-b','main',cwd=path)
        run('git','config','core.autocrlf','false',cwd=path)
        run('git','remote','add','origin',url,cwd=path)
    need((path/'.git').is_dir() and not path.is_symlink() and path.resolve()==path, 'Use an empty dedicated workspace. Unexpected source directory '+str(path))
    need(git_out(path,'remote','get-url','origin').rstrip('/').removesuffix('.git').lower()==url.removesuffix('.git').lower(),'Wrong origin at '+str(path))
    if sp.run(['git','rev-parse','--verify','HEAD'],cwd=path,stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode:
        run('git','fetch','--depth=1','--no-tags','origin',rev,cwd=path)
        run('git','merge','--ff-only','FETCH_HEAD',cwd=path)
    need(git_out(path,'rev-parse','HEAD')==rev,'Unexpected revision in '+str(path)+'. Choose a fresh workspace.')
def one(text,old,new):
    need(text.count(old)==1,'Unexpected upstream source at '+old[:60])
    return text.replace(old,new)
def rewrite(path,change):
    text=path.read_text(encoding='utf-8')
    path.write_text(change(text),encoding='utf-8',newline='\n')
def localize_base():
    """Move the pinned USA configuration, hooks and checks of the base to the Europe executable."""
    port=SOURCE/'xexrecomp_port'
    files=[port/'config/game.toml',port/'tools/test_hulk_endvertices_capture_hooks.py',
           SOURCE/'native_port/src/xex_guest_runtime_api.h',SOURCE/'native_port/src/eor_native_gpu_watchdog.h',
           *(p for p in (port/'src').rglob('*') if p.suffix in ('.h','.cpp'))]
    for file in files:rewrite(file,lambda text:edition.localize(text,file.name))
    tag=lambda name:f"0x{edition.EDITIONS[name]['save_tag']:08x}"
    for name in ('native_save_metadata.h','native_pc_original_save_header.h'):
        rewrite(SOURCE/'native_port/src'/name,lambda text:one(text,tag('usa'),tag('europe')))
    rewrite(SOURCE/'native_port/src/native_pc_original_save_header.h',
        lambda text:one(text,'XENON: 5.8.294792','XENON: 5.14.295349'))
    rewrite(port/'tools/profile_check.py',lambda text:one(text,edition.EDITIONS['usa']['xex'],GAME_SHA))
def write_view():
    game='xexrecomp_port/generated/game'
    common='xexrecomp_port/src/common/game_info.cpp'
    count=edition.write_view(SOURCE/game,ROOT/'source'/game)
    (ROOT/'source'/common).parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(SOURCE/common,ROOT/'source'/common)
    print('Europe code:',count,'units ready for the shared adapters')
def prepare(game,jobs,configure_only=False):
    need(sys.version_info>=(3,11),'Python 3.11+ required')
    need(len(str(ROOT))<=65,'Choose a shorter workspace path, e.g. C:/GammaDev')
    game=Path(game).resolve() if game else XEX
    if game.is_dir():game=game/'default.xex'
    need(game.is_file() and game.stat().st_size==17055744 and digest(game)==GAME_SHA,'Supply the original '+edition.PROFILE['label']+' default.xex. The local SHA-256 must match the pinned game profile.')
    need(digest(TOOLS/'nativepc-v1.patch')==PATCH_SHA,'Unexpected integration patch. Restore the release copy.')
    if (BUILD/'CMakeCache.txt').exists():
        cache=(BUILD/'CMakeCache.txt').read_text(encoding='utf-8')
        need(('CMAKE_HOME_DIRECTORY:INTERNAL='+(SOURCE/'xexrecomp_port').as_posix()) in cache and 'CMAKE_GENERATOR:INTERNAL=Ninja' in cache,'Existing build belongs to another workspace. Start in a fresh directory.')
    if ROOT==PORT/edition.PROFILE['folder']:
        need(ROOT.resolve()==ROOT and BUILD.resolve()==BUILD and SOURCE.resolve()==SOURCE,'Use a local build folder without directory links')
    checkout(SOURCE,'AD010/Hulk-NativePC-Source',REV)
    patch=str(TOOLS/'nativepc-v1.patch')
    stamp=ROOT/'edition.json'
    state=json.dumps({name:digest(f) for name,f in [('patch',TOOLS/'nativepc-v1.patch'),
        ('addresses',TOOLS/'europe_addresses.json'),('edition',PORT/'native/gamma_edition.py')]})
    if edition.EUROPE:
        if not stamp.exists() or stamp.read_text()!=state:
            # disc is a private copy that only this script writes. Start again from the pinned revision.
            run('git','checkout','--','.',cwd=SOURCE)
            run('git','apply',patch,cwd=SOURCE)
            localize_base()
            stamp.write_text(state)
    elif sp.run(['git','apply','--reverse','--check',patch],cwd=SOURCE,stderr=sp.DEVNULL).returncode:
        run('git','apply','--check',patch,cwd=SOURCE)
        run('git','apply',patch,cwd=SOURCE)
    need(not XEX.exists() or digest(XEX)==GAME_SHA,'Unexpected default.xex in the staging tree')
    XEX.parent.mkdir(parents=True,exist_ok=True)
    if not XEX.exists():shutil.copyfile(game,XEX)
    checkout(SDK,'TGP482/Xbox360XEXRecomp',SDK_REV)
    run('cmake','-S',SOURCE/'xexrecomp_port','-B',BUILD,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release',
        '-DCMAKE_C_COMPILER=clang','-DCMAKE_CXX_COMPILER=clang++','-DCMAKE_POLICY_VERSION_MINIMUM=3.10',
        '-DCMAKE_C_FLAGS=-march=x86-64-v2','-DCMAKE_CXX_FLAGS=-march=x86-64-v2',
        '-DHULK_XEX_BUILD_RUNTIME=ON','-DHULK_XEX_BUILD_CERTIFIED=OFF','-DFETCHCONTENT_UPDATES_DISCONNECTED=ON',
        '-DFETCHCONTENT_SOURCE_DIR_HULK_XEX_SDK='+SDK.as_posix(),'-DPython3_EXECUTABLE='+sys.executable)
    need((BUILD/'build.ninja').is_file(),'CMake did not write build.ninja')
    if configure_only:return
    run('cmake','--build',BUILD,'--target','HulkXexNative','--parallel',str(jobs))
    if edition.EUROPE:write_view()
    run(sys.executable,'-B',TOOLS/'check_sources.py','--workspace',ROOT,'--build-inputs')
    print('GAMMA build base verified. Run BuildPlayer.ps1 in '+str(PORT))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--game',type=Path)
    a.add_argument('--jobs',type=int,default=4,choices=range(1,65))
    a.add_argument('--configure-only',action='store_true')
    ns=a.parse_args()
    try:prepare(ns.game,ns.jobs,ns.configure_only)
    except (RuntimeError,sp.CalledProcessError,OSError) as exc:raise SystemExit(str(exc))
