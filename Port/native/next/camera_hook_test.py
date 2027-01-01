"""Isolated test of the actual camera math and static caller guards."""
import hashlib
import json
import camera_hook as camera
from camera_hook_inspect import unit, dest, ranges, DATA
from source_edit import digest, one, source
from test_bench import NATIVE, TITLE_PACK, adapter_flags, find_unit, overlay_arguments, private_work, title_body


def harness():
    # Resolve the game's two fixed numeric helpers to their actual compiled
    # targets. No runtime import dispatcher is needed in this probe.
    assert dest(0x8211BBE0)==0x821E3BA0 and dest(0x821110C0)==0x821BD408
    methods=[]
    for i,name in ((1,'821E3BA0'),(8,'822BAA58'),(10,'822E5B20'),(47,'826BDC88')):
        fn=title_body(unit(i),name)
        if i==8:fn=one(fn,'ppc_icall(ctx, base, 0x8211BBE0u)','__imp__sub_821E3BA0(ctx,base)')
        methods.append(fn)
    methods+=['#define sub_829F4F5C __imp__sub_822E5B20','#define sub_82A2E07C __imp__sub_822BAA58',
              '#define sub_825E2530 __imp__sub_825E2530']
    for name in ['826BD808','826BD6F0','826C4CE0','8273D5B0','826DCC80']:
        methods.append(title_body(unit(38),name,True))
    for name in ['825E2128','825E2530','825E3338']:
        methods.append(title_body(unit(38),name))
    combined=one(source(NATIVE/'next/camera_hook_test.cpp'),'// GAME_MATRIX_METHODS','\n'.join(methods))
    constants=[]
    for start,end,offset in (ranges[0],ranges[2]):
        assert ((start==0x82000400 and end<=0x82100000) or
                (start==0x82e10000 and end<=0x82e50000))
        constants.append(f'assert(!std::fseek(f,{offset},SEEK_SET));assert(std::fread(base+0x{start:08X}u,1,{end-start},f)=={end-start});')
    return one(combined,'// INITIAL_CONSTANTS','\n'.join(constants))


def main():
    args=overlay_arguments(__doc__).parse_args()
    d,work=private_work(args.baseline,args.work)
    jobs={}
    for i in [0,7,9,11,14,38,47]:
        jobs['ppc'+str(i)]=find_unit(d,i,'city_fix_unit','data_pc_unit','linked_unit','desktop_unit','pc_unit')
    before=jobs.copy()
    camera.adapt(NATIVE,jobs,source,work.put,one)
    exe=work.build('camera_test',adapter_flags('+camera_hook'),work.put('test.cpp',harness()))
    result=work.run([exe,TITLE_PACK])
    if args.syntax:
        for k,v in jobs.items():
            if before.get(k)==v:continue
            work.check_syntax(k,v)
    work.put('camera_comparison.json',json.dumps({'results':result.splitlines(),'syntax':args.syntax,
            'data_sha256':hashlib.sha256(DATA).hexdigest(),
            'scripts':{p.name:digest(p) for p in (NATIVE/'next').glob('camera_*')}},indent=2))


if __name__=='__main__':main()
