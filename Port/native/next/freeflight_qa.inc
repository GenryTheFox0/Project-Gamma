    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_FLIGHT")){
        const auto open=GammaCameraQAStart();
        static int n=0;
        if(open){
            const auto dt=GetTickCount64()-open;
            struct Trigger{uint32_t t,key;bool press;};
            static const Trigger keys[]={
                {11200,VK_F4,true},{11450,VK_F4,false},{12500,'D',true},{13000,'D',false},
                {13200,'E',true},{13300,VK_SHIFT,true},{13400,VK_UP,true},{13780,VK_UP,false},
                {15950,VK_SHIFT,false},{16000,'E',false},{17000,'H',true},{17100,'H',false},
                {18100,VK_F5,true},{18200,VK_F5,false},{18800,VK_RIGHT,true},{19100,VK_RIGHT,false},
                {20200,VK_LEFT,true},{20800,VK_LEFT,false},{21800,'H',true},{21900,'H',false},
                {22800,'R',true},{22900,'R',false},{23900,VK_ESCAPE,true},{24000,VK_ESCAPE,false}
            };
            while(n<int(std::size(keys))&&dt>=keys[n].t){
                const auto k=keys[n++];
                PostMessageW(static_cast<HWND>(app::Window()),k.press?WM_KEYDOWN:WM_KEYUP,k.key,k.press?0:0xc0000001);
            }
        }
    }