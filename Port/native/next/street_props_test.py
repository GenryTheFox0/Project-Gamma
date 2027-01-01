"""Offline test. Use --work outside the game and point --baseline to the build overlays."""
from pathlib import Path
import json, sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import street_props, camera_hook_inspect as data
from source_edit import digest, one, part, source
from test_bench import NATIVE as here, ROOT, adapter_flags, overlay_arguments, private_work

def main():
    args=overlay_arguments(__doc__).parse_args()
    base,work=private_work(args.baseline,args.work)
    jobs={f'ppc{i}':base/f'data_pc_unit_{i}.cpp' for i in [2,37,49]}
    jobs['kernel/files']=base/'city_fix_files.cpp'
    old=jobs.copy()
    street_props.adapt(here,ROOT,jobs,source,work.put,one)
    assert {k for k in jobs if old[k]!=jobs[k]}=={'ppc49','kernel/files'}
    src=source(jobs['ppc49']);system=source(jobs['ppc37'])
    kernel=source(jobs['kernel/files'])
    test=source(here/'next/street_props_test.cpp')
    test=one(test,'// CITY_OPTIONS',source(here/'next/city_fix_options.inc'))
    test=one(test,'// CHUNK_WORD','namespace gamma_city {\n'+part(kernel,'inline uint32_t chunkWord(','bool applyDataset(')+'}\n')
    test=one(test,'// POLICY',street_props.implementation(here,source,one))
    test=one(test,'// SELECTOR',part(src,'// 826FC9E8 addis','loc_826FCA8C:'))
    test=one(test,'// PACKET',part(src,'// 826FBFB4 lfs','// 826FBFC4 lwz'))
    test=one(test,'// CREATE',part(system,'// 825CB794 addis','loc_825CB7B0:'))
    test=one(test,'// UPDATE',part(system,'// 825CB858 addis','loc_825CB874:'))
    values=[0x82000000+i for i in [1764,4648,10948,11072]]+[0x82010000+i for i in (14792,30872)]
    values+=[0x82e318a0+i*4 for i in range(6)]
    arms=[f'case 0x{v:08x}u:ppc_st32(ram.data()+{i*4},0x{data.word(v):08x}u);return ram.data()+{i*4};'
          for i,v in enumerate(values)]
    test=one(test,'// CONSTANTS','\n'.join(arms))
    exe=work.build('street_probe',adapter_flags('app/main'),work.put('probe.cpp',test))
    results=[work.run([exe]),work.run([exe,'comparison'],env={'GAMMA_QA_STREET':'0'})]
    if args.syntax:
        for k in ('ppc49','kernel/files'):work.check_syntax(k,jobs[k])
    # A modified copy of a pinned source must fail before producing outputs.
    try:
        changed=old.copy()
        changed['ppc49']=work.put('bad-input.cpp',one(source(old['ppc49']),'// 826FCA88 stfs','// unreviewed 826FCA88 stfs'))
        street_props.adapt(here,ROOT,changed,source,lambda *a:sys.exit(1),one)
    except ValueError as ex:
        assert 'Unrecognized city call ABI' in str(ex)
    else: raise AssertionError('Modified function passed')
    print('PASS unknown display builder rejected')
    work.put('street_props_test.json',json.dumps({'results':results,'syntax':args.syntax,'altered_body_rejected':True,
        'sources':{p.name:digest(p) for p in (here/'next').glob('street_props*') if p.is_file()},
        'generated':{k:digest(jobs[k]) for k in ('ppc49','kernel/files')}},indent=2))
if __name__=='__main__':main()

