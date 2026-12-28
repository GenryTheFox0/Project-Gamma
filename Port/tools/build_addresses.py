"""Export the local PC linker map to GAMMA SDK's address table."""
from pathlib import Path
import argparse,re,struct

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("map",type=Path)
p.add_argument("--output",type=Path,default=Path(__file__).resolve().parents[1]/"SDK/addresses.bin")
p.add_argument("--replace",action="store_true")
a=p.parse_args()
text=a.map.read_bytes()
match=re.search(rb"Preferred load address is\s+([0-9a-fA-F]+)",text,re.I)
if not match:p.error("Missing image base")
base=int(match[1],16)
out={}
for guest,host in re.findall(rb"__imp__sub_([A-Fa-f0-9]{8})\s+([0-9a-fA-F]{16})\s",text):
    ppc=int(guest,16)
    rva=int(host,16)-base
    if not 0<rva<2**32 or (ppc in out and out[ppc]!=rva):
        p.error("Unexpected address or conflicting duplicate")
    out[ppc]=rva
if not out or a.output.suffix.lower()!=".bin":p.error("Need a matching GAMMA .map and .bin destination")
blob=b"GADR2"+b"".join(struct.pack("<II",k,v) for k,v in sorted(out.items()))
with a.output.open("wb" if a.replace else "xb") as f:f.write(blob)
print(len(out),"entries written to",a.output)
