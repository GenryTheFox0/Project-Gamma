"""Create the pinned Windows build base required by GAMMA. The player's disc is local only."""
from pathlib import Path
import argparse,hashlib,os,shutil,subprocess as sp,sys
PORT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PORT/'native'))
from gamma_workspace import build_root
ROOT=build_root()
TOOLS=PORT/'tools'
BUILD=ROOT/'build'
SOURCE=ROOT/'source'
XEX=SOURCE/'xexrecomp_port/assets/default.xex'
SDK=BUILD/'_deps/hulk_xex_sdk-src'
REV='d6c85d4a291321123245977afc91ab1a3cdcdcd8'
SDK_REV='f1893f38e089cff4c3e60e44d6e0c8a8f0a0066e'
GAME_SHA='346a73690303f6633bfdaf9850e78793fe07cdbfb8f849b89fbee320630b11f0'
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
def prepare(game,jobs,configure_only=False):
    need(sys.version_info>=(3,11),'Python 3.11+ required')
    need(not any(c.isspace() for c in str(PORT)) and len(str(ROOT))<=65,'Choose a short workspace path without spaces, e.g. C:/GammaDev')
    game=Path(game).resolve() if game else XEX
    if game.is_dir():game=game/'default.xex'
    need(game.is_file() and game.stat().st_size==17055744 and digest(game)==GAME_SHA,'Supply the original supported USA GameStop default.xex. The local SHA-256 must match the pinned game profile.')
    need(digest(TOOLS/'nativepc-v1.patch')==PATCH_SHA,'Unexpected integration patch. Restore the release copy.')
    if (BUILD/'CMakeCache.txt').exists():
        cache=(BUILD/'CMakeCache.txt').read_text(encoding='utf-8')
        need(('CMAKE_HOME_DIRECTORY:INTERNAL='+(SOURCE/'xexrecomp_port').as_posix()) in cache and 'CMAKE_GENERATOR:INTERNAL=Ninja' in cache,'Existing build belongs to another workspace. Start in a fresh directory.')
    if ROOT==PORT/'out':
        need(ROOT.resolve()==ROOT and BUILD.resolve()==BUILD and SOURCE.resolve()==SOURCE,'Use a local build folder without directory links')
    checkout(SOURCE,'AD010/Hulk-NativePC-Source',REV)
    patch=str(TOOLS/'nativepc-v1.patch')
    if sp.run(['git','apply','--reverse','--check',patch],cwd=SOURCE,stderr=sp.DEVNULL).returncode:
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
