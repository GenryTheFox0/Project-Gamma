            else if(std::getenv("GAMMA_QA_MAP")){
                static int last=0;
                static int phase=0;
                const auto win=static_cast<HWND>(app::Window());
                auto mouse=[&](UINT msg,WPARAM key,int x,int y){PostMessageW(win,msg,key,MAKELPARAM(x,y));};
                if(phase==0&&t>44500){
                    mouse(WM_LBUTTONDOWN,MK_LBUTTON,1078,64);
                    mouse(WM_LBUTTONUP,0,1078,64);phase++;
                }
                if(phase==1&&t>47200){mouse(WM_LBUTTONDOWN,MK_LBUTTON,640,400);phase++;}
                if(phase==2&&t<=48200)mouse(WM_MOUSEMOVE,MK_LBUTTON,640-int((t-47200)*220/1000),400);
                if(phase==2&&t>48200){mouse(WM_LBUTTONUP,0,420,400);phase++;}
                if(phase==3&&t>49700){mouse(WM_LBUTTONDOWN,MK_LBUTTON,420,400);phase++;}
                if(phase==4&&t<=50700)mouse(WM_MOUSEMOVE,MK_LBUTTON,420,400+int((t-49700)*160/1000));
                if(phase==4&&t>50700){mouse(WM_LBUTTONUP,0,420,560);phase++;}
                if(phase==5&&t>52200){mouse(WM_MOUSEWHEEL,MAKEWPARAM(0,-360),420,400);phase++;}
                if(phase==6&&t>54400){mouse(WM_MOUSEWHEEL,MAKEWPARAM(0,360),420,400);phase++;}
                if(phase==7&&t>56800){mouse(WM_RBUTTONDOWN,MK_RBUTTON,520,380);mouse(WM_RBUTTONUP,0,520,380);phase++;}
                if(t/500>last){last=int(t/500);LOGR("MAPQA t=%llu phase=%d",uint64_t(t),phase);}
            }
