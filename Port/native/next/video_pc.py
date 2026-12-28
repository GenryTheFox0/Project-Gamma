"""Static Windows video specialization, after desktop_link and system_pc.

Only the five display/clock services are counted as direct. A removed console
operation is reported separately, including its import veneer. Address-taking
clients still have the original ordinal contract, as the loader requires.
"""
from collections import Counter
import json
import re

# slot: (ordinal, name, number of compiled uses including its veneer)
SLOTS = {
    226:(0x1C7,'VdPersistDisplay',2), 227:(0x25B,'VdSwap',2),
    228:(0x1BD,'VdGetSystemCommandBuffer',2), 229:(0x1B4,'VdEnableDisableClockGating',2),
    233:(0x1B6,'VdEnableRingBufferRPtrWriteBack',2), 234:(0x1C3,'VdInitializeRingBuffer',2),
    236:(0x1D9,'VdSetSystemCommandBufferGpuIdentifierAddress',4),
    237:(0x1C8,'VdQuerySystemCommandBuffer',2), 240:(0x1D8,'VdSetSystemCommandBuffer',2),
    242:(0x1DC,'VdShutdownEngines',3), 244:(0x1CA,'VdQueryVideoMode',3),
    245:(0x1BA,'VdGetCurrentDisplayInformation',4), 246:(0x1D3,'VdSetDisplayMode',2),
    247:(0x1D5,'VdSetGraphicsInterruptCallback',3), 248:(0x1C2,'VdInitializeEngines',2),
    249:(0x1C6,'VdIsHSIOTrainingSucceeded',2), 250:(0x1B9,'VdGetCurrentDisplayGamma',2),
    251:(0x1C9,'VdQueryVideoFlags',2), 252:(0x1B1,'VdCallGraphicsNotificationRoutines',2),
    253:(0x1C5,'VdInitializeScalerCommandBuffer',2), 255:(0x269,'VdRetrainEDRAM',3),
    256:(0x26A,'VdRetrainEDRAMWorker',2),
}
DIRECT = {244:('mode',1),245:('display',1),247:('attach',2),250:('curve',2),251:('flags',0)}
NAMES = {name:slot for slot,(_,name,_) in SLOTS.items()}
CALL = re.compile(r'GammaApi_(Vd\w+)\(ctx, base\)')
PROTOTYPES = '''
namespace gamma_video {
uint32_t mode(uint32_t);
uint32_t display(uint32_t);
uint32_t attach(uint32_t,uint32_t);
uint32_t curve(uint32_t,uint32_t);
uint32_t flags();
uint32_t start(uint32_t);
uint32_t dimensions(uint32_t);
}
'''


def section(text, start, stop, new=''):
    p=text.index(start)
    q=text.index(stop,p+len(start))
    return text[:p]+new+text[q:]


def body(text, pc, markers, implementation):
    signature=f'PPC_FUNC(__imp__sub_{pc}) {{'
    if text.count(signature)!=1:
        raise ValueError('Missing video function '+pc)
    a=text.index(signature)+len(signature)
    b=text.index('\n}',a)
    for check in markers:
        if text[a:b].count(check)!=1:
            raise ValueError('Unexpected video function '+pc+' at '+check)
    return text[:a]+'\n    '+implementation+text[b:]


def operation(slot):
    if slot in DIRECT:
        name,argc=DIRECT[slot]
        args=','.join(f'uint32_t(ctx.r[{3+i}])' for i in range(argc))
        return f'ctx.r[3]=gamma_video::{name}({args})'
    if slot==228: # No OS command buffer on this platform.
        return 'gamma_video::emptyBuffer(ctx)'
    return 'ctx.r[3]='+('0xC00000BBu' if slot in (237,240) else
                        '1u' if slot in (248,249) else '0u')


def system_services(video,hardware,output,one):
    # The desktop timer is only needed while a surface is attached. Stop
    # consuming periodic wakeups when stopped, including on an aborted boot.
    video=one(video,'            if(!binding)continue;', '''            if(!binding){
                pcPresentation.wait(0,std::memory_order_acquire);
                next=steady_clock::now();
                continue;
            }''')
    video=one(video,'#include <atomic>','#include <atomic>\n#include <bit>')
    video=section(video,'// The display side of the kernel','#include <atomic>')
    for slot,(ordinal,name,_) in SLOTS.items():
        marker=f'GAMMA_LINKED_API(::kernel::Library::Kernel,0x{ordinal:X},{name})'
        if (hardware if slot in (237,240) else video).count(marker)!=1:
            raise ValueError('Unexpected Vd export '+name)
    hardware=section(hardware,'// 8288F5E8 passes zero.', '// XAudioQueryDriverPerformance')
    video=video[:video.index('struct Display{')]+'''}

KERNEL_DATA(0x1BE, VdGlobalDevice, 4);
KERNEL_DATA(0x1C0, VdGpuClockInMHz, 4);
} // namespace kernel

'''+output+'''
namespace gamma_video {
void emptyBuffer(PPCContext& ctx) {
    for(unsigned i:{3u,4u})if(uint32_t(ctx.r[i]))kernel::W32(uint32_t(ctx.r[i]),0);
    ctx.r[3]=0;
}
} // namespace gamma_video

// Numeric exports remain valid for explicit address queries only. Static
// calls use the scalar interface or fold away the unused hardware operation.
namespace {
const bool registerVideoAddresses=[]{
'''
    for slot,(ordinal,name,_) in SLOTS.items():
        video+=f'    kernel::RegisterExport(kernel::Library::Kernel,0x{ordinal:X},+[](PPCContext& ctx,uint8_t*){{{operation(slot)};}}); // {name}\n'
    video+='''    return true;
}();
}
'''
    # The old generic gimpl/Args macro isn't used by the output module.
    video=video[video.index('#define WIN32_LEAN_AND_MEAN'):]
    return video,hardware


def specialize(units,one,graphics):
    counts=Counter(NAMES[m] for text in units.values() for m in CALL.findall(text))
    if counts!={i:r[2] for i,r in SLOTS.items()}:
        raise ValueError(f'Unexpected video call sites {counts}')
    u=units[64]
    u=body(u,'82895150',('828951AC stw r10, 16712(r31)','828951A8 addi r3, r11, 20216',
                         'GammaApi_VdInitializeEngines','GammaApi_VdSetGraphicsInterruptCallback'),
           'ctx.r[3]=gamma_video::start(uint32_t(ctx.r[3]));')
    u=body(u,'828950A8',('GammaApi_VdSetDisplayMode','GammaApi_VdGetCurrentDisplayInformation',
                         '82895130 stw r11, 21540(r31)','82895138 stw r9, 21548(r31)'),
           'ctx.r[3]=gamma_video::dimensions(uint32_t(ctx.r[3]));')
    # No system command queue exists on Windows. Do not copy a 148-byte
    # descriptor to report an unsupported operation.
    u=body(u,'82891508',('GammaApi_VdSetSystemCommandBuffer','82891528 addi r3, r1, 84',
                         '828915F4 addi r3, r1, 80'),operation(240)+';')
    u=body(u,'8288F5E8',('GammaApi_VdQuerySystemCommandBuffer',),operation(237)+';')
    # Retain the real batch wait and the device flag seen by the title,
    # remove both clock-gating packet writes and their scratch allocation.
    u=section(u,'\t// 82882A78 cntlzw r11, r30, r0','loc_82882AFC:', '\tr3=0;\n')
    # Keep viewport calculations, including the side effects of 82899120.
    # DXGI handles output scaling. The console scaler always submitted zero
    # command words here and its only caller immediately overwrites r3.
    u=section(u,'\t// 82899778 addis r5, r0, -32768','\t// 8289982C addi r1, r1, 2464')
    if graphics:
        u=body(u,'82880778',('GammaApi_VdGetSystemCommandBuffer','GammaApi_VdSwap','GammaApi_VdPersistDisplay'),
               'ctx.r[3]=GammaVideoPresent(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]));')
        u='extern "C" unsigned GammaVideoPresent(unsigned,unsigned);\n'+u
    units[64]=u
    # The primary D3D12 buffers have no EDRAM to retrain. Retire both the
    # setup and retry loop, including their sole uses of the calibration lock.
    units[65]=body(units[65],'8289A548',('8289A568 lwz r3, 2924(r28)','8289A618 lwz r3, 2924(r28)',
                        '8289A608 stw r11, 48(r31)','GammaApi_VdRetrainEDRAMWorker'),
                        'ctx.r[3]=1u; // D3D12 owns the render targets')
    for index,text in units.items():
        text=CALL.sub(lambda m:operation(NAMES[m[1]]),text)
        text=re.sub(r'^extern "C" void GammaApi_Vd\w+\(PPCContext&,uint8_t\*\);\n','',text,flags=re.M)
        if 'GammaApi_Vd' in text:
            raise ValueError('Video service left in unit '+str(index))
        text=one(text,'#include "ppc_recomp_shared.h"','#include "ppc_recomp_shared.h"\n'+PROTOTYPES+
                 'namespace gamma_video {void emptyBuffer(PPCContext&);}\n')
        units[index]=text
    return {i:counts[i] for i in DIRECT}


def adapt(here,jobs,source,put,one):
    contract=json.loads(source(here/'desktop_services.json'))
    for i,(ordinal,name,_) in SLOTS.items():
        if contract[i]!=['xboxkrnl.exe',ordinal,name]:
            raise ValueError('Video contract changed at '+str(i))
    video,hardware=system_services(source(jobs['kernel/video']),source(jobs['+hw']),
                                   source(here/'next/video_pc_output.inc'),one)
    kernel=source(jobs['kernel/xboxkrnl'])
    kernel,n=re.subn(r'^    [^\n]*\bkVdHSIOCalibrationLock\b[^\n]*\n','',kernel,flags=re.M)
    if n!=2:raise ValueError('Unexpected boot calibration setup')
    boot=source(jobs['kernel/boot'])
    # Skip exactly the one retired 0x1C1 import record in the pinned USA
    # data manifest. The binder and its missing-variable check stay intact.
    marker='                lib.variables.push_back({a,uint16_t(f)});'
    boot=one(boot,marker,'''                if(a==0x83100B6Cu && f==0x1C1u && lib.name=="xboxkrnl.exe")continue;
'''+marker)
    d9=source(jobs['xdk/d3d9'])
    graphics='struct DesktopSubmission {' in d9
    units={i:source(jobs['ppc'+str(i)]) for i in (0,64,65)}
    direct=specialize(units,one,graphics)
    report={'direct':direct,'retired_or_constant':{i:v[2] for i,v in SLOTS.items() if i not in DIRECT},
            'removed_other_sites':{171:1,172:1,177:1,243:1,254:1,257:1,**({225:1} if graphics else {})},
            'hsio_lock_retired':'0x83100B6C','pc_graphics':graphics}
    if graphics:
        from next.video_pc_device import device
        d9,report['device']=device(here,jobs,units,d9,source,one)
        jobs['xdk/d3d9']=put('video_pc_graphics.cpp',d9)
    for i,text in units.items():
        jobs['ppc'+str(i)]=put(f'video_pc_unit_{i}.cpp',text)
    jobs['kernel/video']=put('video_pc_output.cpp',video)
    jobs['kernel/xboxkrnl']=put('video_pc_system.cpp',kernel)
    jobs['kernel/boot']=put('video_pc_boot.cpp',boot)
    jobs['+hw']=put('video_pc_hardware.cpp',hardware)
    put('video_pc.json',json.dumps(report,indent=2))
    print(f'PC video: {len(direct)} direct display services at {sum(direct.values())} sites, '
          f'{len(SLOTS)-len(direct)} console-only ops retired or folded',flush=True)
    return direct
