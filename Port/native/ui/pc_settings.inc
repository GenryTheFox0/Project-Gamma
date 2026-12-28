// The PC page is a view of EoR's own eight controls. The original owner
// continues to animate focus, process vertical navigation and draw the text.
#include "coop/locales.h"
#include "desktop_bindings.h"
#include "profiles.h"
namespace gu {
using photo::loc;

inline std::string uiText(const char* t) {
    // The title font uses a single byte atlas. Russian glyphs occupy the
    // high slots of the localised font only; the other atlases are Latin.
    wchar_t w[256]{};
    if(!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,t,-1,w,256))return "?";
    std::string result;
    for(wchar_t c:w){
        if(!c)break;
        if(c<128)result+=char(c);
        else if(c>=0x400&&c<0x500){
            static const unsigned char glyphs[256]={
#include "ru_codepage.inc"
            };
            const auto code=glyphs[c-0x400];
            result+=char(code?code:'?');
        }else if(c==0x2019||c==0x2018)result+='\'';
        else if(c==0x2014||c==0x2013)result+='-';
        else if(!ru()&&c>=161&&c<255)result+=char(c);
        else {
            const wchar_t* all=L"áàâäãåéèêëíìîïóòôöõúùûüçñÁÀÂÄÃÉÈÊËÍÌÎÏÓÒÔÖÕÚÙÛÜÇÑ";
            auto p=std::wcschr(all,c);
            result+=p?"aaaaaaeeeeiiiiooooouuuucnAAAAAEEEEIIIIOOOOOUUUUCN"[p-all]:'?';
        }
    }
    return result;
}
const char* native(const char* r,const char* en){
    if(photo::locale_id==1&&!ru())return en;
    return loc(r,en);
}
struct Settings {
 OriginalPcNativePageView page;
 uint32_t owner=0;
 int tab=0;
 bool capture_before=false,mouse_open=false;
 int notice=0,confirm=-1;
 int requestedRow=-1;
 int pendingStep=0;
 int lastFocus=-1;
 ULONGLONG until=0;
 static constexpr int tabs=4;
 void mouse(bool open){
    if(open==mouse_open)return;
    if(open){
        capture_before=gamma_pc::IsMouseLookActive();
        gamma_pc::SetMouseLookActive(false);
    }else{
        gamma_keys::stop();
        gamma_pc::SetMouseLookActive(capture_before);
    }
    gamma_mouse::enable(open);mouse_open=open;
 }
 void load(){owner=settingsOwner;tab=0;notice=0;confirm=-1;until=0;lastFocus=-1;requestedRow=-1;}
 void select(int delta){tab=(tab+tabs+delta)%tabs;notice=0;confirm=-1;gamma_keys::stop();}
 void drop(){page.Discard();mouse(false);settingsOwner=0;}
 void notify(int id){notice=id;until=GetTickCount64()+2350;}
 std::string footer(){
    if(gamma_keys::waiting>=0)return uiText(native("Нажмите клавишу или Esc","Press a key or Esc"));
    if(confirm>=0)return uiText(native("Подтвердите нажатием Enter","Press Enter to confirm"));
    if(notice&&GetTickCount64()<until){
      switch(notice){
        case 1:return uiText(native("Не удалось сохранить","Could not save"));
        case 2:return uiText(native("Клавиша занята","Key unavailable"));
        case 3:return uiText(native("Нет предыдущей копии","No previous save"));
        case 4:return uiText(native("Нет свободного профиля","No empty profile"));
        case 5:return uiText(native("Копия создана. Перезапустите игру","Copy created. Restart the game"));
        case 6:return uiText(native("Перезапустите игру","Restart to apply"));
      }
    }
    const char* text=tab==0?native("Графика и звук","Graphics and audio"):tab==1?native("Игра и профиль","Game and profile"):
                     tab==2?native("Управление","Controls"):native("Действия","Actions");
    return uiText(text)+"     "+std::to_string(tab+1)+" / 4    >";
 }
 int focus(Guest& g,auto& ui,uint32_t selector){
    if(!g.hidden(selector).value_or(true))return 7;
    int i=0;
    for(auto label:{"InvXLookTxt","InvYLookTxt","VibrationTxt","SFXVolTxt","MusicVolTxt","DialogVolTxt","SubtitlesTxt"}){
       auto group=ui.Find(settingsOwner,WidgetSymbol(i<3?"gameOptions":"audioOptions"));
       auto item=group?ui.Find(group->object,WidgetSymbol(label)):std::nullopt;
       auto focus=item?ui.Find(item->object,kSelectorChild):std::nullopt;
       if(focus && !g.hidden(focus->object).value_or(true))return i;
       ++i;
    }
    return -1;
 }
 void act(int row,int dir,bool accept){
    if(row<0||row>7)return;
    notice=0;
    if(row==7){select(dir);return;}
    if(tab>=2){
        gamma_pc::ClearKeys();gamma_keys::begin((tab-2)*7+row);
        return;
    }
    // Resolution and filtering change at the next frame boundary.
    static constexpr int items[2][7]={{3,2,4,5,6,8,7},{0,1,9,10,-1,-2,-3}};
    const int key=items[tab][row];
    if(key>=0){
        if(!gamma_menu::Step(key,dir))notify(1);
        else if((key==0&&photo::locale_id==1&&!ru())||((key==1||key==10)&&gamma_menu::Restart())||
                (key==3&&app::Widescreen()!=(gamma_menu::Height()!=600u&&gamma_menu::Height()!=768u)))notify(6);
    }else if(key==-3){select(1);return;}
    else if(accept){
        if(key==-1&&!gamma_profiles::CanRecover(gamma_profiles::active)){notify(3);return;}
        if(confirm!=row){confirm=row;return;}
        if(key==-1){
            auto dest=gamma_profiles::Recover(gamma_profiles::active);
            if(!dest)notify(4);
            else if(!gamma_menu::SelectProfile(dest))notify(1);
            else notify(5);
        }else if(!gamma_menu::RestoreKeys())notify(1);
    }
    confirm=-1;
 }
 PcMenuVisual frame(int selected){
    PcMenuVisual f;f.count=7;
    const auto v=gamma_menu::Read();
    auto row=[&](int i,const char* en,const char* r,std::string val){
        std::string label=uiText(native(r,en));
        f.labels[i]=label;f.values[i]=val;
        constexpr int advance[256]={
#include "widths.inc"
        };
        int width=0;for(unsigned char ch:label)width+=advance[ch];
        // EoR enlarges the selected text by 25%. Typed integer controls
        // use the label as a single string; keep their columns aligned.
        int gap=std::clamp(((i==selected?624:778)-width+advance[32]/2)/std::max(1,advance[32]),2,91);
        f.rows[i]=label+std::string(gap,' ')+val;
    };
    if(tab==0){
        const char* mode[]={"1280 x 720","1920 x 1080","2560 x 1440","960 x 540","854 x 480","640 x 360","800 x 600","1024 x 768"};
        row(0,"Resolution","Разрешение",mode[std::clamp(v[3],0,7)]);
        row(1,"Display","Режим экрана",uiText(v[2]?native("Во весь экран","Fullscreen"):native("Оконный","Windowed")));
        row(2,"Frame rate","Частота кадров",std::to_string(v[4])+" FPS");
        row(3,"Vertical sync","Верт. синхронизация",uiText(v[5]?native("Вкл.","On"):native("Выкл.","Off")));
        row(4,"Texture filtering","Фильтрация текстур",v[6]?std::string(v[6]==2?"16x":"4x"):uiText(native("Выкл.","Off")));
        row(5,"Game volume","Громкость игры",std::to_string(v[8])+"%");
        row(6,"Mouse sensitivity","Чувствительность мыши",std::to_string(v[7])+"%");
    }else if(tab==1){
        const char* language[]={"English",ru()?"Русский":"Russian","Español","Português","Français"};
        row(0,"Interface","Интерфейс ПК",uiText(language[v[0]]));
        row(1,"Game language","Язык игры",uiText(language[v[1]==2?4:v[1]]));
        row(2,"Speakers","Звук",uiText(v[9]==0?native("Авто","Auto"):v[9]==1?native("Стерео","Stereo"):v[9]==2?"5.1":native("Моно","Mono")));
        int status=gamma_profiles::Status(v[10]);
        row(3,"Profile","Профиль",std::to_string(v[10])+"  "+uiText(status<0?native("Ошибка","Error"):v[10]==gamma_profiles::active?native("Активен","Active"):status?native("Есть сохранение","Saved"):native("Пусто","Empty")));
        row(4,"Recover save","Восстановить прогресс",uiText(gamma_profiles::CanRecover(gamma_profiles::active)?native("В новый профиль","New profile"):"-"));
        row(5,"Reset controls","Сбросить клавиши",uiText(native("По умолчанию","Default")));
        row(6,"PC controls","Клавиши"," >");
    }else{
        static constexpr const char* captions[][2]={
            {"Forward","Вперёд"},{"Backward","Назад"},{"Move left","Влево"},{"Move right","Вправо"},
            {"Jump","Прыжок"},{"Attack","Удар"},{"Grab","Схватить"},{"Heavy attack","Сильный удар"},
            {"Action","Действие"},{"Left trigger","Левый триггер"},{"Right trigger","Правый триггер"},
            {"Previous tab","Пред. вкладка"},{"Next tab","След. вкладка"},{"Focus","Прицеливание"}};
        for(int i=0;i<7;++i){
            const int j=(tab-2)*7+i;
            auto key=gamma_keys::get(j);
            auto text=gamma_keys::label(key);
            if(key==VK_LBUTTON)text=uiText(native("ЛКМ","LMB"));
            if(key==VK_RBUTTON)text=uiText(native("ПКМ","RMB"));
            if(key==VK_SPACE)text=uiText(native("Пробел","Space"));
            if(gamma_keys::waiting==j)text="...";
            row(i,captions[j][0],captions[j][1],text);
        }
    }
    return f;
 }
};
thread_local Settings preferences;
}
