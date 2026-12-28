    // QA pulses through the actual input ABI. Off unless explicitly requested.
    static const char* qa = std::getenv("GAMMA_QA_PAD");
    if (qa && port == 0 && std::getenv("GAMMA_QA_MUTE")) {
        using Clock = std::chrono::steady_clock;
        static const auto start = Clock::now();
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-start).count();
        p = {};
        p.connected = true;
        static long long epoch=-1;
        if(std::getenv("GAMMA_QA_MOVE_FRONTEND") && GammaTestMenuReady() && epoch<0)epoch=ms;
        if(epoch>=0 && ms-epoch<17450){
            const auto dt=ms-epoch;
            if(!std::getenv("GAMMA_QA_POINTER")){
            for(auto step:{1300,2390,3470,9000})if(dt>=step&&dt<step+176)p.buttons=0x0002;
            for(auto step:{5160,10700})if(dt>=step&&dt<step+175)p.buttons=0x1000;
            if(dt>=14800&&dt<14975)p.buttons=0x0002;
            }
        }else if (!gamma_qa_mission.load()) {
            if (ms % 1120 < 200) p.buttons = (ms / 1120) % 4 == 1 ? 0x0010 : 0x1000;
        } else {
            static const auto level=Clock::now();
            auto t=std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-level).count();
            static const auto hold=[](){auto* opt=std::getenv("GAMMA_QA_STORY_MS");return opt?std::atoi(opt):0;}();
            t-=hold;
            if(t<0) p.buttons=0;
            else if(t<4500) p.buttons=t%800<180 ? 0x1000 : 0;
            else if(t<27000) p.buttons=t%158<79 ? 0xf000 : 0;
            else if(t<42000) { p.ly=23500; p.buttons=t%520<130 ? 0x4000 : 0; }
            else if(std::getenv("GAMMA_QA_SOAK")){
                const auto ms=t-42000;
                const auto rot=ms%15500;
                if(rot<8050)p.ly=27500;
                if(rot>7500&&rot<9200)p.rx=14800;
                if(ms%3300<140)p.buttons=0x1000;
                else if(ms%730<125)p.buttons=0x4000;
                else if(ms%2800<190)p.buttons=0x8000;
            }
            else if(t<44000) p.buttons=t<42400 ? 0x0010 : 0;
            else if (std::getenv("GAMMA_QA_PC_PAGE")) {
                if(t<44300) p.buttons=0x0100;
                else if(t>=45200 && t<48350 && (t-45200)%450<160) p.buttons=0x0002;
                else if(t>=48900 && t<49150) p.buttons=0x1000;
                else if(t>=50300 && t<53700 && (t-50300)%480<170) p.buttons=0x0001;
                else if(t>=54400 && t<54650) p.buttons=0x0008;
                else if(t>=56800 && t<57000)p.buttons=0x0200;
                else if(t>=60100 && t<60300)p.buttons=0x0200;
                else if(t>=62200 && t<62500)p.buttons=0x0200;
                else if(t>=64400 && t<64600)p.buttons=0x2000;
            }
        }
    }
