import json,ctypes,struct,re,tempfile,hashlib,subprocess as sp,sys
from pathlib import Path
assert ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1),sp.IDLE_PRIORITY_CLASS)
here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
import build
sdk=build.sdk
game=build.root/'source/xexrecomp_port/generated/game'
mapping=(game/'ppc_func_mapping.cpp').read_text(encoding="utf-8-sig")
keys=[int(x,16) for x in re.findall(r'^\s*\{0x([\dA-F]{8})u,',mapping,re.M)]
keys += [0x8287BFC0,0x8287C800,0x8287CDF0]
assert len(keys)==len(set(keys))==212039
image=(here.parent/'QA/Awards/Gamma-PC.gdat').read_bytes()
assert hashlib.sha256(image).hexdigest()==(here/'pcdata.sha256').read_text().strip()
jump=image[80:80+(0x8219F920-0x82110000)//4]
plan=json.loads(sp.check_output(['ninja','-C',build.build,'-t','compdb','-x']))
item=next(v for v in plan if v['output'].endswith('/runtime/xam/xam.cpp.obj') and 'HulkXexNative.dir/' in v['output'])
cc=item['command'].split(' -MD -MT ')[0].split()
with tempfile.TemporaryDirectory() as temp:
    exe=Path(temp)/'entries.exe'
    src=Path(temp)/'input.bin'
    src.write_bytes(struct.pack('<%dI'%len(keys),*keys)+jump)
    sp.run(cc+['-UNDEBUG',str(here/'next/native_entries_test.cpp'),'-o',str(exe),'-Xlinker','/threads:1'],cwd=build.build,check=True,creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW)
    result=sp.run([exe,src],cwd=temp,capture_output=True,timeout=60,creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW)
    print(result.stdout.decode().strip())
    if result.stderr:print(result.stderr.decode(errors='replace')[:700])
    result.check_returncode()
