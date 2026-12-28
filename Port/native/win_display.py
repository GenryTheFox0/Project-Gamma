def desktop(host,d12,one):
    # The window owns WS_ style transitions. Shader and sampler changes are
    # consumed only at a frame boundary (after the previous GPU list).
    host=one(host,'    const Settings& s = Get();\n    HMONITOR mon', '''    Settings s=Get();
    s.display_mode=gamma_menu::Fullscreen()?DisplayMode::Borderless:DisplayMode::Windowed;
    HMONITOR mon''')
    host=one(host,'    Mode out = Output();','''    Mode out = Output();
    if(s.display_mode==DisplayMode::Windowed){
        const int targetH=std::max<int>(360,int(gamma_menu::Height()));
        const int targetW=targetH==600?800:targetH==768?1024:targetH==480?854:targetH*16/9;
        const int maxW=std::max<int>(320,mi.rcWork.right-mi.rcWork.left-40);
        const int maxH=std::max<int>(240,mi.rcWork.bottom-mi.rcWork.top-72);
        const double fit=std::min({1.0,double(maxW)/targetW,double(maxH)/targetH});
        out.width=uint32_t(std::lround(targetW*fit));
        out.height=uint32_t(std::lround(targetH*fit));
    }''')
    host=one(host,'    if(photo::Message(msg,wp,lp)){','''    if(msg==WM_SYSKEYDOWN && wp==VK_RETURN && (uintptr_t(lp)&(1ull<<29))){
        if(!(uintptr_t(lp)&(1ull<<30)))gamma_menu::ToggleWindow();
        return 0;
    }
    if(msg==WM_SYSCHAR && wp==VK_RETURN)return 0;
    if(photo::Message(msg,wp,lp)){''')
    host=one(host,'    uint32_t cap = Get().fps_cap;','    uint32_t cap = gamma_menu::Fps();')
    host=one(host,'    while (clock::now() + std::chrono::milliseconds(2) < next) Sleep(1);\n    while (clock::now() < next) std::this_thread::yield();','''    struct Pacer {
        HANDLE timer=CreateWaitableTimerExW(nullptr,nullptr,0x00000002,TIMER_MODIFY_STATE|SYNCHRONIZE);
        ~Pacer(){if(timer)CloseHandle(timer);}
    };
    thread_local Pacer pacer;
    const auto left=std::chrono::duration_cast<std::chrono::microseconds>(next-clock::now()).count();
    if(left>480 && pacer.timer) {
        LARGE_INTEGER due{};due.QuadPart=-10*(left-300);
        if(SetWaitableTimer(pacer.timer,&due,0,nullptr,nullptr,FALSE))
           WaitForSingleObject(pacer.timer,static_cast<DWORD>(left/1000+5));
    }
    while(clock::now()+std::chrono::milliseconds(2)<next)Sleep(1);
    while(clock::now()<next)std::this_thread::yield();''')
    a=d12.index('static float GammaPCScale(');b=d12.index('bool D3D12Backend::Init(',a)
    d12=d12[:a]+'''static float GammaPCScale(uint32_t h){
    return h?float(gamma_menu::Height())/h:1.f;
}
'''+d12[b:]
    d12=one(d12,'    float scale_ = 1;','    uint32_t desktop_aniso_ = 0;\n    float scale_ = 1;')
    d12=one(d12,'    scale_ = GammaPCScale(guest_h_);','    scale_ = GammaPCScale(guest_h_);\n    desktop_aniso_=gamma_menu::Filter();')
    d12=d12.replace('app::Get().aniso','desktop_aniso_').replace('bool vsync = app::Get().vsync;', 'bool vsync=gamma_menu::Sync();')
    d12=one(d12,'    if (float scale = GammaPCScale(guest_h_); scale != scale_) {','''    desktop_aniso_=gamma_menu::Filter();
    if (float scale = GammaPCScale(guest_h_); scale != scale_) {''')
    d12=one(d12,'        scale_ = scale;','''        // Old resolves stay valid until overwritten; release obsolete spare slots.
        while(!spare_resolved_.empty())DropSpare(spare_resolved_.begin());
        clean_frame_=~0ull;
        targets_prepared_=false;
        scale_ = scale;''')
    return host,d12
