        if(test==5){
            static u64 started=0;
            if(!started&&gamma_front_pointer::active())started=now;
            if(started){
                const auto t=now-started;
                auto win=static_cast<HWND>(app::Window());
                auto click=[&](int row){
                    RECT area;GetClientRect(win,&area);
                    const int x=area.right*650/1280,y=area.bottom*(row==3?554:594)/720;
                    LPARAM pos=MAKELPARAM(x,y);
                    PostMessageW(win,WM_MOUSEMOVE,0,pos);
                    PostMessageW(win,WM_LBUTTONDOWN,MK_LBUTTON,pos);
                    PostMessageW(win,WM_LBUTTONUP,0,pos);
                    LOGR("QA click %d x=%d y=%d",row+1,x,y);
                };
                if(!stage&&t>1150){click(3);++stage;}
                else if(stage==1&&t>3290){send(VK_ESCAPE);++stage;}
                else if(stage==2&&t>4540){click(4);++stage;}
                else if(stage==3&&t>6580){send(VK_RETURN);++stage;}
                else if(stage==4&&t>7800){
                    PostMessageW(win,WM_SYSKEYDOWN,VK_F10,0);
                    PostMessageW(win,WM_SYSKEYUP,VK_F10,0xC0000001);
                    ++stage;
                }
                else if(stage==5&&t>8620){send(VK_RIGHT);++stage;}
                else if(stage==6&&t>9560){send(VK_RETURN);++stage;}
            }
        }