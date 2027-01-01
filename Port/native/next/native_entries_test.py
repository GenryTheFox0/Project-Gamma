"""Compare the compiled entry map with the title's jump table and function list."""
from pathlib import Path
import re,struct,sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_edit import source
from test_bench import GENERATED,NATIVE,TitleData,low_priority,scratch,unit_flags

low_priority()
jumps=TitleData().jumps
mapping=source(GENERATED/'ppc_func_mapping.cpp')
keys=[int(x,16) for x in re.findall(r'^\s*\{0x([\dA-F]{8})u,',mapping,re.M)]
keys += [0x8287BFC0,0x8287C800,0x8287CDF0]
assert len(keys)==len(set(keys))==212039
with scratch('entries-') as work:
    data=work/'input.bin'
    data.write_bytes(struct.pack('<%dI'%len(keys),*keys)+jumps)
    work.run([work.build('entries',unit_flags('xam/xam'),NATIVE/'next/native_entries_test.cpp'),data],timeout=60)
