"""The original menu opens the library in the title's own swap chain."""
import os

def integrate(here,objects,source,put,one,d12):
    # The save mount is owned by the content service, not by the render
    # or window thread. Never wait here with the renderer lock held.
    content=source(objects['xam/content'])
    content=one(content,'std::mutex g_hulk_save_lock;','std::mutex g_hulk_save_lock;\nbool closing_on_desktop=false;')
    content=one(content,'if (g_hulk_mount || !::hulk::save::IsHulkSaveSlot','if (closing_on_desktop || g_hulk_mount || !::hulk::save::IsHulkSaveSlot')
    content+="""
namespace kernel {
bool RequestSaveSafeExit(bool (*closeWindow)()) {
    std::unique_lock lock(g_hulk_save_lock,std::try_to_lock);
    if(!lock || g_hulk_mount)return false;
    if(!closing_on_desktop)closing_on_desktop=closeWindow();
    return closing_on_desktop;
}
}
"""
    objects['xam/content']=put('content.cpp',content)
    d12=one(d12,'#include "gamma_textures.h"', '#include "gamma_textures.h"\n#include "awards.h"\n#include "xam/xam.h"')
    d12=one(d12,'    void RenderUi();','''    void RenderUi();
    // Descriptor zero is ImGui's font atlas. Achievement handles remain
    // stable until shutdown, including across swap-chain resizing.
    static constexpr unsigned kAwardLimit=64;
    std::unordered_map<uint32_t,Texture> award_icons_;
    std::unordered_map<uint32_t,uintptr_t> award_views_;
    uintptr_t AwardIcon(uint32_t image);''')
    d12=one(d12,' 1, true, ui_heap_);',' 1+kAwardLimit, true, ui_heap_);')
    d12=one(d12,'void D3D12Backend::RenderUi() {',source(here/'award_icon.inc')+'\nvoid D3D12Backend::RenderUi() {')
    d12=one(d12,'    if (app::kGame.ui) app::kGame.ui(fps_);','''    if (app::kGame.ui) app::kGame.ui(fps_);
    gamma_awards::Render([&](uint32_t image){return AwardIcon(image);});''')
    hold=source(here/'photo_hold.inc').strip()
    if hold not in d12: raise RuntimeError('Unexpected photo hold block')
    updated=hold.replace('(photo::Active())','(photo::Active() || gamma_awards::Active())')
    updated=updated.replace('!IsWindow(window))photo::Reset();','!IsWindow(window)){photo::Reset();gamma_awards::Reset();}')
    d12=one(d12,hold,updated)
    awards=source(here/'awards.cpp')
    if os.getenv('GAMMA_TEST_AWARDS'):
        d12=one(d12,'    RenderUi();\n    // QA must see','    RenderUi();\n'+source(here/'award_qa_capture.inc')+'\n    // QA must see')
        awards=one(awards,'    // controlled exercise of the native input path',source(here/'award_qa.inc'))
    if os.getenv('GAMMA_TEST_POINTER'):
        awards='#include "frontend_pointer.hpp"\n'+awards
        awards=one(awards,'        if(test==1||(test==2&&popup)||test==4){',source(here/'audit/award_pointer.inc')+'\n        if(test==1||(test==2&&popup)||test==4){')
    if os.getenv('GAMMA_TEST_FACTORY'):
        d12=one(d12,'    // QA must see',source(here/'audit/factory_frames.inc')+'\n    // QA must see')
    objects['+awards']=put('awards.cpp',awards)
    return d12
