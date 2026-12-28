            // In a QA-only build, consume a short local replay sent to the
            // isolated working directory. Never inspect gameplay data.
            if(std::getenv("GAMMA_QA_REHEARSE")&&t>=15500){
                struct Stroke {int duration,x,y,rx,ry,buttons,repeat,hold;};
                static Stroke plan[24]{};
                static long long previous=-1,until=0,poll=0,step=0;
                static int size=0;
                if(ms>=poll){
                    poll=ms+60;
                    if(auto* f=std::fopen("factory.pad","rb")){
                        long long id=0;
                        if(std::fscanf(f,"%lld",&id)==1&&id>previous){
                            previous=id;size=0;until=ms;step=0;
                            if(id==9223372036854775807LL)PostMessageW(static_cast<HWND>(app::Window()),WM_CLOSE,0,0);
                            while(size<24){
                                auto& s=plan[size];
                                if(std::fscanf(f,"%d%d%d%d%d%d%d%d",&s.duration,&s.x,&s.y,&s.rx,&s.ry,&s.buttons,&s.repeat,&s.hold)!=8)break;
                                if(s.duration<1||s.duration>24000||s.repeat<0||s.hold<0)break;
                                ++size;
                            }
                        }
                        std::fclose(f);
                    }
                }
                while(step<size&&ms>=until+plan[step].duration){until+=plan[step].duration;++step;}
                if(step<size){
                    const auto& s=plan[step];
                    p.lx=int16_t(s.x);p.ly=int16_t(s.y);p.rx=int16_t(s.rx);p.ry=int16_t(s.ry);
                    if(!s.repeat||((ms-until)%s.repeat<s.hold))p.buttons=uint16_t(s.buttons);
                }
            }else if(t<0) p.buttons=0;