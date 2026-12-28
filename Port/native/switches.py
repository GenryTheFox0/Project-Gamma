from pathlib import Path
import re,collections
h=Path(__file__).parent
src=h.parents[1]/'source/xexrecomp_port/generated/game'
spans={}
for file in src.glob('ppc_recomp.*.cpp'):
 b=file.read_bytes()
 for p in re.finditer(rb'// ([0-9A-F]{8}) bcctr [^\n]*\n\s*switch ',b):
  addr=int(p[1],16)
  nxt=re.search(rb'// ([0-9A-F]{8}) ',b[p.end():p.end()+300000])
  if not nxt:continue
  stop=int(nxt[1],16)
  start=addr+4
  if 0<stop-start<131072 and 0x821b1fc8<=start<0x82e09858:spans[start]=stop-start
print(len(spans),sum(spans.values()),max(spans.values()),spans.get(0x827e2bac))
print(sorted(spans.items(),key=lambda x:-x[1])[:9])
(h/'table_ranges.inc').write_text('\n'.join(f'{{0x{a:08x}u,{n}u}},' for a,n in sorted(spans.items()))+'\n')
