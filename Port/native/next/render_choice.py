"""Expose only backends built with this PC profile. Switch at next boot."""
def adapt(here,root,jobs,source,put,one,vk,dx,photo=False):
    if not (vk or dx):return
    if vk:
        from next import vkpc
        vkpc.adapt(here,root,jobs,source,put,one)
    if dx:
        from next import dx11pc
        dx11pc.adapt(here,root,jobs,source,put,one)
        from next import dx11pc_dds
        dx11pc_dds.adapt(here,root,jobs,source,put,one)
    backends=['D3D12']+(['D3D11'] if dx else [])+(['Vulkan'] if vk else [])
    decl=' '.join('bool '+b+'Healthy();' for b in backends[1:])
    use=' || '.join(b+'Healthy()' for b in backends[1:])
    d=source(jobs['gpu/d3d12'])
    d=one(d,'    bool Healthy(){std::lock_guard lock(guard);return active&&SUCCEEDED(active->GetDeviceRemovedReason());}',f'''
    {decl}
    bool Healthy(){{
        {{std::lock_guard lock(guard);if(active)return SUCCEEDED(active->GetDeviceRemovedReason());}}
        return {use};
    }}''')
    if vk:
        d=one(d,'bool HasDesktopPresenter(Backend& backend) {','''bool HasVulkanDesktopPresenter(Backend&);
bool DispatchVulkanDesktopFrame(Backend&,const DesktopFrameView&);
bool HasDesktopPresenter(Backend& backend) {''')
        d=one(d,'    return dynamic_cast<D3D12Backend*>(&backend)!=nullptr;', '    return dynamic_cast<D3D12Backend*>(&backend)!=nullptr || HasVulkanDesktopPresenter(backend);')
        d=one(d,'d3d->PresentDesktop(image);\n    else NoRenderer();','d3d->PresentDesktop(image);\n    else if(!DispatchVulkanDesktopFrame(backend,image)) NoRenderer();')
    jobs['gpu/d3d12']=put('render_choice_dx12.cpp',d)
    d9=source(jobs['xdk/d3d9'])
    d9=one(d9,'       app::Get().renderer!=app::Renderer::D3D12 ||','       ('+' && '.join('app::Get().renderer!=app::Renderer::'+b for b in backends)+') ||')
    jobs['xdk/d3d9']=put('render_choice_submission.cpp',d9)
    if photo:
        photo_unit=source(jobs['+photo'])
        photo_unit=one(photo_unit,'return app::Get().renderer==app::Renderer::D3D12;', 'return '+' || '.join('app::Get().renderer==app::Renderer::'+v for v in backends)+';')
        jobs['+photo']=put('render_choice_photo.cpp',photo_unit)
    host=source(jobs['+pc_host'])
    choices={'D3D12':'DirectX 12','D3D11':'DirectX 11','Vulkan':'Vulkan'}
    rows=',\n'.join('    {app::Renderer::'+b+', L"'+b.lower()+'", "'+choices[b]+'"}' for b in backends)
    body=one(source(here/'next/render_choice.inc'),'/* PC_BACKENDS */',rows)
    host=one(host,'namespace gamma_pc {\nnamespace {',body+'\nnamespace gamma_pc {\nnamespace {')
    host=one(host,'    s.renderer=app::Renderer::D3D12;', '    s.renderer=gamma_render::boot(Profile(),test,s.renderer);')
    jobs['+pc_host']=put('render_choice_host.cpp',host)
    ui=source(jobs['+menu'])
    ui='namespace gamma_render {const char* selection();bool cycle(int);bool pending();}\n'+ui
    ui=one(ui,'    if(tab==4){\n        confirm=-1;', '''    if(tab==0&&row==5){
        confirm=-1;
        if(!gamma_render::cycle(dir))notify(1);
        else if(gamma_render::pending())notify(6);
        return;
    }
    if(tab==4){
        confirm=-1;''')
    ui=one(ui,'{0,1,9,10,-1,-2,-3}','{0,1,9,10,-1,-2,8}')
    ui=one(ui,'        row(5,"Game volume","Громкость игры",std::to_string(v[8])+"%");',
        '''        row(5,"Renderer","Рендер",std::string(gamma_render::selection())+(gamma_render::pending()?" *":""));''')
    ui=one(ui,'        row(6,"PC controls","Клавиши"," >");','        row(6,"Game volume","Громкость игры",std::to_string(v[8])+"%");')
    ui=one(ui,'tab==0?native("Графика и звук","Graphics and audio")','tab==0?native("Графика","Graphics")')
    jobs['+menu']=put('render_choice_menu.cpp',ui)
    print('PC renderers: '+', '.join(backends)+'; persisted next launch',flush=True)
