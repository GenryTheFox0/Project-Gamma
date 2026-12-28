    tex.gamma_image = nullptr;
    tex.gamma_prompt = false;
    // UI images from GAMMA take the same D3D12 upload path as a texture pack.
    // Bind only exact content matches. Ordinary textures still use mod packs.
    if (!tex.guest_levels.empty() && t.dimension == xenos::Dimension::D2 && t.depth==1) {
        const auto& l=tex.guest_levels[0];
        auto span=uint64_t(l.pitch_blocks)*l.rows_blocks*xenos::Info(t.format).bytes;
        const auto* src=Guest(l.address);
        auto* icon=gamma_native::prompt(src,span,t.width,t.height);
        auto id=icon?icon->id:gamma_native::match(src,span,t.width,t.height,uint32_t(t.format));
        if(id) {
            uint64_t key=uint64_t(id)|(uint64_t(icon!=nullptr)<<32);
            auto [it,created]=gamma_images_.try_emplace(key);
            if (created) {
                gamma_native::Surface pic;
                if(icon) pic=icon->pic;
                else gamma_native::prepare(id,src,span,pic);
                if (pic.width && pic.height && pic.pixels.size()==size_t(pic.width)*pic.height*4) {
                    // The title samples its UI with inverted vertical coordinates.
                    const size_t row=size_t(pic.width)*4;
                    for(uint32_t y=0;y<pic.height/2;++y) {
                        auto* a=pic.pixels.data()+row*y;
                        auto* b=pic.pixels.data()+row*(pic.height-1-y);
                        std::swap_ranges(a,a+row,b);
                    }
                    texturedumper::Image img{DXGI_FORMAT_B8G8R8A8_UNORM,pic.width,pic.height,{}};
                    img.levels.push_back({std::move(pic.pixels),pic.width*4});
                    CreatePackTexture(it->second,img);
                    LOGR("G3 native %s %08x %ux%u",icon?"key":"art",id,pic.width,pic.height);
                }
            }
            if(it->second.res) {
                tex.gamma_image=&it->second;
                tex.gamma_prompt=icon!=nullptr;
                return;
            }
        }
    }
