"""C++ fragments that the DirectX 12, DirectX 11 and Vulkan adapters share."""

AWARD_MEMBERS = '''    static constexpr unsigned kAwardLimit=64;
    std::unordered_map<uint32_t,Texture> award_icons_;
    std::unordered_map<uint32_t,uintptr_t> award_views_;
    uintptr_t AwardIcon(uint32_t image);'''
# A GammaDDS file is read once. The loader stays marked as bad until its data is complete.
DDS_BEGIN = '''  std::vector<uint8_t> data;
  bool bad=false,logged=false;
  bool load(uint64_t& used){
    if(bad)return false;
    if(!data.empty())return true;
    bad=true;
'''
DDS_END = '''    std::vector<uint8_t> packed(static_cast<size_t>(total));
    if(!ReadFile(file.get(),packed.data(),DWORD(total),&got,nullptr)||got!=total)return false;
    data=std::move(packed);used+=total;bad=false;
    return true;
  }
};
'''


def texture_members(text, one):
    """Give a texture its GAMMA panel image and the renderer a cache for these images."""
    text = one(text, '    Texture* swap = nullptr;', '''    Texture* swap = nullptr;
    Texture* gamma_image = nullptr;
    bool gamma_prompt = false;
    bool GammaActive() const { return gamma_image && (!gamma_prompt || GammaUseKeys()); }''')
    textures = '    std::unordered_map<uint64_t, Texture> textures_;'
    return one(text, textures, textures + '\n    std::unordered_map<uint64_t, Texture> gamma_images_;')


def finish_capture(text, one):
    """Keep a composed swap image unless the full capture is requested."""
    return one(text, '        StartCapture();\n    }\n    ResizeSwap();', '''        StartCapture();
        if (cap_ && !std::getenv("GAMMA_CAPTURE_FULL")) FinishCapture(t);
    }
    ResizeSwap();''')


def replace_skin(target):
    """Upload the GammaDDS file that replaces a flat texture with the same source data."""
    return f'''    if (!gamma_skins_.items.empty() && !levels.empty() && t.dimension==xenos::Dimension::D2 && t.depth==1) {{
        const auto& l=levels.front();
        auto span=uint64_t(l.pitch_blocks)*l.rows_blocks*xenos::Info(t.format).bytes;
        gamma_skins_.replace(Guest(l.address),span,t.width,t.height,uint32_t(t.format),{target});
    }}'''


def preset_viewport(x, y, size):
    """Draw one of the seven preset previews in its own place on the photo panel."""
    return f'''
    if(preset_view_>=0){{
        auto a=photo::Layout(float(swap_w_),float(swap_h_));
        vp.{x}=a.left+std::round((22+51*preset_view_)*a.scale);
        vp.{y}=a.top+std::round(158*a.scale);
{size}    }}'''


def average_four(load):
    """Average the 2 x 2 host samples that hold one skyline texel."""
    return f'''int2 last=int2(w,h)-1;
        int2 lo=min(2*at,last),hi=min(lo+1,last);
        {load}=(img.Load(int3(lo,0))+img.Load(int3(hi.x,lo.y,0))+
           img.Load(int3(lo.x,hi.y,0))+img.Load(int3(hi,0)))*0.25;'''


def linear_gamma(truncate):
    """Undo the piecewise gamma curve of the console on all four components of ft."""
    return f'''        float4 u = saturate(ft) * 255.0;
        float4 a = step(64.0, u), b = step(96.0, u), d = step(192.0, u);
        float4 slope = 1.0 + a + 2.0*b + 4.0*d;
        float4 x = u * slope - (64.0*a + 192.0*b + 768.0*d);
        float4 linearColor = (x + {truncate}(x*slope*(1.0/1024.0))) * (1.0/1023.0);
'''


def render_awards(text, one):
    call = '    if (app::kGame.ui) app::kGame.ui(fps_);'
    return one(text, call, call + '''
    gamma_awards::Render([&](uint32_t image){return AwardIcon(image);});''')


def expand_format(name):
    return f'''static DXGI_FORMAT {name}(const xenos::TextureFetch& t) {{
    if(t.format==xenos::TexFormat::k_16_16_16_16_EXPAND && !std::getenv("GAMMA_QA_FIXED_EXPAND"))
        return DXGI_FORMAT_R16G16B16A16_FLOAT;
    return HostTextureFormat(t);
}}
'''


def pack_ramp(target):
    """Pack the three gamma channels of each step into one 10-bit dword."""
    return f'''        for(unsigned i=0;i<256;++i){{
            const auto code=[&](unsigned channel){{
                return (uint32_t(values[channel*256+i])*1023u+32767u)/65535u;
            }};
            {target}[i]=code(0)|(code(1)<<10)|(code(2)<<20);
        }}
'''


def stop_after(guard='*qa_time && ', log=''):
    """Close a muted test run after the number of seconds in GAMMA_QA_STOP."""
    return f'''    static const char* qa_time = std::getenv("GAMMA_QA_MUTE") ? std::getenv("GAMMA_QA_STOP") : nullptr;
    if(qa_time && {guard}std::atoi(qa_time)>0){{
        static const auto start=GetTickCount64();
        if(GetTickCount64()-start>1000ull*std::atoi(qa_time)){{
{log}            PostMessageW(static_cast<HWND>(app::Window()), WM_CLOSE, 0, 0);
            qa_time=nullptr;
        }}
    }}'''


def sample_cubic(text, one, sample='img.SampleLevel(ls, i.uv / size, 0)'):
    return one(text, '    float4 c = img.SampleLevel(ls, i.uv / size, 0);', f'''    float4 c;
    [branch] if(photoOptions.y>0.5)c=EotCubic(i.uv,size);
    else c={sample};''')


def keep_clean_frame(taken, ready, key='0'):
    """Remember the resolved scene before the title draws its HUD on it."""
    return f'''
        if({taken} && {ready} && dst.gamma_color &&
           ((w==1280 && h==720) || (!app::Widescreen() && w==640 && h==480)) &&
           r.rect.x1==0 && r.rect.y1==0 && r.rect.x2==int32_t(w) && r.rect.y2==int32_t(h)){{
            clean_frame_=presents_;clean_key_=ResolvedKey(r.dst_base,{key});
        }}'''


def show_clean_frame(ready, frame='clean_frame_==presents_'):
    return f'''
    if(photo::Active() && photo::Clean() && {frame}){{
        auto scene=resolved_.find(clean_key_);
        if(scene!=resolved_.end() && scene->second.{ready} && scene->second.gamma_frame==clean_frame_)
            resolved=scene;
    }}'''


def photo_presets(ready, view, last=''):
    """Draw the seven preset previews of the photo mode."""
    return f'''    if(photo::Visible() && resolved!=resolved_.end() && resolved->second.{ready}){{
        auto& view=resolved->second;
        for(int i=0;i<7;++i){{
            preset_view_=i;
            BlitToSwap({view},
                       uint32_t(std::ceil(view.width*view.scale)),uint32_t(std::ceil(view.height*view.scale)){last});
        }}
        preset_view_=-1;
    }}
'''


def hold_frames(active, frame, reset):
    """Keep presenting the current frame, with guest time and sound paused, while a panel is open."""
    return f'''    if({active} && !lost_.load()){{
        const HWND window=static_cast<HWND>(app::Window());
        audio::SetPaused(true);
        kernel::HoldGuestTime(true);
        while({active} && !lost_.load() && IsWindow(window)){{
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
            if(!{active} || !IsWindow(window))break;
            if(IsIconic(window))continue;
{frame}        }}
        kernel::HoldGuestTime(false);
        audio::SetPaused(false);
        if(lost_.load() || !IsWindow(window)){reset}
        fps_start_=std::chrono::steady_clock::now();fps_frames_=0;
    }}'''


def press_key(key):
    """Post a key press that is held once and released to the game window."""
    return f'''        HWND w=static_cast<HWND>(app::Window());
        PostMessageW(w,WM_KEYDOWN,{key},1);
        PostMessageW(w,WM_KEYDOWN,{key},(1ll<<30)|1);
        PostMessageW(w,WM_KEYUP,{key},(3ll<<30)|1);
'''


def hold_d3d12(active, reset):
    """DirectX 12 recycles the held frame by hand. The awards panel widens the condition of the photo mode."""
    return hold_frames(active, '''            ResizeSwap();
            ShowFrame(t);
            ++frame_;
            Frame& held=CurrentFrame();
            WaitFence(held.fence);
            held.alloc->Reset();
            held.garbage.clear();
            RecycleLanes();
            Recycle(held.texels);
            if(FAILED(L().cl->Reset(held.alloc.Get(),nullptr))){lost_=true;NoRenderer();break;}
            Begin();
''', reset)
