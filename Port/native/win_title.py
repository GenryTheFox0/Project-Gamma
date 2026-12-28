def desktop_title(here,objects,source,one,put,dispatch,net):
    intro='#include "title_descriptor.hpp"\n'
    def convert(s):
        s=s.replace('xex::Image','gamma_data::DesktopTitle').replace('xex::Resource','gamma_data::Resource')
        return s.replace('kernel::LoadedImage()','gamma_data::active').replace('LoadedImage()','gamma_data::active')
    # Bind only initialized data variables. Control transfers have compiled
    # targets from the pinned PC pack, never instruction words at runtime.
    i=dispatch.index('    if (gamma16::CallBranch(')
    dispatch=dispatch[:i]+dispatch[dispatch.index('    LOGE("indirect call',i):]
    dispatch=dispatch.replace('#include "branch.h"','')
    boot=source(objects['kernel/boot'])
    boot=one(boot,'xex::Image g_image;','auto& g_image=gamma_data::active;')
    boot=one(boot,'const xex::Image& LoadedImage() { return g_image; }','')
    boot=boot[:boot.index('void LogImage(')]+boot[boot.index('}  // namespace\n\n',boot.index('void LogImage(')):]
    boot=convert(boot)
    boot=boot.replace('void setbe(Bytes& b,size_t at,uint32_t v){for(int i=0;i<4;++i)b[at+i]=uint8_t(v>>(24-i*8));}','')
    boot=one(boot,'img.stack_size=r.get();img.heap_size=r.get();','img.stack_size=r.get();(void)r.get();img.length=len;')
    i=boot.index('    // Only the execution ID')
    boot=boot[:i]+'''    if(!r.copy(img.id.data(),img.id.size()))return false;
'''+boot[boot.index('    auto includes=',i):]
    boot=one(boot,'auto& lib=img.import_libraries.emplace_back();','auto& lib=img.bindings.emplace_back();')
    boot=one(boot,'lib.imports.push_back({a,uint16_t(f),bool(f&65536u)});','''if(!(f&65536u))lib.variables.push_back({a,uint16_t(f)});
            else if(uint16_t(f)==0x1a5 && lib.name=="xboxkrnl.exe")img.exception_handlers.push_back(a);''')
    boot=one(boot,'for (const xex::ImportLibrary& lib : img.import_libraries)','for (const auto& lib : img.bindings)')
    boot=one(boot,'for (const xex::Import& im : lib.imports)','for (const auto& im : lib.variables)')
    boot=one(boot,'            if (im.function) continue;','')
    boot=one(boot,'    InitKernelData(img);','    SetupWindowsServices(img);')
    boot=one(boot,'    BindImportVariables(img);','''    BindImportVariables(img);
    std::vector<gamma_data::Namespace>().swap(g_image.bindings);
    LOGR("PC title active: %zu resources, %zu exception entry points",img.resources.size(),img.exception_handlers.size());''')
    assert all(x not in boot for x in ('img.memory','.header','img.heap_size','xex::Image','xex::Import'))
    objects['kernel/boot']=put('pc_boot.cpp',intro+boot)
    kern=convert(source(objects['kernel/xboxkrnl']))
    kern=one(kern,'void InitKernelData(','void SetupWindowsServices(')
    kern=kern.replace('g_xex_header','g_execution_record').replace('img.header','img.id')
    kern=one(kern,'uint32_t(img.memory.empty()?0x14A0000u:img.memory.size())','img.length')
    i=kern.index('// a field of up to one dword')
    kern=kern[:i]+'''// The single supported ID is already a native pack record.
uint32_t HeaderField(uint32_t base,uint32_t key){
    return base==g_execution_record && key==0x40006u?base:0;
}
'''+kern[kern.index('}  // namespace',i):]
    objects['kernel/xboxkrnl']=put('pc_system.cpp',intro+kern)
    rtl=convert(source(objects['kernel/rtl']))
    i=rtl.index('bool IsCSpecificHandler(')
    rtl=rtl[:i]+'''bool IsCSpecificHandler(uint32_t handler){
    const auto& ids=gamma_data::active.exception_handlers;
    return std::find(ids.begin(),ids.end(),handler)!=ids.end();
}
'''+rtl[rtl.index('bool NextFrame(',i):]
    objects['kernel/rtl']=put('pc_rtl.cpp',intro+rtl)
    for i in ('xam/achievements','xam/content','xam/stats'):
        objects[i]=put('pc_'+i.split('/')[1]+'.cpp',intro+convert(source(objects[i])))
    return dispatch,intro+convert(net)
