"""Bind native PC service calls at compile time in the USA game's generated units."""
import re
def title_services(here,root,objects,source,one,put):
    tree=root/'source/xexrecomp_port/generated/game'
    table=source(tree/'ppc_func_mapping.cpp').split('const PPCImport PPCImports[] = {',1)[1]
    imports=re.findall(r'\{"([^"]+)",\s*(\d+)\}',table)
    # Index, XAM ordinal, desktop handler, expected references. Fail the
    # build on mismatched generated code rather than patching an unknown slot.
    rows=[
        (111,700,'LocalSignIn',2),
        (123,715,'LocalStorage',2),
        (192,400,'Devices',3),
        (193,401,'Controls',3),
        (194,402,'Vibration',3),
        (195,408,'TextEvent',3),
        (293,499,'StartMix',2), (294,500,'EndMix',3), (295,501,'SubmitMix',2),
        (306,504,'MixGain',2), (307,503,'MixMask',2),
    ]
    blocks={i:source(tree/f'ppc_recomp.{i}.cpp') for i in (0,27,65)}
    blocks[66]=source(objects.pop("ppc66"))
    fallback=[]
    audio=[]
    for slot,ordinal,handler,count in rows:
        if imports[slot]!=(('xboxkrnl.exe' if slot>=293 else 'xam.xex'),str(ordinal)):
            raise ValueError(f'Unexpected slot for {handler}')
        old=f'ppc_import(ctx, base, {slot})'
        if sum(b.count(old) for b in blocks.values())!=count:
            raise ValueError(f'Unexpected call count for {handler}')
        for index in blocks:
            blocks[index]=blocks[index].replace(old,f'gamma_pc::{handler}(ctx, base)')
        (audio if slot>=293 else fallback).append(f'case {ordinal}: fn=&gamma_pc::{handler};break;')
    for index,data in blocks.items():
        name=f'ppc{index}'
        if name in objects:raise ValueError(f'overlay collision {name}')
        objects[name]=put(f'ppc_recomp.{index}.cpp','#include "win_gamepad.h"\n'+data)
    dispatch='#include "win_gamepad.h"\n'+source(here/'base/obj/dispatch.cpp')
    dispatch=one(dispatch,'#include "cpu/dispatch.h"','#include "cpu/dispatch.h"\nnamespace gamma_pc { PPCFunc* HostService(uint32_t); }')
    dispatch=one(dispatch,'void BindImports() {','void BindImports() {\n    size_t direct=0;')
    dispatch=one(dispatch,'        PPCFunc* fn = kernel::FindExport(lib, im.ordinal);','''        PPCFunc* fn=nullptr;
        if(lib==kernel::Library::Xam) {
            switch(im.ordinal){
                '''+'\n                '.join(fallback)+'''
            }
        }
        if(lib==kernel::Library::Kernel) {
            switch(im.ordinal){
                '''+'\n                '.join(audio)+'''
            }
        }
        if(!fn&&lib==kernel::Library::Kernel)fn=gamma_pc::HostService(im.ordinal);
        if(fn) {
            // Call-by-address and direct imports must reach the same PC handler.
            // Publish the binding before the loader materializes function pointers.
            kernel::RegisterExport(lib,im.ordinal,fn);
            ++direct;
        }
        else fn=kernel::FindExport(lib, im.ordinal);''')
    return one(dispatch,'LOGR("imports: %zu bound, %zu missing", g_imports.size() - missing, missing);',
               'LOGR("services: %zu Windows, %zu compatibility, %zu missing",direct,g_imports.size()-missing-direct,missing);')
