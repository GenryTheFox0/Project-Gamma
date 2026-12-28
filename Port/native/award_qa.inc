    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_AWARDS")){
        static const int test=std::atoi(std::getenv("GAMMA_QA_AWARDS"));
        static u64 boot=now;static unsigned stage=0;
        static bool popup=false;
        if(!popup&&ui.toast&&now>ui.toast+1200){
            popup=true;
            SetPropW(static_cast<HWND>(app::Window()),L"GammaQAToast",HANDLE(1));
            if(test==2)boot=now;
        }
        auto send=[](unsigned k){
            auto w=static_cast<HWND>(app::Window());
            PostMessageW(w,WM_KEYDOWN,k,0);
            PostMessageW(w,WM_KEYUP,k,0xC0000001);
        };
        if(test==1||(test==2&&popup)||test==4){
            auto ms=now-boot;
            if(!stage&&ms>6800){send(VK_F6);++stage;}
            else if(stage==1&&ms>7830){send(VK_DOWN);++stage;}
            else if(stage==2&&ms>8800){send(VK_RIGHT);++stage;}
            else if(stage==3&&ms>9900){send(VK_RIGHT);send(VK_END);++stage;}
            else if(stage==4&&ms>10900){send(VK_ESCAPE);++stage;}
            else if(stage==5&&ms>11900){send(VK_F10);++stage;}
            else if(stage==6&&ms>13000){send(VK_RIGHT);++stage;}
            else if(stage==7&&ms>14100){send(test==4?VK_RETURN:VK_ESCAPE);++stage;}
        }
        if(test==3&&Active()&&now>ui.entered+2100&&ui.last==page.load())send(VK_ESCAPE);
    }