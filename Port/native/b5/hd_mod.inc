    // Each enabled HD mod owns DDS files addressed by the complete original
    // top-level hash. Later entries win, just as in the Studio mod list.
    const auto exe=app::ExeDir();
    const auto home=(exe.filename()==L"Direct"&&exe.parent_path().filename()==L"Gamma")
                         ?exe.parent_path().parent_path():exe;
    const auto mods=home/L"Mods";
    gamma_mods::Pin base(mods,true);
    if(base){
        uint64_t bytes=0;
        unsigned total=0;
        for(auto& id:gamma_mods::enabled(home)){
            const auto mod=mods/id;
            gamma_mods::Pin mp(mod,true);if(!mp)continue;
            gamma_mods::Pin gp(mod/L"game",true);if(!gp)continue;
            const auto folder=mod/L"game/GammaHD";
            gamma_mods::Pin dp(folder,true);if(!dp)continue;
            std::error_code err;unsigned count=0;
            for(fs::directory_iterator it(folder,err),end;!err&&it!=end&&total<2048;it.increment(err)){
                const auto p=it->path();
                const auto name=p.stem().wstring();
                if(p.extension()!=L".dds"||name.size()!=16||name.find_first_not_of(L"0123456789abcdefABCDEF")!=name.npos)continue;
                gamma_mods::Pin file(p,false);if(!file)continue;
                const uint64_t key=KeyInName(name);if(!key)continue;
                LARGE_INTEGER size{};uint32_t h[37]{};DWORD got=0;
                if(!GetFileSizeEx(file.get(),&size)||size.QuadPart<164||size.QuadPart>33554432||
                   !ReadFile(file.get(),h,sizeof(h),&got,nullptr)||got!=sizeof(h)||
                   h[0]!=0x20534444u||h[1]!=124||h[21]!=0x30315844u||!Shape(DXGI_FORMAT(h[32]),4,4).pitch||
                   h[33]!=3||h[34]||h[35]!=1||h[3]<4||h[4]<4||h[3]>4096||h[4]>4096||
                   h[7]!=FullChain(h[4],h[3]))continue;
                uint64_t expected=148;
                for(uint32_t l=0;l<h[7];l++){
                    auto a=std::max(1u,h[4]>>l),b=std::max(1u,h[3]>>l);
                    const auto shape=Shape(DXGI_FORMAT(h[32]),a,b);
                    expected+=uint64_t(shape.pitch)*shape.rows;
                }
                if(expected!=uint64_t(size.QuadPart)||bytes+expected>(512ull<<20))continue;
                bytes+=expected;g.files[key]=p;++count;++total;
            }
            LOGR("GAMMA HD mod=%s indexed=%u total=%u MiB=%.2f",id.c_str(),count,total,double(bytes)/1048576.);
        }
    }

