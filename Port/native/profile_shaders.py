"""Index native shader variants using only identifiers, options and archive offsets."""
import json,sys
from shader_catalog import NATIVE,archive_records,shader_row,variants
assets=archive_records()
records={}
for run in sys.argv[1:]:
    for key,variant in variants(NATIVE.parent/'QA'/run/'shader_usage.bin'):
        records.setdefault(key,variant)
print('archive',len(assets),'variants',len(records))
lines=[]
miss=[]
for key,variant in records.items():
    offset=assets.get(variant[:3])
    if offset is None:miss.append(f'{variant[0]:016x}')
    else:lines.append(shader_row(key,variant,offset))
print('matched',len(lines),'missing',len(miss),miss[:8])
if len(lines)<25:raise RuntimeError('Insufficient coverage')
(NATIVE/'shader_list.inc').write_text('\n'.join(lines)+'\n')
(NATIVE/'out/shader_report.json').write_text(json.dumps({'matched':len(lines),'missing':miss,'sources':sys.argv[1:]},indent=2))
