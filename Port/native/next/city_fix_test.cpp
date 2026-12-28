// Standalone probe of the generated settings/menu, archive reader and
// temporary atmosphere records. There is no process or profile attachment.
#include <cassert>
#include <cstdio>
#include <filesystem>
#include <vector>
#include <array>
#include "city_fix_settings.cpp"
#include "pc_stream.hpp"
#include "eor_original_pc_page_view.h"
#undef LOGR
#define LOGR(...) ((void)0)
namespace gamma_pc {
std::wstring fixture;
const wchar_t* Profile(){return fixture.c_str();}
bool Sensitivity(int){return true;}
bool IsMouseLookActive(){return false;}
void SetMouseLookActive(bool){}
void ClearKeys(){}
}
namespace app {void ApplyDisplay(){}bool Widescreen(){return true;}}
namespace gamma_profiles {
int Status(int) noexcept {return 1;}
int Recover(int) noexcept {return 0;}
bool CanRecover(int) noexcept {return false;}
}
namespace gamma_awards {bool MuteInput() noexcept{return false;}}
namespace audio {void SetOutputMode(uint32_t){}}
namespace photo {bool Active(){return false;}}
namespace gu {
using namespace hulk::eor::ui;
bool ru(){return photo::locale_id==1;}
uint32_t settingsOwner=1;
}
// MENU_FRAGMENT
// ARCHIVE_FRAGMENT
// RENDER_FRAGMENT
using namespace gamma_city;
// DATASET_TEST_FRAGMENT
void pageTests(){
    // Exercise the exact same five-tab navigation and action code as the
    // generated menu, plus both original native text widget layouts.
    gamma_pc::fixture=std::filesystem::absolute(L"city-test-"+std::to_wstring(GetCurrentProcessId())+L".ini").wstring();
    assert(!std::filesystem::exists(gamma_pc::fixture));
    assert(WritePrivateProfileStringW(L"PC",L"TargetFPS",L"30",gamma_pc::Profile()));
    assert(WritePrivateProfileStringW(L"SomeMod",L"Keep",L"773",gamma_pc::Profile()));
    gamma_menu::Init();
    assert(selected()==desktop&&loaded==desktop&&fog.load()==120&&!pending());
    gu::Settings page;
    page.load();page.select(-1);assert(page.tab==4);
    for(int language:{0,1,2,3,4}){
        photo::locale_id=language;
        assert(page.footer().find("5 / 5")!=std::string::npos);
        for(int focus=0;focus<7;++focus){
            auto frame=page.frame(focus);assert(frame.count==7);
            assert(frame.values[0]=="3000"&&frame.values[1]=="100"&&frame.values[4]=="120%");
            for(unsigned i=0;i<7;++i){
                assert(!frame.labels[i].empty()&&!frame.values[i].empty());
                assert(frame.rows[i].find('?')==std::string::npos);
                for(bool separate:{false,true})
                    assert(hulk::eor::ui::PrepareNativePcRowText(frame.rows[i],frame.labels[i],frame.values[i],separate));
            }
        }
    }
    page.act(4,1,false);
    assert(selected()[4]==130&&fog.load()==130&&!pending()&&loaded[4]==120);
    page.act(2,1,false);
    assert(selected()[2]==175&&loaded[2]==150&&pending()&&page.notice==6);
    gamma_menu::Init();
    assert(selected()[2]==175&&loaded[2]==175&&loaded[4]==130&&!pending());
    page.act(6,1,false);assert(selected()[2]==175);
    page.act(6,1,true);assert(selected()==original&&pending()&&fog.load()==100);
    gamma_menu::Init();assert(loaded==original&&!pending());
    for(unsigned i=0;i<5;++i){
        page.act(i,-1,false);assert(selected()[i]==maximum[i]);
        page.act(i,1,false);assert(selected()[i]==original[i]);
    }
    page.act(5,1,true);assert(selected()==desktop&&pending()&&fog.load()==120);
    gamma_menu::Init();
    assert(loaded==desktop&&gamma_menu::Read()[4]==30);
    assert(GetPrivateProfileIntW(L"SomeMod",L"Keep",0,gamma_pc::Profile())==773);
    _putenv_s("GAMMA_QA_MUTE","1");_putenv_s("GAMMA_QA_CITY_STOCK","1");
    gamma_menu::Init();assert(loaded==original&&selected()==original&&fog.load()==100);
    _putenv_s("GAMMA_QA_MUTE","");_putenv_s("GAMMA_QA_CITY_STOCK","");
    gamma_menu::Init();assert(loaded==desktop&&selected()==desktop);
    page.act(7,1,true);assert(page.tab==0);
    page.select(-1);assert(page.tab==4&&gamma_keys::waiting<0);
    assert(DeleteFileW(gamma_pc::fixture.c_str()));
    std::puts("PASS Settings: five tabs, five UI locales, seven focus positions, both native label layouts, stock/PC restore, live fog and restart persistence");
}

void archive(const std::filesystem::path& file,bool quick,uint32_t offset,bool mapped){
    auto f=_wfopen(file.c_str(),L"rb");assert(f);
    gamma_files::View view;
    if(mapped)assert(view.open(f));
    assert(!_fseeki64(f,0,SEEK_END));
    size_t size=size_t(_ftelli64(f));assert(size>1000);
    std::vector<uint8_t> disk(size);
    std::rewind(f);assert(std::fread(disk.data(),1,size,f)==size);
    assert(!_fseeki64(f,179,SEEK_SET));
    const std::string path=quick?"game:\\data\\xenon\\QuIcKdAt.ArC":"game:\\data\\xenon\\OBJECTS.ARC";
    loaded=original;
    assert(!prepare(path,view,f));
    assert(_ftelli64(f)==179);
    loaded=desktop;
    assert(!prepare("game:\\data\\xenon\\WRONG.ARC",view,f));
    auto p=prepare(path,view,f);
    assert(_ftelli64(f)==179&&p&&p->count==(quick?2:3));
    std::vector<uint8_t> expected=disk;
    auto put=[&](uint32_t at,float oldValue,float next){
        assert(readBig(disk.data()+at)==oldValue);
        writeBig(expected.data()+at,next);
    };
    if(quick){
        put(offset+0x168,50.f,100.f);put(offset+0x1b4,2000.f,3000.f);
    }else{
        put(9437140+602,200.f,300.f);
        put(9097777+136,300.f,450.f);
        put(9655909+136,500.f,750.f);
        assert(readBig(disk.data()+21411907+0xdb4)==2000.f);
    }
    std::vector<uint8_t> data=disk;
    p->apply(0,data.data(),data.size());
    assert(expected==data);
    for(unsigned step:{4096u,32767u}){
        data=disk;
        for(size_t a=0;a<size;a+=step)
            p->apply(a,data.data()+a,std::min<size_t>(step,size-a));
        assert(expected==data);
    }
    for(unsigned i=0;i<p->count;++i){
        auto a=p->fields[i].offset;
        for(unsigned start=0;start<4;++start)for(unsigned end=start+1;end<=4;++end){
            std::array<uint8_t,10> tmp,before;
            std::memcpy(tmp.data(),disk.data()+a-3,10);before=tmp;
            p->apply(uint64_t(a)+start,tmp.data()+3+start,end-start);
            for(unsigned k=0;k<10;++k)
                assert(tmp[k]==(k>=3+start&&k<3+end?expected[a-3+k]:before[k]));
        }
        auto changed=p->fields[i].oldValue;changed[3]^=0x40;auto before=changed;
        p->apply(a,changed.data(),4);assert(changed==before);
        p->apply(UINT64_MAX,changed.data(),4);assert(changed==before);
    }
    // Reject a modified record even when all of the original field values
    // happen to be present in their former positions.
    if(quick){
        auto scratch=std::tmpfile();assert(scratch);
        disk[offset+7000]^=1;
        assert(std::fwrite(disk.data(),1,size,scratch)==size);
        gamma_files::View off;assert(!prepare(path,off,scratch));
        std::fclose(scratch);
    }
    std::fclose(f);
    std::printf("PASS Archive %s %s: %u fields, full, 4KiB, uneven and every 1..4 byte intersection\n",
                quick?(offset==1373088?"RU":"USA"):"objects",mapped?"mapped":"buffered",p->count);
}
void fogTests(){
    assert((witnesses.load()&7u)==7);
    std::array<uint8_t,2048> state{};
    uint8_t pair[8]{};
    writeBig(pair,0.f);writeBig(pair+4,2000.f);
    for(unsigned offset:{1712u,1920u}){
        writeBig(state.data()+offset,.1f);writeBig(state.data()+offset+4,.08f);
    }
    writeBig(state.data()+1740,1.25f);
    auto set=[&]{
        std::memcpy(state.data()+1728,pair,8);
        writeBig(state.data()+1736,1.f/2000.f);
    };
    set();auto before=state;
    for(int pct:{100,0,105,170,200})assert(!adjust(state.data(),pair,pct));
    assert(state==before);
    for(int i=1728;i<1740;++i){
        set();state[i]^=1;
        auto mismatch=state;
        assert(!adjust(state.data(),pair,120)&&state==mismatch);
    }
    for(int pct=110;pct<=160;pct+=10){
        set();assert(adjust(state.data(),pair,pct));
        float target=float(20*pct);
        assert(readBig(state.data()+1732)==target && readBig(state.data()+1736)==1.f/target);
        for(unsigned i=0;i<state.size();++i)
            if(i<1732||i>=1740)assert(state[i]==before[i]);
        assert(!adjust(state.data(),pair,pct)&&readBig(state.data()+1732)==target);
    }
    for(float end:{-1.f,120.f,1999.f,3000.f}){
        writeBig(pair+4,end);set();auto old=state;
        assert(!adjust(state.data(),pair,120)&&state==old);
    }
    writeBig(pair,50.f);missingBlock(pair,1);assert(readBig(pair)==50.f);
    missingBlock(pair,0);assert(readBig(pair)==75.f);
    missingBlock(pair,0);assert(readBig(pair)==75.f);
    std::puts("PASS Fog vector: 2000->2200..3200, correct inverse, color and Y scale preserved, missing LOD 50->75, alternate distances untouched");
}
int main(int argc,char** argv){
    if(argc==2&&std::strcmp(argv[1],"--comparison")==0){originalBuildings();return 0;}
    assert(argc==4||argc==5);
    pageTests();
    for(bool mapped:{false,true}){
        archive(argv[1],true,1373088,mapped);
        archive(argv[2],true,1372596,mapped);
        archive(argv[3],false,0,mapped);
    }
    fogTests();
    if(argc==5)datasetTests();
}
