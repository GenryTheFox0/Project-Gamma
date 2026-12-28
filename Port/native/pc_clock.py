from pathlib import Path
def host_clock(root,objects,source,put,one):
    # Seven codegen copies of the only clock read in the USA binary.
    # It reads a monotonically increasing millisecond count. Use the same
    # focus-aware clock directly and retire the constant 1 ms polling thread.
    tree=root/'source/xexrecomp_port/generated/game'
    for i in (34,35,36,44,54,55,65):
        key='ppc'+str(i)
        unit=source(objects.get(key,tree/f'ppc_recomp.{i}.cpp'))
        a=unit.index('    // 828A9D70 addis' if '    // 828A9D70 addis' in unit else '\t// 828A9D70 addis')
        b=unit.index('\n}',a)
        if unit[a:b].count('ppc_ld32')!=2 or '828A9D7C bclr' not in unit[a:b] or '2988' not in unit[a:b]:
            raise RuntimeError(f'Unrecognized clock reader {i}')
        unit=unit[:a]+'    ctx.r[3]=GammaPcMilliseconds();return;'+unit[b:]
        objects[key]=put(f'clock_unit_{i}.cpp','extern "C" unsigned GammaPcMilliseconds();\n'+unit)
    boot=source(objects['kernel/boot'])
    boot=one(boot,'if(!(f&65536u))lib.variables.push_back({a,uint16_t(f)});','''if(!(f&65536u)){
                if(f==0xadu&&lib.name=="xboxkrnl.exe")continue;
                lib.variables.push_back({a,uint16_t(f)});
            }''')
    objects['kernel/boot']=put('pc_boot.cpp',boot)
    kern=source(objects['kernel/xboxkrnl'])
    pos=kern.index('// KeTimeStampBundle:')
    kern=kern[:pos]+kern[kern.index('// XboxHardwareInfo:',pos):]
    kern=one(kern,'KERNEL_DATA(0xAD, KeTimeStampBundle, 0x18);','')
    kern=kern[:kern.index('// KeTimeStampBundle once')]+kern[kern.index('void PutTitleModule('):]
    kern=one(kern,'    std::thread(RunClock).detach();','')
    kern=kern.replace('namespace kernel {','''namespace gamma_pc { std::string ExecutableName(); }
extern "C" unsigned GammaPcMilliseconds(){return uint32_t(kernel::GuestNs()/1000000);}
namespace kernel {''',1)
    a=kern.index('    PutString(kdata_ExLoadedImageName,')
    b=kern.index('    InitCriticalSection(',a)
    kern=kern[:a]+'''    const auto name=gamma_pc::ExecutableName();
    PutString(kdata_ExLoadedImageName,name.c_str());
    const auto command=std::string(1,'"')+name+'"';
    PutString(kdata_ExLoadedCommandLine,command.c_str());
    LOGR("PC process: %s, direct frame clock",name.c_str());
'''+kern[b:]
    kern=one(kern,'    if (name.empty()) return g_title_module;','''    if (name.empty()) return g_title_module;
    const auto executable=gamma_pc::ExecutableName();
    if(!_stricmp(name.c_str(),executable.c_str()))return g_title_module;''')
    objects['kernel/xboxkrnl']=put('pc_system.cpp',kern)
