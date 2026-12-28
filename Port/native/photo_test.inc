   if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PAD")){
       static unsigned frame=0; ++frame;
       auto key=[](int vk){
           auto h=static_cast<HWND>(app::Window());
           PostMessageW(h,WM_KEYDOWN,vk,1);
           PostMessageW(h,WM_KEYUP,vk,1|(3ull<<30));
       };
       if(frame==1350)key(VK_F2);
       if(frame==1360||frame==1370||frame==1380||frame==1390)key(VK_RIGHT);
       if(frame==1403)key(VK_ESCAPE);
       if(frame==1870||frame==3090||frame==3880)key(VK_F2);
       if(frame==1880||frame==3100||frame==3890){
           for(int i=0;i<3;i++)key(VK_DOWN);
           key(frame==1880?VK_LEFT:VK_RIGHT);
           key(VK_DOWN);key(VK_LEFT);
           key(VK_DOWN);key(VK_LEFT);
           key(VK_DOWN);key(VK_LEFT);
       }
       if(frame==1892||frame==3112||frame==3902)key(VK_RETURN);
       if(frame==2810)key(VK_F4);
       if(frame==2822)key(VK_F5);
       if(frame==2830)key(VK_TAB);
       if(frame==2834)key(VK_F5);
       if(frame==2844){key(VK_TAB);key('4');key(VK_ADD);key(VK_ADD);key('G');}
       if(frame==2856)key(VK_F5);
       if(frame==2864)key('H');
       if(frame==2869)key(VK_ESCAPE);
       if(frame==3590){key(VK_F4);}
       if(frame==3613){key('3');key('V');}
       if(frame==3620)key(VK_F5);
       if(frame==3628)key(VK_F4);
   }