"""Incremental, isolated GAMMA host built from the existing title's Ninja plan."""
from pathlib import Path
import concurrent.futures as cf
import hashlib, json, os, subprocess as sp, sys

here = Path(__file__).resolve().parent
from gamma_workspace import arguments, build_root
import gamma_edition as edition
root = build_root()
build = root / 'build'
sdk = build / '_deps/hulk_xex_sdk-src/runtime'
base = here / 'base'
tmp = here / 'out'
tmp.mkdir(exist_ok=True)
os.environ['TEMP'] = os.environ['TMP'] = str(tmp)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def one(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'Expected exactly one instance of {old!r}, found {text.count(old)}')
    return text.replace(old, new)

def source(path):
    return Path(path).read_text(encoding='utf-8-sig')

def put(name, text):
    dst = tmp / name
    data = text.encode('utf-8')
    if not dst.exists() or dst.read_bytes() != data:
        dst.write_bytes(data)
    return dst

def overlays():
    d9 = source(base/'obj_cb/d3d9.cpp')
    d9 = one(d9, 'struct ShaderEntry {', '''struct MaterialRun {
    uint32_t start;
    std::vector<uint8_t> bytes;
};
struct ShaderEntry {
    std::vector<MaterialRun> literals;''')
    d9 = one(d9, 'bool ReadContainer(', source(here/'shader_literals.inc')+'\nbool ReadContainer(')
    d9 = one(d9, '    const auto code = ReadWords(uint32_t(code_at), code_bytes / 4);',
        '''    ReadMaterialLiterals(c, object_code ? object_code : c + virtual_size, vertex, virtual_size, physical_size, e);
    const auto code = ReadWords(uint32_t(code_at), code_bytes / 4);''')
    d9 = one(d9, 'if (sw == 1950 || sw == 2150 || sw == 2350 || sw == 2550 || sw == 2650 || sw == 2800) gpu::g_capture.store(true);', '''
                static const int interval = std::getenv("GAMMA_CAPTURE_EVERY") ? std::atoi(std::getenv("GAMMA_CAPTURE_EVERY")) : 0;
                static const int first = std::getenv("GAMMA_CAPTURE_FIRST") ? std::atoi(std::getenv("GAMMA_CAPTURE_FIRST")) : 1;
                if (interval > 0 && sw >= first && (sw - first) % interval == 0) gpu::g_capture.store(true);''')
    d9 = one(d9, '    LinkPair(*vs, ps, s.link);','''    t_material.ranges.clear();
    t_material.append(*vs);
    if (ps) t_material.append(*ps);
    LinkPair(*vs, ps, s.link);''')
    d9 = one(d9,'    CopyBanks(r.state, read, r);','''    CopyBanks(r.state, read, r);
    t_material.apply(r.bank_bytes.data());''')
    d9 = one(d9, '    ApplyLoads(loads, static_cast<uint8_t*>(HostPtr(dev + kDevConsts)));', '''    if (!t_material.ranges.empty() || !loads.empty()) {
        static std::array<uint8_t,kConstBytes> bound;
        std::memcpy(bound.data(), s.consts, bound.size());
        t_material.apply(bound.data());
        ApplyLoads(loads,bound.data());
        s.consts=bound.data();
    }''')
    d12 = source(base/'obj_cb/d3d12.cpp')
    d12 = one(d12, '        StartCapture();\n    }\n    ResizeSwap();', '''        StartCapture();
        if (cap_ && !std::getenv("GAMMA_CAPTURE_FULL")) FinishCapture(t);
    }
    ResizeSwap();''')
    d12 = one(d12, '    void ShowFrame(const xenos::TextureFetch& t);', '''    bool capture_swap_ = false;
    void ShowFrame(const xenos::TextureFetch& t);''')
    d12 = one(d12, '    RenderUi();\n    Transition(bb_[bi].Get(), bs, D3D12_RESOURCE_STATE_PRESENT);',
              '    RenderUi();\n'+source(here/'swap_readback.inc')+'\n    Transition(bb_[bi].Get(), bs, D3D12_RESOURCE_STATE_PRESENT);')
    d12 = one(d12,'    auto resolved = resolved_.find(ResolvedKey(front.base, 0));','''    capture_swap_ = true;
    auto resolved = resolved_.find(ResolvedKey(front.base, 0));''')
    d12 = one(d12,'        CapSave(r.res.Get(), r.state, r.format, 1, false, w, h, 1, "present");',
              '        if (std::getenv("GAMMA_CAPTURE_FULL")) CapSave(r.res.Get(), r.state, r.format, 1, false, w, h, 1, "raw_front");')
    d12 = one(d12,'    ShowFrame(t);','''    ShowFrame(t);
    static const char* qa_time = std::getenv("GAMMA_QA_MUTE") ? std::getenv("GAMMA_QA_STOP") : nullptr;
    if (qa_time && *qa_time && std::atoi(qa_time)>0) {
        static auto start=GetTickCount64();
        if (GetTickCount64() - start > 1000ull * std::atoi(qa_time)) {
            LOGR("G3 ending test via WM_CLOSE");
            PostMessageW(static_cast<HWND>(app::Window()), WM_CLOSE, 0, 0);
            qa_time = nullptr;
        }
    }''')
    files = '#include <atomic>\nstd::atomic<bool> gamma_qa_mission{false};\n'+source(base/'obj_cb/files.cpp')
    files = one(files, '        static std::atomic<uint32_t> s_usm_rd{0};','''        static std::atomic<uint32_t> s_usm_rd{0};
        if (f->xbox.find("5111A.USM") != std::string::npos) gamma_qa_mission=true;''')
    d12 = one(d12, 'namespace gpu {', '#include "gamma_textures.h"\nnamespace gpu {')
    d12 = one(d12, '    Texture* swap = nullptr;', '''    Texture* swap = nullptr;
    Texture* gamma_image = nullptr;
    bool gamma_prompt = false;
    bool GammaActive() const { return gamma_image && (!gamma_prompt || GammaUseKeys()); }''')
    d12 = one(d12, '    std::unordered_map<uint64_t, Texture> textures_;', '''    std::unordered_map<uint64_t, Texture> textures_;
    std::unordered_map<uint64_t, Texture> gamma_images_;''')
    d12 = one(d12,'    if (!texturedumper::Covers(t, tex.format)) return;',source(here/'ui/ui_bind.inc')+'\n    if (!texturedumper::Covers(t, tex.format)) return;')
    d12 = one(d12,'    if (tex && tex->swap) tex = tex->swap;', '''    if (tex && tex->GammaActive()) {
        tex = tex->gamma_image;
        v.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    } else if (tex && tex->swap) tex = tex->swap;''')
    d12 = one(d12,'            if (tex->swap) tex = tex->swap;', '''            if (tex->GammaActive()) tex=tex->gamma_image;
            else if (tex->swap) tex = tex->swap;''')
    files='#include <string>\nnamespace gamma_movie {void Open(const std::string&);}\n'+files
    files=one(files,'    f->stage = std::move(stage);\n    f->delete_on_close = r.options & kDeleteOnClose;','''    f->stage = std::move(stage);
    if(f->xbox.ends_with(".USM")&&!f->stage)gamma_movie::Open(host);
    f->delete_on_close = r.options & kDeleteOnClose;''')
    pad = one(source(here/'win_gamepad.cpp'),'    // GAMMA_QA_PULSES',source(here/'qa_controls.inc'))
    if os.getenv("GAMMA_TEST_FACTORY"):
        pad='#include <cstdio>\n'+one(pad,'            if(t<0) p.buttons=0;',source(here/'audit/factory_input.inc'))
    entry = '#include "pc_host.h"\n'+source(root/'source/xexrecomp_port/src/common/game_info.cpp')
    entry = one(entry, 'void PrepareLocalTestSaves() {', """void PrepareLocalTestSaves() {
    gamma_pc::Init();""")
    entry = one(entry, '    const wchar_t* isolated = _wgetenv(L"HULK_XEX_ISOLATE_SAVES");\n    if (!isolated || isolated[0] != L\'1\' || isolated[1] != L\'\\0\') return;', '    // The preview has its own local save namespace, also on interactive launches.')
    for field,name in [('window','Window'),('message','Message'),('pad','Pad')]:
        entry=one(entry,f'.{field} = nullptr,',f'.{field} = &gamma_pc::{name},')
    entry=entry.replace('L"The Incredible Hulk"','L"Project GAMMA Beta 4"').replace('"HulkXexNative"', '"GammaBeta4"')
    host=source(sdk/'app/main.cpp')
    host=one(host, '    io.IniFilename = nullptr;', '    io.IniFilename = nullptr;\n    io.ConfigFlags |= ImGuiConfigFlags_NoMouseCursorChange;')
    host=one(host, '            ShowWindow(hwnd, SW_SHOW);\n            SetForegroundWindow(hwnd);', """            if (!std::getenv("GAMMA_QA_MUTE")) {
                ShowWindow(hwnd, SW_SHOW);
                SetForegroundWindow(hwnd);
            }""")
    host=one(host,'        ShowWindow(app::g_hwnd, SW_SHOW);','        if (!std::getenv("GAMMA_QA_MUTE")) ShowWindow(app::g_hwnd, SW_SHOW);')
    net=source(sdk/'xam/net.cpp')
    net=one(net,'XAM_EXPORT(0x3, NetDll_socket) {',"""XAM_EXPORT(0x3, NetDll_socket) {
    // Solo campaign. Do not initialize a host socket for console LAN discovery.
    if (app::Get().join_ip.empty()) return Fail(WSAENETDOWN);""")
    entry = '#include "paths.h"\n'+entry.replace('app::ExeDir() / "UserData" / "SavedGames"','gamma_paths::saves()')
    entry = entry.replace('"GammaBeta4"', '"GAMMA"')
    gamedata=one(source(sdk/'app/game_files.cpp'), 'fs::path assets = FindFolder("assets");','fs::path assets = gamma_paths::title();')
    gamedata='#include "paths.h"\n'+gamedata
    files='#include "game_overlay.h"\n'+one(files, '    std::optional<fs::path> fallback;', '''    if (auto local=gamma_pc::asset(parts))return local;
    std::optional<fs::path> fallback;''')
    d12=one(d12,'#include "gamma_textures.h"', '#include "gamma_textures.h"\n#include "skins.h"')
    d12=one(d12,'    std::unordered_map<uint64_t, Texture> gamma_images_;','''    std::unordered_map<uint64_t, Texture> gamma_images_;
    gamma_pc::GammaSkins gamma_skins_;''')
    d12=one(d12,'    }\n}\n\n// one 2D subresource from host rows','''    }
    if (!gamma_skins_.items.empty() && !levels.empty() && t.dimension==xenos::Dimension::D2 && t.depth==1) {
        const auto& l=levels.front();
        auto span=uint64_t(l.pitch_blocks)*l.rows_blocks*xenos::Info(t.format).bytes;
        gamma_skins_.replace(Guest(l.address),span,t.width,t.height,uint32_t(t.format),
                           0,tex.levels-1,dev_.Get(),tex.res.Get(),*L().cl.Get());
    }
}

// one 2D subresource from host rows''')
    block = source(root/'source/xexrecomp_port/generated/game/ppc_recomp.51.cpp')
    block = 'extern "C" double GammaSubtitleScale(unsigned, double);\n' + block
    block = one(block, '// 8271D604 lfs f1, 324(r30)\n\tf1 = ppc_ldf32(PPC_DISP(r30, 324));',
                '// 8271D604 lfs f1, 324(r30)\n\tf1 = GammaSubtitleScale(uint32_t(r30), ppc_ldf32(PPC_DISP(r30, 324)));')
    movie_unit = source(root/'source/xexrecomp_port/generated/game/ppc_recomp.62.cpp')
    movie_unit = 'extern "C" bool GammaMovieFrame(unsigned char*,unsigned,unsigned,unsigned,unsigned,unsigned);\n' + movie_unit
    movie_unit = one(movie_unit, '__imp__sub_82852988(ctx, base); PPC_RELOAD_82852988;',
        '''if (!GammaMovieFrame(base,ppc_ld32(PPC_DISP(r1,84)),ppc_ld32(PPC_DISP(r1,88)),
                      ppc_ld32(PPC_DISP(r1,92)),uint32_t(r28),uint32_t(r27))) {
        __imp__sub_82852988(ctx, base); PPC_RELOAD_82852988;
    }''')
    cb = source(here/'title_hooks.cpp')
    d9=one(d9,'bool QueueAfterGpu(uint32_t cb,',source(here/'win_gpu.inc')+'\nbool QueueAfterGpu(uint32_t cb,')
    d9 = one(d9, 'extern "C" std::atomic<uint32_t> g_fl_in, g_fl_out, g_flcb_in, g_flcb_out, g_fl_last_cb, g_fl_last_sem;',
             'static const bool g_g3_qa = std::getenv("GAMMA_QA_MUTE")!=nullptr;')
    d9 = d9[:d9.index('                if (sw <= 10 || (sw % 60) == 0) {')]+"""
                if (g_g3_qa && (sw==1 || sw%60==0)) {
                    LOGR("G3 Swap#%u draws=%u clears=%u resolves=%u",sw,
                         g_dbg_draws.load(),g_dbg_clears.load(),g_dbg_resolves.load());
                }
"""+d9[d9.index('                Backend()->Present(front);'):]
    for counter in ['draws','clears','resolves']:
        d9=d9.replace(f'g_dbg_{counter}.fetch_add(',f'if (g_g3_qa) g_dbg_{counter}.fetch_add(')
    d9=d9.replace('LOGR("CBTRACE ', 'if (g_g3_qa) LOGR("CBTRACE ')
    d12=d12.replace('LOGR("CBTRACE ', 'if (std::getenv("GAMMA_TRACE_TEXTURES")) LOGR("CBTRACE ')
    files=files.replace('LOGR("CBTRACE ', 'if (std::getenv("GAMMA_TRACE_USM")) LOGR("CBTRACE ')
    client = source(base/'obj_cb/client.cpp')
    client = one(client, '    static float s_max_peak = 0.0f;', '''    static float s_max_peak = 0.0f;
    if (std::getenv("GAMMA_TRACE_PCM") && std::getenv("GAMMA_QA_MUTE")) {
        static FILE* raw=nullptr;
        static uint32_t wrote=0;
        if(!wrote && peak>1.25f) {
            LOGR("G3 PCM trace start packet %u lr=%08x first=%08x stack=%08x",c->packets,uint32_t(ctx.lr),samples,uint32_t(ctx.r[1]));
            raw=std::fopen("pcm.raw","wb");
        }
        if(raw && wrote<5000) {
            std::fwrite(HostPtr(samples),sizeof(Pcm),1,raw);
            if(++wrote==5000){std::fclose(raw);raw=nullptr;}
        }
    }''')
    if not os.getenv('GAMMA_TRACE_PCM'):
        client=client[:client.index('    if (std::getenv("GAMMA_TRACE_PCM")')]+client[client.index('    static unsigned s_over_logs = 0;'):]
    client=client.replace('LOGR("GAMMA Native16: PCM packet', 'if (std::getenv("GAMMA_QA_MUTE")) LOGR("GAMMA Native16: PCM packet')
    from vmx128 import correct
    movie_unit=correct(movie_unit,1)
    debug_extra={}
    for i,expected in [(63,1),(66,13)]:
        unit=source(root/f'source/xexrecomp_port/generated/game/ppc_recomp.{i}.cpp')
        debug_extra[f'ppc{i}']=put(f'ppc_recomp.{i}.cpp',correct(unit,expected))
    if os.getenv('GAMMA_TRACE_VMX'):
        from trace_audio import trace_unit
        for i in (66,67):
            unit=source(root/f'source/xexrecomp_port/generated/game/ppc_recomp.{i}.cpp')
            if i==66: unit=correct(unit,13)
            debug_extra[f'ppc{i}']=put(f'ppc_recomp.{i}.cpp',trace_unit(unit))
        client += """
extern "C" void GammaTraceQ15(unsigned pc, const int* words, unsigned type){
    if(type==2){LOGR("G3 UNPACK %08X",pc);return;}
    static std::atomic<unsigned> count{};
    auto n=count.fetch_add(1,std::memory_order_relaxed);
    if(n<15 || !(n%250000))LOGR("G3 OVER Q15 %08X %u %08x %08x %08x %08x",pc,n,words[0],words[1],words[2],words[3]);
}
"""
    shader=source(sdk/'gpu/shaders.cpp')
    shader='#include "gpu/compiler.h"\n#include "core/log.h"\n#include <cstdlib>\n'+shader
    shader=one(shader,'    return Translator(stage, code, dwords, opt, info, target).Translate();',source(here/'shader_fix.inc'))
    d12=one(d12,'    g_perf.shaders++;',source(here/'shader_record.inc')+'\n    g_perf.shaders++;')
    preload=one(source(here/'shader_boot.inc'),'#include "shader_list.inc"',source(here/'shader_list.inc'))
    d12=one(d12,'void D3D12Backend::Adopt(Shader& s, const std::string&) {',preload+'\nvoid D3D12Backend::Adopt(Shader& s, const std::string&) {')
    d12=one(d12,'    LoadPipelineCache();','    LoadPipelineCache();\n    GammaWarmShaders();')
    d12=one(d12,'struct Variant {','static void GammaWarmShaders();\nstruct Variant {')
    d12=one(d12,'    ShowFrame(t);','    ShowFrame(t);\n'+source(here/'frame_timing.inc'))
    d12=one(d12,'static void GammaWarmShaders();','static void GammaWarmShaders(std::function<void()>);')
    d12=one(d12,'    GammaWarmShaders();','')
    d12=one(d12,'    void LoadPipelineCache();','    void LoadPipelineCache();\n    void GammaWarmPipelines();')
    d12=one(d12,'    g_d3d12 = this;', '''    g_d3d12 = this;
    lock.unlock();
    GammaWarmShaders([this]{
        std::shared_lock use(g_d3d12_lock);
        if (g_d3d12==this)GammaWarmPipelines();
    });''')
    boot=one(source(here/'pipeline_boot.inc'),'#include "pipeline_list.inc"',source(here/'pipeline_list.inc'))
    d12=one(d12,'struct GammaVariantRecipe {',boot+'\nstruct GammaVariantRecipe {')
    d12=one(d12,'    b.pso = MakePipeline(b);\n    if (b.pso) StorePipeline(b.key, b.vs, b.ps, b.pso.Get());','''    const auto t0=GetTickCount64();
    b.pso = MakePipeline(b);
    if (b.pso) StorePipeline(b.key, b.vs, b.ps, b.pso.Get());
    if(std::getenv("GAMMA_QA_TIMES")) LOGR("G3 inline pipeline %016llx took %llu ms",key,GetTickCount64()-t0);''')
    from gamma_fx import alias_fx
    d12=alias_fx(d12,one)
    from material_filter import filters
    d12=filters(d12,one)
    from colour_space import colour_space
    d12,shader=colour_space(d12,shader,one)
    from display_ramp import display_ramp
    d12=display_ramp(d12,one)
    from pc_outputs import outputs
    d12,client,output=outputs(d12,client,source(sdk/'audio/xaudio2.cpp'),one)

    from photo_build import photos
    d12,host,entry=photos(d12,host,entry,one)
    debug_extra['+settings']=here/'coop/settings.cpp'
    debug_extra['+photo']=here/'coop/photo.cpp'
    if os.getenv('GAMMA_TEST_PHOTO'):
        debug_extra['+photo']=put('test_photo.cpp',one(source(here/'coop/photo.cpp'),'void Render(double){','void Render(double){\n'+source(here/'photo_test.inc')))
    debug_extra['+screenshot']=here/'coop/screenshot.cpp'
    from win_services import native_services
    output,client,pad,host=native_services(output,client,pad,host,one)
    from win_mixer import mixer
    output,client=mixer(output,client,one)
    debug_extra['audio/xaudio2']=put('xaudio2.cpp',output)
    from win_display import desktop
    host,d12=desktop(host,d12,one)
    from startup import boot_code
    host,boot=boot_code(host,source(sdk/'kernel/boot.cpp'),one)
    debug_extra['kernel/boot']=put('boot.cpp',boot)
    for svc in ('xam/achievements','xam/stats'):
        cpu=source(sdk/(svc+'.cpp'))
        cpu=one(cpu,'!image.Contains(r.va, r.size)','(r.va<image.base || uint64_t(r.va)+r.size>uint64_t(image.base)+0x14A0000u)')
        cpu=one(cpu,'const uint8_t* xdbf = image.Ptr(r.va);','const uint8_t* xdbf = kernel::g_base+r.va;')
        debug_extra[svc]=put(svc.split('/')[-1]+'.cpp',cpu)
    kern=source(sdk/'kernel/xboxkrnl.cpp')
    kern=one(kern,'uint32_t(img.memory.size())','uint32_t(img.memory.empty()?0x14A0000u:img.memory.size())')
    debug_extra['kernel/xboxkrnl']=put('xboxkrnl.cpp',kern)
    entry=one(entry,'    gamma_pc::Init();',"""    if(!gamma_profiles::Begin()){
        if(!std::getenv("GAMMA_QA_MUTE")&&!std::wcsstr(GetCommandLineW(),L"--prepare-pc-data")){
            bool ru=GetPrivateProfileIntW(L"PC",L"Russian",1,gamma_paths::profile().c_str())!=0;
            MessageBoxW(nullptr,ru?L"Не удалось открыть профиль. Закрой другие копии игры и проверь доступ к сохранениям. Прогресс сохранён в исходной папке.":L"Could not open your profile. Close other copies of the game and check the save folder. The original files have been preserved.",L"Project GAMMA",MB_ICONWARNING);
        }
        std::exit(EXIT_FAILURE);
    }
    gamma_pc::Init();""")
    entry='#include <windows.h>\n'+entry
    host=one(host,'    if (!kernel::Boot(game.xex, game.update, IMAGE_XEX, game.dir.string(), (app::ExeDir() / hdd).string())) {',"""    if(gamma_profiles::active!=1)hdd=L"hdd-profile-"+std::to_wstring(gamma_profiles::active);
    if (!kernel::BootWindows(gamma_paths::title().string(), (app::ExeDir() / hdd).string())) {""")
    entry=entry.replace('PrepareLocalTestSaves','PreparePcProfile')
    entry=entry[:entry.index('    .missing = ')]+"""    .missing = L"Run the Project GAMMA installer to prepare game data.",
    .images = {},
"""+entry[entry.index('    .options = '):]
    sysinfo=source(sdk/'app/system_info.cpp')
    sysinfo=one(sysinfo,'LOGR("%ls (%s), %s", kGame.title, IMAGE_XEX, date);','LOGR("%ls (Windows x64), %s", kGame.title, date);')
    # Keep the optional content reader. The offline installer is the only
    # program that opens an original title image; no patch loader is linked.
    pkg=source(sdk/'xex/package.cpp')
    assert pkg.count('bool ApplyUpdate(')==1
    debug_extra['xex/package']=put('package.cpp',pkg[:pkg.index('bool ApplyUpdate(')]+'\n} // namespace xex\n')
    debug_extra['app/system_info']=put('system_info.cpp',sysinfo)
    debug_extra['+profiles']=here/'profiles.cpp'
    save_file='#include "profiles.h"\n'+source(sdk/'xam/content.cpp')
    pos=save_file.index('    return Complete(overlapped, kErrorSuccess);',save_file.index('    if (!native_save::Publish('))
    save_file=save_file[:pos]+'    gamma_profiles::Backup();\n'+save_file[pos:]
    debug_extra['xam/content']=put('content.cpp',save_file)
    from beta4 import memory
    d12=memory(d12,one)
    from win_commands import desktop_queue
    d12,d9=desktop_queue(d12,d9,one)
    if os.getenv('GAMMA_TEST_ROUTE'):
        pad=one(pad,'// GAMMA_TEST_PATH',source(here/'route.inc'))
        pad=one(pad,'            if(t<0) p.buttons=0;', '            if (GammaQaPath(p,t)) {} else if(t<0) p.buttons=0;')
    if os.getenv('GAMMA_TEST_COLOURS'):
        from trace_colours import trace
        d12=trace(d12,one)
    from ribbon import protect
    if not os.getenv('GAMMA_QA_ORIGINAL_LIFETIME'):
        unit=source(root/'source/xexrecomp_port/generated/game/ppc_recomp.41.cpp')
        debug_extra['ppc41']=put('ppc_recomp.41.cpp',protect(unit,one,os.getenv('GAMMA_GUEST_MATERIALS')))
    if os.getenv("GAMMA_GUEST_MATERIALS"):
        d9=one(d9,'bool Snapshot(uint32_t dev,',source(here/'trace_materials.inc')+'\nbool Snapshot(uint32_t dev,')
        unit=source(root/'source/xexrecomp_port/generated/game/ppc_recomp.37.cpp')
        for where,a,b in [('825C5384',29,30),('825C580C',28,31),('825C612C',29,31),('825C673C',27,31)]:
            p=f'// {where} '
            unit=one(unit,p,f'GammaGuestDraw(0x{where[-4:]}, r{a},r{b},0,0,0);\n\t'+p)
        debug_extra['ppc37']=put('ppc_recomp.37.cpp','extern "C" void GammaGuestDraw(unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);\n'+unit)
        for i,where,context in [(42,'82652CB8','r27,r31,r30'),(44,'8266F258','r29,r30,r25')]:
            unit=source(root/f'source/xexrecomp_port/generated/game/ppc_recomp.{i}.cpp')
            anchor=f'// {where} bl 0x826762E8'
            unit=one(unit,anchor,f'GammaGuestDraw({i}, r28,{context},ppc_ld32(PPC_DISP(r3,0)));\n\t'+anchor)
            debug_extra[f'ppc{i}']=put(f'ppc_recomp.{i}.cpp','extern "C" void GammaGuestDraw(unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);\n'+unit)
    if os.getenv('GAMMA_BIND_DIAGNOSTIC'):
        hook=source(here/'trace_bind.inc')
        d9=one(d9,'bool Snapshot(uint32_t dev,',hook+'\nbool Snapshot(uint32_t dev,')
        d9=one(d9,'    CopyBanks(r.state, read, r);','    TraceBinding("snapshot",r.state,a,dev);\n    CopyBanks(r.state, read, r);')
        d9=one(d9,'    if (r.banks) PointBanks(r);','    if (r.banks) PointBanks(r);\n    if(r.banks && r.op==RecordedOp::Draw)TraceBinding("replay",r.state,r.draw,0);')
        d9=one(d9,'    a.streams = streams.data();','    TraceBinding("immediate",s,a,dev);\n    a.streams = streams.data();')
        early=hook[:hook.index('    if(dev){')]+hook[hook.index('    LOGR("G3 bind'):]
        d12=one(d12,'void D3D12Backend::Draw(const State& s, const DrawArgs& a) {',early+'\nvoid D3D12Backend::Draw(const State& s, const DrawArgs& a) {\n    TraceBinding("backend",s,a,0);')
    debug_extra['+media_sound']=here/'media_sound.cpp'
    from win_platform import platform
    platform(here,sdk,debug_extra,source,put,one)
    # Jobs publishing a private completion have waited on the D3D12
    # fence themselves. Keep the generation used by lane-local upload
    # caches without submitting an additional empty command buffer.
    q=source(sdk/'gpu/threaded.cpp')
    q='#include <cstdint>\nextern "C" bool GammaFenceCompleted(uint32_t*);\n'+q
    q=one(q,'[&] { return inner_->WaitForEventQuery(); }, [&] {','[&] { return GammaFenceCompleted(c.where)||inner_->WaitForEventQuery(); }, [&] {')
    debug_extra['gpu/threaded']=put('pc_queue.cpp',q)
    d9=one(d9,'bool QueueFrameReady(uint32_t address){','''extern "C" bool GammaFenceCompleted(uint32_t* word) {
        if(word!=&g_hulk_gpu_fence_barrier || g_hulk_gpu_fence_failed.load(std::memory_order_acquire))return false;
        if(g_g3_qa){
            static std::atomic_flag seen=ATOMIC_FLAG_INIT;
            if(!seen.test_and_set())LOGR("PC GPU: one completion per submission");
        }
        return true;
    }
    bool QueueFrameReady(uint32_t address){''')
    from win_memory import windows_allocations
    from win_native import title_services
    dispatch=title_services(here,root,debug_extra,source,one,put)
    from pc_devices import pc_driver,patch_units
    d12,dispatch=pc_driver(here,sdk,source,one,put,debug_extra,d12,dispatch)
    patch_units(root,debug_extra,source,put,one)
    from pc_files import desktop_files
    files=desktop_files(files,one)
    from win_title import desktop_title
    dispatch,net=desktop_title(here,debug_extra,source,one,put,dispatch,net)
    from pc_missing import add_services
    net=add_services(sdk,here,debug_extra,source,put,one,net)
    from online_pc import adapt as online_adapt
    from desktop_services import adapt as desktop_adapt
    from hardware_tiles import adapt as hardware_adapt
    net=online_adapt(net,one)
    # Loading a local save can ask for an address even in single player.
    # Do not probe a public route or create a polling thread in that case.
    net=one(net,'        g_local = g_instance ? htonl(0x7F000000u | uint32_t(g_instance)) : PrimaryAddress();',
        """        g_local = g_instance ? htonl(0x7F000000u | uint32_t(g_instance)) :
            (app::Get().join_ip.empty()?htonl(INADDR_LOOPBACK):PrimaryAddress());""")
    net=one(net,'        std::thread(Pump).detach();','')
    net=one(net,'    if (app::Get().join_ip.empty()) return Fail(WSAENETDOWN);\n    Init();',
            """    if (app::Get().join_ip.empty()) return Fail(WSAENETDOWN);
    Init();
    static std::once_flag pump;
    std::call_once(pump,[]{std::thread(Pump).detach();});""")
    net=one(net,'g_instance ? "loopback instance" : "LAN"', 'g_instance ? "loopback instance" : app::Get().join_ip.empty()?"offline":"LAN"')
    desktop_adapt(here,debug_extra,source,put,one)
    hardware_adapt(here,debug_extra,source,put,one)
    from award_store import adapt as awards_data
    awards_data(here,debug_extra,source,put,one)
    from award_events import adapt as award_events
    award_events(here,debug_extra,source,put,one)
    from awards_build import integrate
    d12=integrate(here,debug_extra,source,put,one,d12)
    from host_commands import adapt as host_commands
    d9=host_commands(here,debug_extra,source,put,one,d9)
    return {
        'gpu/shaders':put('shaders.cpp',shader),
        **debug_extra,
        'ppc62':put('ppc_recomp.62.cpp',movie_unit),
        'ppc51':put('ppc_recomp.51.cpp',block),
        'app/main':put('main.cpp',host), 'xam/net':put('net.cpp',net),
        'game_info':put('game_info.cpp',entry), '+menu':here/'ui/menu.cpp', '+pc_host':here/'ui/pc_host.cpp',
        'cpu/dispatch':put('dispatch.cpp',dispatch), 'kernel/memory':windows_allocations(here,base,source,one,put),
        'xdk/d3d9':put('d3d9.cpp', d9), 'gpu/d3d12':put('d3d12.cpp', d12),
        'kernel/files':put('files.cpp',files), 'xam/input':put('input.cpp',pad),
        '+movie':here/'movie.cpp', '+client':put('client.cpp',client), '+cb_probe':put('cb_probe.cpp',cb)
    }

def main():
    stage = edition.Stage(root, tmp) if edition.EUROPE else None
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    entries = {item['output'].split('/runtime/')[-1].removesuffix('.cpp.obj'):item for item in plan
               if 'HulkXexNative.dir/' in item['output'] and '/runtime/' in item['output']}
    for i in range(128):
        [entries[f'ppc{i}']] = [c for c in plan if c['output'].endswith(f'/generated/game/ppc_recomp.{i}.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
    [entries['ppc62']] = [c for c in plan if c['output'].endswith('/generated/game/ppc_recomp.62.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
    [entries['ppc51']] = [c for c in plan if c['output'].endswith('/generated/game/ppc_recomp.51.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
    [entries['game_info']] = [c for c in plan if c['output'].endswith('/src/common/game_info.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
    [link] = [item for item in plan if item['output'] == 'HulkXexNative.exe']
    jobs = overlays()
    from host_addresses import adapt as host_addresses
    host_addresses(here,jobs,source,put,one)
    if os.getenv("GAMMA_TEST_POINTER"):
        host=source(jobs["+pc_host"])
        host=one(host,"    if(test) return false;","""    if(test){
        return std::getenv("GAMMA_QA_POINTER") && !gamma_menu::MuteInput() &&
            gamma_front_pointer::post(static_cast<HWND>(ptr),msg,wp,lp);
    }""")
        jobs["+pc_host"]=put("pointer_case.cpp",host)
    if os.getenv("GAMMA_TEST_FRONT"):
        frontend=source(here/"ui/frontend_awards.inc")
        frontend=one(frontend,"    menu.logFocus(actual);","    menu.logFocus(actual);\n"+source(here/"audit/frontend_qa.inc"))
        route=one(source(here/"ui/pc.inl"),'#include "frontend_awards.inc"',frontend)
        jobs["+menu"]=put("test_frontend.cpp",one(source(here/"ui/menu.cpp"),'#include "pc.inl"',route))
    from mixer_pc import adapt as mix_adapt
    mix_adapt(here,jobs,source,put,one)
    from win_memory import native_blocks
    from pc_clock import host_clock
    host_clock(root,jobs,source,put,one)
    native_blocks(root,jobs,source,put)
    from desktop_sync import adapt as direct_sync
    direct_sync(here,root,jobs,source,put,one)
    from desktop_link import apply as link_host
    link_host(here,root,sdk,jobs,source,put,one)
    def compile_one(pair):
        name, file = pair
        entry = entries['app/main' if name in ('+photo','+screenshot','+settings','+awards') else 'cpu/dispatch' if name.startswith('+') else name]
        cc = arguments(entry['command'].split(' -MD -MT ')[0])
        if Path(cc[0]).name.lower() != 'clang++.exe': raise RuntimeError('Expected LLVM compiler')
        if not any(item.startswith('-march=') for item in cc): cc.append('-march=x86-64-v2')
        output = tmp / (name.replace('/','_').lstrip('+')+'.obj')
        if name in ('+menu','+settings','+pc_host','+awards','gpu/d3d12','game_info','+profiles','+client','gpu/d3d11','gpu/vulkan'): cc.append('-DNOMINMAX')
        if name in ('+movie','+media_sound'): cc+=['-I',str(build/'_deps/ffmpeg-src/include')]
        folders = [base, here, here/'ui', base/'ui', base/'mods']
        if stage:
            file = stage.source(file)
            folders = [stage.include(p) for p in folders]
        args = cc + [part for p in folders for part in ('-I', str(p))] + ['-I', str(sdk if name=='audio/xaudio2' else (sdk/name).parent),
                     '-c', str(file), '-o', str(output)]
        stamp = output.with_suffix('.sha256')
        key = hashlib.sha256((repr(args) + digest(file) + (digest(here.parent/'tools/europe_addresses.json') if stage else '') + (digest(here/'voice_ranges.hpp') if name=='audio/xma' else '') + (digest(here/'pc_stream.hpp') if name in ('kernel/files','+media_sound') else '') + (digest(here/'title_descriptor.hpp') if name.startswith(('kernel/','xam/')) else '') + (digest(here/'pc_locks.hpp') if name in ('+win_platform','+client') else '') + (digest(here/'media_tick.inc')+digest(here/'media_video.hpp') if name=='+movie' else '') + ''.join(digest(p) for d in (here,here/'coop',here/'ui') for p in sorted(d.glob('*.h')) if p.name!='image_symbols.h' and not name.startswith('ppc') and (p.name!='awards_strings.h' or name=='+awards')) + ''.join(digest(p) for d in ((here/'ui',base/'ui') if name in ('+menu','+pc_host','game_info','gpu/d3d12','kernel/files','app/game_files') else (base,))
                                        for p in sorted(d.glob('*')) if p.suffix in ('.h','.hpp','.inc','.inl') and d!=here)).encode()).hexdigest()
        if not output.exists() or not stamp.exists() or stamp.read_text() != key or '--clean' in sys.argv:
            print('CC',name,flush=True)
            sp.run(args, cwd=build, check=True)
            stamp.write_text(key)
        return name,output
    with cf.ThreadPoolExecutor(4) as pool:
        compiled = list(pool.map(compile_one, jobs.items()))
    args = arguments(link['command'].split(' && ')[1])
    # Original-image import and runtime code generation are not in the player.
    for key in ('app/game_files','app/game_code','xex/xex','xex/lzx'):
        args.remove(entries[key]['output'])
    for name,obj in compiled:
        if name.startswith('+'): args.insert(args.index('-o'),obj.as_posix())
        else: args[args.index(entries[name]['output'])] = obj.as_posix()
    for i,token in enumerate(args):
        if token.endswith(('.obj','.lib')) and not token.startswith(('-','/')):
            args[i] = (build/token).resolve(strict=True).as_posix()
        if token.startswith(('/implib:', '/pdb:')):
            args[i]=token.replace('HulkXexNative','GammaBeta4')
    for lib in ['avformat','avcodec','avutil','swscale']:
        args.insert(args.index('-o'),(build/'_deps/ffmpeg-src/lib'/(lib+'.lib')).as_posix())
    sp.run(['rc.exe','/nologo','/fo',str(tmp/'gamma.res'),str(here/'gamma.rc')],cwd=here,check=True)
    args.insert(args.index('-o'),(tmp/'gamma.res').as_posix())
    args.extend(['-Xlinker','/defaultlib:synchronization.lib','-Xlinker','/defaultlib:windowscodecs.lib','-Xlinker','/defaultlib:ole32.lib','-Xlinker','/defaultlib:bcrypt.lib','-Xlinker','/defaultlib:shell32.lib','-Xlinker','/pdbaltpath:GammaBeta4.pdb'])
    exe=tmp/'GammaBeta4.exe'
    args[args.index('-o')+1]=exe.as_posix()
    if os.getenv('GAMMA_SDK_MAP')=='1':args.extend(['-Xlinker','/MAP:Beta5.map'])
    put('link.rsp',sp.list2cmdline(args[1:]))
    sp.run([args[0],'@link.rsp'],cwd=tmp,check=True)
    print(exe, digest(exe),flush=True)
    put('build.json',json.dumps({'sha256':digest(exe),'compiled':{n:digest(p) for n,p in compiled}},indent=2))

if __name__ == '__main__': main()
