            if(id=="Crimson_HD" && (crimson&15u) && bytes+32ull*1398276<=(512ull<<20) && total+32<=2048){
                const auto phases=mod/L"game/F7";
                gamma_mods::Pin safe(phases,true);
                bool ok=!!safe;
                fs::path files[32]{};
                for(unsigned i=0;ok&&i<32;i++){
                    wchar_t name[32]{};
                    std::swprintf(name,32,L"c7f7b10d000000%02x.dds",i+1);
                    files[i]=phases/name;
                    gamma_mods::Pin file(files[i],false);
                    LARGE_INTEGER n{};uint32_t h[37]{};DWORD rd=0;
                    ok=file&&GetFileSizeEx(file.get(),&n)&&n.QuadPart==1398276&&
                       ReadFile(file.get(),h,sizeof(h),&rd,nullptr)&&rd==sizeof(h)&&
                       h[0]==0x20534444u&&h[1]==124&&h[21]==0x30315844u&&h[32]==98&&
                       h[33]==3&&!h[34]&&h[35]==1&&h[4]==1024&&h[3]==1024&&h[7]==11;
                }
                if(ok){
                    for(unsigned i=0;i<32;i++)g.files[gamma_fury::phaseKey(i+1)]=files[i];
                    crimson|=128;total+=32;bytes+=32ull*1398276;
                    LOGR("GAMMA F7: 32 intermediate albedos ready");
                }
            }

