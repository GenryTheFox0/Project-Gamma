// Standalone regression test; its only inputs are two test-generated saves.
#define NOMINMAX
#include "profiles.h"
#include "paths.h"
#include "xam/hulk_6534_save_slot.h"
#include "desktop_bindings.h"
#include "win_actions.h"
#include <cassert>
#include <cstdio>
namespace fs=std::filesystem;
namespace app {fs::path ExeDir(){return fs::current_path();}}
namespace s=hulk::xex6534::save_slot;
int main(int argc,char**argv){
    if(argc!=3||fs::current_path().parent_path().filename()!=L"QA"||
       !fs::current_path().filename().wstring().starts_with(L"ProfilesTest-"))return 1;
    using namespace gamma_profiles;
    assert(Begin()&&active==1&&Status(1)==0);
    auto root=saves(1);
    fs::create_directory(root/"HULK.SAV");
    fs::copy_file(argv[1],s::Payload(root));
    auto a=s::Inspect(root);assert(a.progress);
    Backup();
    fs::copy_file(argv[2],s::Payload(root),fs::copy_options::overwrite_existing);
    auto b=s::Inspect(root);assert(b.progress&&a.progress!=b.progress);
    Backup();assert(CanRecover(1));
    int copy=Recover(1);
    assert(copy==2&&Status(2)==1&&s::Inspect(saves(2)).progress==a.progress);
    assert(s::Inspect(root).progress==b.progress);
    std::ofstream(s::Payload(root),std::ios::binary|std::ios::trunc).write("test",4);
    assert(Status(1)<0&&CanRecover(1));
    int three=Recover(1);
    assert(three==3&&s::Inspect(saves(3)).progress==b.progress);
    assert(fs::file_size(s::Payload(root))==4);
    assert(s::Inspect(saves(2)).progress==a.progress);
    gamma_pc::DesktopKeys keyboard;
    keyboard.window(WM_KEYDOWN,'W',1);keyboard.window(WM_KEYUP,'W',1);
    assert(keyboard.down('W',true)&&!keyboard.down('W',true));
    keyboard.window(WM_KEYDOWN,'A',1);keyboard.window(WM_KILLFOCUS,0,0);
    assert(!keyboard.down('A',true));
    gamma_keys::begin(4);
    assert(gamma_keys::capture(WM_KEYDOWN,'G',1)&&gamma_keys::received=='G');
    gamma_keys::stop();
    auto file=gamma_paths::profile();
    gamma_keys::load(file.c_str());
    assert(gamma_keys::get(0)=='W'&&gamma_keys::get(5)==VK_LBUTTON);
    WritePrivateProfileStringW(L"Controls",L"MoveForward",L"71",file.c_str());
    gamma_keys::load(file.c_str());assert(gamma_keys::get(0)=='G');
    WritePrivateProfileStringW(L"Controls",L"MoveForward",L"65",file.c_str());
    gamma_keys::load(file.c_str());assert(gamma_keys::get(0)=='W');
    puts("Empty profile, two generations, two non-destructive restores, damaged save isolation, keyboard and rebinding passed.");
}
