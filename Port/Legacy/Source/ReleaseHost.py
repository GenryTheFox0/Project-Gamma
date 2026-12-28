"""Build the launch host without the console key using existing Release objects.

Run: python Source/ReleaseHost.py <Dev> [USA|Europe]"""
import re,sys,subprocess as sp,json
from pathlib import Path
src=Path(sys.argv[1]).resolve()
edition=sys.argv[2] if len(sys.argv)>2 else 'USA'
preset,generated={'USA':('win-amd64-release','default'),'Europe':('win-amd64-media2-release','media-2')}[edition]
wd=src/'out/build'/preset
stage=Path(__file__).resolve().parents[1]/'Work'
sdk=src/'sdk-src/out/install/win-amd64'
host=(sdk/'share/rexglue/rex_app.cpp').read_text(encoding="utf-8")
host,count=re.subn(r'  rex::ui::RegisterBind\("bind_console",.*?\n  \}\);\n','',host,flags=re.S)
assert count==1
host=host.replace('  rex::ui::UnregisterBind("bind_console");','')
assert 'bind_console' not in host and 'Toggle console overlay' not in host
(stage/'rex_app.cpp').write_text(host,encoding='utf-8')
(stage/'release.rc').write_text((src/'src/incredible_hulk.rc').read_text().replace('101 ICON "Gamma.ico"','101 ICON "Package\\\\Gamma\\\\Assets\\\\Gamma.ico"'),encoding='utf-8')
sp.run(['rc.exe','/nologo','/d','HULK_VERSION="0.1.2"','/d','HULK_VERSION_COMMAS=0,1,2,0','/fo','release.res','release.rc'],cwd=stage,check=True)
args=['clang++.exe','-std=gnu++23','-msse4.1','-O3','-DNDEBUG','-D_DLL','-D_MT','-Xclang','--dependent-lib=msvcrt','-DNOMINMAX','-DREXGLUE_BUILD_CONFIG="Release"','-DREX_HAS_D3D12=1','-DSPDLOG_COMPILED_LIB','-DSPDLOG_FMT_EXTERNAL','-DWIN32_LEAN_AND_MEAN','-isystem',str(sdk/'include'),'-isystem',str(sdk/'include/dxc'),'-I'+str(src),'-I'+str(src/'src'),'-I'+str(src/'generated'/generated),'-c','rex_app.cpp','-o','release.obj']
sp.run(args,cwd=stage,check=True)
link=json.loads(sp.check_output(['ninja','-t','compdb','-x','CXX_EXECUTABLE_LINKER__incredible_hulk_Release'],cwd=wd))[0]['command']
cmd=link.split(' && ')[1].split(' -nostartfiles ',1)[1].split(' -o incredible_hulk.exe',1)[0].replace('\\','/')
cmd,n=re.subn(r'CMakeFiles/incredible_hulk.dir/sdk-src/[^ ]*/rex_app.cpp.obj','"'+(stage/'release.obj').as_posix()+'"',cmd)
assert n==1
cmd,n=re.subn(r'CMakeFiles/incredible_hulk.dir/src/incredible_hulk.rc.res','"'+(stage/'release.res').as_posix()+'"',cmd)
assert n==1
cmd=re.sub(r'-Xlinker /MAP:[^ ]+','',cmd)
rsp=stage/'link-beta.rsp'
rsp.write_text('-nostartfiles '+cmd,encoding="utf-8")
out=stage/'incredible_hulk.exe'
sp.run(['clang++.exe','@'+str(rsp),'-o',str(out),'-Xlinker','/MANIFEST:EMBED','-Xlinker','/implib:'+str(stage/'incredible_hulk.lib'),'-Xlinker','/MANIFESTINPUT:'+str(src/'src/incredible_hulk.manifest')],check=True,cwd=wd)
assert b'bind_console' not in out.read_bytes() and b'Toggle console overlay' not in out.read_bytes()
print('Release EXE built without the in-game console binding',out.stat().st_size)
