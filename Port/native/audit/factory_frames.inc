    if(std::getenv("GAMMA_QA_REHEARSE")&&std::getenv("GAMMA_QA_MUTE")&&!gamma_awards::Active()){
        static unsigned k=0;
        if(++k%67==0){
            cap_dir_=app::ExeDir()/("View-"+std::to_string((k/67)%4));
            std::error_code ec;std::filesystem::create_directories(cap_dir_,ec);capture_swap_=!ec;
        }
    }