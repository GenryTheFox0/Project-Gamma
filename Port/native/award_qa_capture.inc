    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_AWARDS")){
        static unsigned k=0,group=0;static bool old=false;
        if(!gamma_awards::Active()){k=0;old=false;}else{
            if(!old){++group;old=true;}
            ++k;
            if(k==21||k==72||k==125||k==177){
                cap_dir_=app::ExeDir()/("Gallery-"+std::to_string(group)+"-"+std::to_string(k));
                std::error_code ec;std::filesystem::create_directories(cap_dir_,ec);capture_swap_=!ec;
            }
        }
        if(auto* w=static_cast<HWND>(app::Window());w&&GetPropW(w,L"GammaQAToast")){
            RemovePropW(w,L"GammaQAToast");
            cap_dir_=app::ExeDir()/"Popup";
            std::error_code ec;std::filesystem::create_directories(cap_dir_,ec);capture_swap_=!ec;
        }
    }