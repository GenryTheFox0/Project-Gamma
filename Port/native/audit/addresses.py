from pathlib import Path
import re,subprocess,struct
root=Path(__file__).resolve().parents[1]
src=root/'out'
out=root.parent/'QA/WindowsABI'
pe=(src/'GammaBeta4.exe').read_bytes()
pos=struct.unpack_from("<I",pe,60)[0]
base=struct.unpack_from("<Q",pe,pos+24+24)[0]
section=pos+24+struct.unpack_from("<H",pe,pos+20)[0]
virt=struct.unpack_from("<I",pe,section+12)[0]
assert pe[section:section+5]==b'.text'
dump=subprocess.check_output(['llvm-pdbutil.exe','dump','-publics',src/'GammaBeta4.pdb']).decode(errors='ignore')
syms={name:int(addr)+base+virt for name,addr in re.findall(r'[`\x27]([^`\x27]+)[`\x27]\s*flags = function, addr = 0001:(\d+)',dump)}
chosen=['__imp__sub_82737FD0','__imp__sub_82738BA0','__imp__sub_82886858','__imp__sub_828DD248','__imp__sub_828BC518','sub_8260C848','?SubmitPlanes@','?QueueFrameReady@','?Controls@gamma_pc']
with (out/'targets.tsv').open('w',encoding='ascii') as f:
 for prefix in chosen:
  name=next((k for k in syms if k.startswith(prefix)),None)
  if name: f.write(f'{syms[name]:x}\t{prefix.split("@")[0].strip("?")}\n')
print((out/'targets.tsv').read_text())
