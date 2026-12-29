"""City distances for the PC candidate. Apply after data_pc, before native_entries.

Only overlays created by put() are changed. Archive transformations are scoped
to successful asset reads. Existing UI source, archives and saves are untouched.
"""
import hashlib


def settings(unit,common,one):
    # Keep Read's original eleven-element ABI for the other user interfaces.
    init='    {L"Profile",1,1,gamma_profiles::count,"Профиль","Profile"}'
    unit=one(unit,init,init+''',
    {L"CityFarPlane",3000,2000,6000,"Дальность обзора","View distance"},
    {L"CityZoneBuffer",100,50,300,"Подгрузка районов","Zone buffer"},
    {L"CityBlockLOD",150,100,250,"Детали кварталов","Block detail"},
    {L"CityRoofLOD",150,100,250,"Детали крыш","Rooftop detail"},
    {L"CityFogDistance",120,100,160,"Дальность тумана","Fog distance"}''')
    unit=one(unit,'    row[4]=(row[4]==60?60:30);','''    for(int j=0;j<5;++j){
        auto& current=row[gamma_city::firstKey+j];
        if((current-gamma_city::original[j])%gamma_city::steps[j])current=gamma_city::desktop[j];
    }
    if(std::getenv("GAMMA_QA_MUTE")){
        const auto* stock=std::getenv("GAMMA_QA_CITY_STOCK");
        if(stock&&!std::strcmp(stock,"1"))
            std::copy(gamma_city::original.begin(),gamma_city::original.end(),row.begin()+gamma_city::firstKey);
    }
    row[4]=(row[4]==60?60:30);''')
    unit=one(unit,'    photo::locale_id=v[0];','''    gamma_city::fog.store(v[15],std::memory_order_relaxed);
    photo::locale_id=v[0];''')
    unit=one(unit,'    if(i==3){','''    if(i>=gamma_city::firstKey)v=val[i]+dir*gamma_city::steps[i-gamma_city::firstKey];
    if(i==3){''')
    unit=one(unit,'    val=session=read();','''    val=session=read();
    static_assert(N==gamma_city::firstKey+5);
    std::copy_n(val.begin()+gamma_city::firstKey,5,gamma_city::loaded.begin());
    gamma_city::diagnostics=std::getenv("GAMMA_QA_MUTE")!=nullptr;''')
    unit=one(unit,'std::array<int,11> Read(){std::lock_guard g(mutex);return val;}',
              '''std::array<int,11> Read(){
    std::lock_guard g(mutex);
    std::array<int,11> out{};
    std::copy_n(val.begin(),out.size(),out.begin());
    return out;
}''')
    return common+'\n#include <cstring>\n#include <cstdlib>\n'+unit+'''
namespace gamma_city {
Options selected(){
    std::lock_guard guard(gamma_menu::mutex);
    Options out;
    std::copy_n(gamma_menu::val.begin()+firstKey,out.size(),out.begin());
    return out;
}
bool pending(){
    auto current=selected();
    return !std::equal(current.begin(),current.begin()+4,loaded.begin());
}
bool restore(bool stock){
    std::lock_guard guard(gamma_menu::mutex);
    const auto old=gamma_menu::val;
    const auto& preset=stock?original:desktop;
    std::copy(preset.begin(),preset.end(),gamma_menu::val.begin()+firstKey);
    return gamma_menu::commit(old,gamma_menu::bindings);
}
}
'''


def menu(here,unit,common,source,one):
    if '#include "pc.inl"' in unit:
        unit=one(unit,'#include "pc.inl"',source(here/'ui/pc.inl'))
    page=source(here/'ui/pc_settings.inc')
    page=one(page,'static constexpr int tabs=4;','static constexpr int tabs=5;')
    page=one(page,'tab==2?native("Управление","Controls"):native("Действия","Actions");',
             '''tab==2?native("Управление","Controls"):tab==3?native("Действия","Actions"):
                     gamma_city::pending()?native("Город после перезапуска","City after restart"):native("Город","City");''')
    page=one(page,'+" / 4    >";','+" / 5    >";')
    anchor='    if(tab>=2){'
    page=one(page,anchor,'''    if(tab==4){
        confirm=-1;
        if(row>=5&&!accept)return;
        const bool ok=row<5?gamma_menu::Step(gamma_city::firstKey+row,dir):gamma_city::restore(row==6);
        if(!ok)notify(1);
        else if(row!=4&&gamma_city::pending())notify(6);
        return;
    }
'''+anchor)
    anchor='    if(tab==0){'
    page=one(page,anchor,'''    if(tab==4){
        const auto city=gamma_city::selected();
        row(0,"View distance","Дальность обзора",std::to_string(city[0]));
        row(1,"Zone buffer","Подгрузка районов",std::to_string(city[1]));
        row(2,"Block detail","Детали кварталов",std::to_string(city[2])+"%");
        row(3,"Rooftop detail","Детали крыш",std::to_string(city[3])+"%");
        row(4,"Fog distance","Дальность тумана",std::to_string(city[4])+"%");
        row(5,"PC preset","Настройки для ПК",uiText(city==gamma_city::desktop?native("Выбрано","Selected"):native("Применить","Apply")));
        row(6,"Original values","Исходные значения",uiText(city==gamma_city::original?native("Выбрано","Selected"):native("Вернуть","Restore")));
        return f;
    }
'''+anchor)
    return common+'\n'+one(unit,'#include "pc_settings.inc"',page)


def archives(unit,common,archive,one):
    anchor='namespace fs = std::filesystem;'
    unit=one(unit,anchor,common+'\n'+archive+'\n'+anchor)
    anchor='    gamma_files::View view;'
    unit=one(unit,anchor,anchor+'\n    std::unique_ptr<gamma_city::Archive> city;')
    anchor='    f->fp = fp;'
    start=unit.index(anchor)
    pos=unit.index('    f->stage = std::move(stage);',start)
    unit=unit[:pos]+'''    if(asset)f->city=gamma_city::prepare(f->xbox,f->view,fp);
'''+unit[pos:]
    anchor='        size_t done = Move(*f, write, pos + n, at, chunk);'
    unit=one(unit,anchor,anchor+'''
        if(f->city && !write && done && done<=chunk)
            f->city->apply(pos+n,HostPtr(at),done);''')
    return unit


def pin(unit,anchor,digest):
    p=unit.index(anchor)
    method=unit[p:unit.index('\n}',p)+2]
    if hashlib.sha256(method.encode()).hexdigest()!=digest:
        raise ValueError('Unrecognized city call ABI '+anchor)


def render_unit(unit,i,one):
    site,pc,offset={7:(0,0x8229A5F8,80),11:(1,0x82305B7C,96),14:(2,0x823539E8,80)}[i]
    call=f'''// {pc-4:08X} addi r3, r1, {offset}
	r3 = r1 + {offset}ull;
	// {pc:08X} bl 0x825E7668
	lr = 0x{pc+4:08X}ull;
	ctx.r[3] = r3; ctx.lr = lr; __imp__sub_825E7668(ctx, base); PPC_RELOAD_825E7668;'''
    unit=one(unit,call,call+f'\n    gamma_city::atmosphere(base,uint32_t(r1),{site});')
    if i==7:
        pin(unit,'local_sub_825B9FE8(PPCContext& __restrict ctx, uint8_t* base) {',
            'd8c420eb0e2de52a1ffc6476c0e90abdde7e9554e2256d286ec3c574778fde67')
        p=unit.index('// 8229DEF0 addis')
        q=unit.index('// 8229DF0C lbz',p)
        for marker in ('8229DEF4 addis r4, r0, -7015','8229DEF8 addi r5, r1, 80','8229DEFC ori r4, r4, 0xED46',
                       '8229DF00 lfs f0, 10948(r11)','8229DF04 stfs f0, 80(r1)',
                       '8229DF08 bl 0x825B9FE8','local_sub_825B9FE8(ctx, base); PPC_RELOAD_825B9FE8;'):
            if unit[p:q].count(marker)!=1:raise ValueError('Unexpected city block getter '+marker)
        unit=unit[:q]+'''gamma_city::missingBlock(base+uint32_t(r1)+80,uint32_t(ctx.r[3]));
    '''+unit[q:]
    anchor='#include "ppc_recomp_shared.h"'
    return one(unit,anchor,anchor+'''
namespace gamma_city {
void atmosphere(uint8_t*,uint32_t,unsigned);
void missingBlock(uint8_t*,uint32_t);
}''')


def dataset_unit(unit,one):
    pin(unit,'PPC_FUNC(__imp__sub_826A4F70) {',
        '820480d554a84f7fb4cd1bfb1024bcdc4175d98cd0de94dff387f8a305ca985c')
    pin(unit,'PPC_FUNC(__imp__sub_826AECB0) {',
        '94d4ab105027c2a7d135ad6349ec48ee838b735773dc760401a4c3a4fff99aac')
    anchor='#include "ppc_recomp_shared.h"'
    unit=one(unit,anchor,anchor+'''
namespace gamma_city { void onDecoded(uint8_t*,uint32_t,uint32_t,uint32_t,uint32_t); }''')
    # 826AEF0C returns zero only for a complete decode. The output count
    # stored at 826AEF24 is the actual byte count, not the buffer capacity.
    anchor='sub_826AECB0(ctx, base); PPC_RELOAD;'
    return one(unit,anchor,anchor+'''
    if(!uint32_t(r3))gamma_city::onDecoded(base,ppc_ld32(PPC_DISP(r30,12)),
        ppc_ld32(PPC_DISP(r1,80)),ppc_ld32(PPC_DISP(r1,84)),ppc_ld32(PPC_DISP(r30,16)));''')


def adapt(here,jobs,source,put,one):
    from next import distance_lod
    from gamma_workspace import build_root
    tree=build_root()/'source/xexrecomp_port/generated/game'
    def read(i):return source(jobs.get(f'ppc{i}',tree/f'ppc_recomp.{i}.cpp'))
    pin(read(38),'PPC_FUNC(__imp__sub_825E7668) {',
        'f7dbae11ad397365333d07d31f6aa2f082727e0e1f8f36d38b8e9f9ed4721174')
    common=source(here/'next/city_fix_options.inc')
    edits={
        '+settings':('city_fix_settings.cpp',settings(source(jobs['+settings']),common,one)),
        '+menu':('city_fix_menu.cpp',menu(here,source(jobs['+menu']),common,source,one)),
        'kernel/files':('city_fix_files.cpp',archives(source(jobs['kernel/files']),common,
            source(here/'next/city_fix_archive.inc'),one)+'\n'+distance_lod.implementation(here,source,one)+
            '\n'+source(here/'next/distance_dataset.inc')+
            '\n'+source(here/'next/city_fix_render.inc')),
        'ppc44':('city_fix_unit_44.cpp',distance_lod.observer(read(44),one,pin)),
        'ppc46':('city_fix_unit_46.cpp',dataset_unit(read(46),one))
    }
    for i in (7,11,14):
        body=render_unit(read(i),i,one)
        if i==14:body=distance_lod.visual(body,one,pin)
        edits[f'ppc{i}']=(f'city_fix_unit_{i}.cpp',body)
    for key,pair in edits.items():jobs[key]=put(*pair)
    print('PC city: RU/USA, five DATASETS blocks, three object records, 57 paired building models at 150%+, three fog vectors, PC tab 5',flush=True)
