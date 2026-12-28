            if(t>=12200&&std::getenv("GAMMA_QA_SOLDIER")){
                extern void SoldierObservations(const uint8_t*);
                SoldierObservations(base);
                // Replay regular movement and buttons on the factory checkpoint.
                // All times are relative to the 5111A cut scene, not host FPS.
                const auto t0=t-12200;
                struct Step {int ms,x,y,mask,period,down;};
                static constexpr Step route[]={
                    {1100,0,0,0,1,1},{1260,0,0,4096,1,1},{1740,0,0,0,1,1},
                    {2530,0,29500,0,1,1},{4930,0,24200,16384,350,137},
                    {5690,0,0,0,1,1},{7390,0,0,4096,840,135},
                    {8600,0,29500,0,1,1},{11560,-4100,27400,16384,350,125},
                    {13000,-30500,0,0,1,0},{16500,-22000,0,16384,345,125},
                    {19200,0,0,32768,540,166},{20200,0,0,4096,800,162},
                    {23300,23500,0,16384,300,120},{26500,0,20000,32768,490,141},
                    // Soldier1: the first gate breaks at 26.48 s. Enter and
                    // turn left down the corridor, away from the rubble.
                    {28200,0,26800,0,1,1},{30700,-28500,0,16384,365,136},
                    // Accept the camera tutorial without losing the left turn.
                    {33800,-16300,0,4096,650,140},
                    {38700,-27000,0,16384,354,139},{41300,0,0,32768,524,172},
                    // Sweep the room along its long axis. Pulses use elapsed
                    // milliseconds and last at least four 30 Hz input polls.
                    {43800,-24800,-4800,16384,378,144},{45100,0,0,4096,706,156},
                    {47100,0,0,32768,531,170},{49400,21800,2600,16384,375,151},
                    {51300,0,0,32768,526,169},{51900,0,0,0,1,1}
                };
                const auto at=t0<51900?t0:33800+(t0-51900)%18100;
                for(auto& step:route)if(at<step.ms){
                    p.lx=int16_t(step.x);p.ly=int16_t(step.y);
                    if(at%step.period<step.down)p.buttons=uint16_t(step.mask);
                    break;
                }
                // Optional comparison runs from the same unmodified slot.
                // Change only regular gamepad inputs, never the NPC state.
                static const int variant=[]{
                    const auto* v=std::getenv("GAMMA_QA_SOLDIER_VARIANT");
                    return v?std::atoi(v):0;
                }();
                if(variant==1 && t0>=50100){
                    // The first three hits match Soldier2. In the back half
                    // sweep across the conveyors, then return to the center.
                    const auto u=(t0-50100)%15300;
                    static constexpr Step sweep[]={
                        {2450,1800,-24100,16384,354,152},{4200,0,0,32768,535,170},
                        {6350,25000,4300,16384,378,148},{8100,2000,9800,32768,488,162},
                        {9500,0,0,4096,875,143},{12600,-17300,17800,16384,337,140},
                        {14500,0,0,32768,553,172},{15300,0,0,0,1,1}
                    };
                    for(auto& step:sweep)if(u<step.ms){
                        p.lx=int16_t(step.x);p.ly=int16_t(step.y);
                        p.buttons=u%step.period<step.down?uint16_t(step.mask):0;
                        break;
                    }
                }else if(variant==2 && t0>=34700){
                    // Exercise the alternate Carried -> Dead path as well
                    // as normal hit reactions. B is grab, X and Y attack.
                    const auto u=(t0-34700)%6800;
                    if(u<1100){p.lx=-23500;p.ly=-4700;p.buttons=u<245?0x2000:0;}
                    else if(u<2200){p.lx=0;p.ly=0;p.buttons=u<1330?0x4000:0;}
                    else if(u<4250){p.lx=9000;p.ly=-21000;p.buttons=u%490<164?0x8000:0;}
                    else if(u<5350){p.lx=0;p.ly=0;p.buttons=u<4450?0x1000:0;}
                    else {p.lx=16000;p.ly=14000;p.buttons=u%352<140?0x4000:0;}
                }
            }else if(t<0) p.buttons=0;
