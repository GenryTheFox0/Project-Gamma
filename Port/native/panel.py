import os
def panel(s,one):
    s=one(s,'    bool capture_swap_ = false,photo_loop_=false;','    int preset_view_=-1;\n    bool capture_swap_ = false,photo_loop_=false;')
    s=one(s,'        auto p=photo::Get();','''        auto p=preset_view_>=0 ? photo::Preset(unsigned(preset_view_)) : photo::Get();
        if(preset_view_>=0&&w>0 && h>0){
            float crop=std::min(float(w),float(h)*46.f/62.f);
            display_.rect[2]=crop;
        }''')
    s=one(s,'    display_.photo[1]=photo::Active() && display_.rect[2]*1.01f<vw ? 1.f : 0.f;', '''    display_.photo[1]=preset_view_<0 && photo::Active() && display_.rect[2]*1.01f<vw ? 1.f : 0.f;''')
    s=one(s,'    D3D12_VIEWPORT vp{(swap_w_ - vw) / 2, (swap_h_ - vh) / 2, vw, vh, 0, 1};','''    D3D12_VIEWPORT vp{(swap_w_ - vw) / 2, (swap_h_ - vh) / 2, vw, vh, 0, 1};
    if(preset_view_>=0){
        auto a=photo::Layout(float(swap_w_),float(swap_h_));
        vp.TopLeftX=a.left+std::round((22+51*preset_view_)*a.scale);
        vp.TopLeftY=a.top+std::round(158*a.scale);
        vp.Width=std::round(46*a.scale);
        vp.Height=std::round(62*a.scale);
    }''')
    s=one(s,'    RenderUi();\n    // QA must see','''    if(photo::Visible() && resolved!=resolved_.end() && resolved->second.res){
        auto& view=resolved->second;
        for(int i=0;i<7;++i){
            preset_view_=i;
            BlitToSwap(view.res.Get(),view.state,view.format,ComponentMapping(t),
                       uint32_t(std::ceil(view.width*view.scale)),uint32_t(std::ceil(view.height*view.scale)));
        }
        preset_view_=-1;
    }
    RenderUi();
    // QA must see''')
    if os.getenv('GAMMA_TEST_PHOTO'):
        s=one(s,'    RenderUi();\n    // QA must see','''    RenderUi();
    if(photo_loop_&&gamma_menu::Visible()&&std::getenv("GAMMA_QA_MUTE")){static unsigned ui=0;++ui;if(ui%10==6){cap_dir_=app::ExeDir()/("WinUI-"+std::to_string(ui));std::error_code ec;std::filesystem::create_directories(cap_dir_,ec);capture_swap_=!ec;}}\n    if(photo_loop_&&photo::Active()&&std::getenv("GAMMA_QA_MUTE")){
        static unsigned k=0;
        ++k;
        if(k==7 || k==48 || k==65 || k==79) {
            cap_dir_=app::ExeDir()/("PhotoPanel-"+std::to_string(k));
            std::error_code ec;
            std::filesystem::create_directories(cap_dir_,ec);
            capture_swap_=!ec;
        }
    }
    // QA must see''')
    return s
