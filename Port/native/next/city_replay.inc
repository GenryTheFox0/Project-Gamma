        const auto city=GammaCameraQAStart();
        if(city && std::getenv("GAMMA_QA_CAMERA")){
            // Keep the avatar stationary, then scan the same skyline in each run.
            auto t=uint32_t(GetTickCount64()-city);
            const auto timeFromSpawn=t;
            t=t>7500?t-7500:0;
            if(const char* turn=std::getenv("GAMMA_QA_ALLEY_CAR")){
                // After the two tutorial prompts run to the curb and grab a parked car.
                if(timeFromSpawn<8400)p.buttons=timeFromSpawn%720<180?0x1000:0;
                else if(timeFromSpawn>=12700){
                    const int u=int(timeFromSpawn-12700), side=turn[0]=='R'?1:-1;
                    const int a=std::clamp(std::atoi(turn+1),350,1900);
                    if(u<a){p.lx=int16_t(side*18800);p.ly=26900;}
                    if(u>=a-140&&u<a+45)p.buttons=0x4000;
                    if(u>=a+590 && u<a+860)p.buttons=0x2000;
                    if(u>=a+2100&&u<a+4700){p.ly=18500;}
                    if(u>=a+4600&&u<a+5500)p.lx=int16_t(-side*19600);
                    if(u>=a+7700&&u<a+7860)p.buttons=0x4000;
                    if(u>=a+9900){
                        const unsigned k=(u-a-9900)%8000;
                        if(k<1100|| (k>=4000&&k<5350))p.ly=26500;
                        if((k>=0&&k<220)||(k>=1340&&k<1560))p.buttons=0x2000;
                        if(k>=6120&&k<6400)p.buttons=0x4000;
                    }
                }
            }else if(const auto* trial=std::getenv("GAMMA_QA_CAR_RUN")){
                // Isolated input replay only. Exit the last hint, then grab a passing car.
                if(timeFromSpawn<8400)p.buttons=timeFromSpawn%720<180?0x1000:0;
                else{
                    const unsigned u=timeFromSpawn-8400;
                    const unsigned part=u%10400;
                    if(u<700&&trial[0]=='2'){p.lx=-22000;p.ly=-9000;}
                    if(u<510&&trial[0]=='3'){p.lx=21000;p.ly=10000;}
                    if(part>=880&&part<1140&&trial[0]!='1')p.buttons=0x4000;
                    if((part>=1300&&part<1560)||(part>=2130&&part<2450)||(part>=7880&&part<8110))p.buttons=0x2000;
                    if(part>=2600&&part<4500){p.ly=21100;p.lx=7200;}
                    if(part>=4700&&part<5500)p.lx=-21700;
                    if(part>=6600&&part<6770)p.buttons=0x4000;
                    if(part>=8350&&part<9620)p.ly=22800;
                }
            }else if(timeFromSpawn<11000)p.buttons=timeFromSpawn%720<180?0x1000:0;
            else if(t>=5000 && t<5740)p.ry=23600;
            else if(t>=9600 && t<11000)p.rx=14800;
            else if(t>=14100 && t<15300)p.rx=-14800;
            else if(t>=18100 && t<18700)p.ry=-13600;
            else if(t>=21400 && t<22600)p.rx=17200;
            else if(t>=25900 && t<27400)p.rx=-17200;
            else if(t>=29400 && t<30000)p.ry=15000;
            else if(t>=31800 && t<34200){p.ly=21900;p.buttons=t%580<147?0x2000:0;}
            else if(t>=35200 && t<36100)p.buttons=0x2000;
            else if(t>=41200 && t<41900)p.buttons=0x2000;
            else if(t>=46500&&std::getenv("GAMMA_QA_CITY_LONG")){
                const auto phase=(t-46500)%21600;
                if(phase<10400)p.ly=27000;
                if(phase>10100&&phase<11800)p.rx=18000;
                if(phase<13500&&phase%4000<320)p.buttons=0x1000;
                if(phase>14500&&phase<16600)p.buttons=phase%720<173?0x2000:0;
                if(phase>18700&&phase<20300)p.buttons=phase%550<159?0x4000:0;
            }
        }else if(epoch>=0 && ms-epoch<17450){