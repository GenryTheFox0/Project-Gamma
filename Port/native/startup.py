from pathlib import Path
from gamma_edition import PROFILE
here=Path(__file__).parent
def boot_code(host,boot,one):
    expected=(here/PROFILE['pack']).read_text().strip()
    if len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected):raise RuntimeError('Invalid PC asset checksum')
    source=(here/'pcdata.inc').read_text(encoding='utf8').replace('GAMMA_PACKAGE_DIGEST',expected)
    # The installer owns the source format. Only deserialization of PC
    # resources belongs in the player; never link the import path into it.
    source=source[:source.index('struct Writer {')]+source[source.index('void setbe('):source.index('bool encode(')]+source[source.index('struct Reader {'):]
    boot=one(boot,'namespace kernel {',source+'\nnamespace kernel {')
    boot=boot[:boot.index('bool SameBytes(')]+boot[boot.index('}  // namespace\n\nconst xex::Image& LoadedImage()'):]
    boot=one(boot,'const xex::Image& LoadedImage() { return g_image; }','''const xex::Image& LoadedImage() { return g_image; }
bool LoadPcData(){
    gamma_data::mounted=gamma_data::load(g_image);
    return gamma_data::mounted;
}''')
    boot=boot[:boot.index('bool Boot(')]+'''bool BootWindows(const std::string& game_dir,const std::string& data_dir) {
    if(!gamma_data::mounted||!mem::Init())return false;
    g_base=mem::Base();
    const auto& img=g_image;
    const auto len=gamma_data::mappedLength;
    if(!len || img.base!=dispatch::ImageBase() || uint64_t(img.base)+len!=dispatch::ImageEnd() ||
        img.entry!=dispatch::EntryPoint())return false;
    mem::ReserveImage(img.base,len);
    if(!gamma_data::transfer(g_base))return false;
'''+boot[boot.index('    if (app::kGame.loaded)'):]
    boot=one(boot,'    if (!update.empty()) MountUpdate(package, data_dir);\n    g_updated = !update.empty();','    g_updated=false;')
    host=one(host,'extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler','''#include "paths.h"
#include "cpu/dispatch.h"
namespace kernel { bool LoadPcData(); bool BootWindows(const std::string&,const std::string&); }
extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler''')
    host=host[:host.index('    app::GameFiles game;')]+'''    if(!kernel::LoadPcData()||!dispatch::LoadBuiltin()){
        LOGE("PC data missing or invalid");
        if(!std::getenv("GAMMA_QA_MUTE")){
            bool en=std::getenv("GAMMA_ENGLISH")!=nullptr;
            MessageBoxW(nullptr,en?L"The game data is missing or damaged. Repair it with Project GAMMA Setup.":L"Данные игры не найдены или повреждены. Открой установщик Project GAMMA для восстановления.",app::kGame.short_title,MB_ICONERROR);
        }
        return 2;
    }
    LOGR("GAMMA Beta 4: native PC data, verified '''+PROFILE['label']+''' content");

'''+host[host.index('    app::HoldHandedFrame();'):]
    host=host.replace('LOGR("Relaunched: %s", IMAGE_XEX)','LOGR("GAMMA PC restarted")')
    return host,boot
