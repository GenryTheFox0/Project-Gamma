namespace gamma_screen {
// Zero is a borderless window on the current desktop. A projection change
// never changes the OS mode on its own. No persistent desktop modifications.
struct Size {unsigned w,h;};
constexpr Size sizes[]={{0,0},{1280,720},{1600,900},{1920,1080},{2048,1080},
                         {2560,1440},{3840,2160},{7680,4320},
                         {1280,800},{1440,900},{1680,1050},{1920,1200},{2560,1600},{2880,1800},{3200,2000},{3840,2400},
                         {2560,1080},{3440,1440},{3840,1600},{3840,1080},{5120,1440},{5120,2160},{7680,2160}};
static_assert(std::size(sizes)<=32);
inline constexpr int count=int(std::size(sizes));
inline std::atomic<int> selected{0};
inline std::atomic<unsigned> supported{1};
inline std::atomic<unsigned> rates[count]{};
inline int match(unsigned w,unsigned h)noexcept{
    for(int i=1;i<count;i++)if(sizes[i].w==w&&sizes[i].h==h)return i;
    return 0;
}
inline bool available(int m){return m>=0&&m<count&&(supported.load()&(1u<<m));}
inline int next(int from,int dir){
    int n=from;
    for(int i=0;i<=count;++i){
        n=(n+1+(dir<0?count:1))%(count+1)-1;
        if(n<0||available(n))return n;
    }
    return 0;
}
inline void refresh(const wchar_t* name){
    DEVMODEW mode{};
    unsigned local[count]{};
    unsigned ok=1;
    for(unsigned i=0;i<8192;++i){
        mode.dmSize=sizeof(mode);mode.dmDriverExtra=0;
        if(!EnumDisplaySettingsW(name,i,&mode))break;
        if(mode.dmBitsPerPel!=32 || (mode.dmDisplayFlags&DM_INTERLACED))continue;
        int j=match(mode.dmPelsWidth,mode.dmPelsHeight);
        if(!j)continue;
        ok|=1u<<j;
        if(mode.dmDisplayFrequency>1)local[j]=std::max<unsigned>(local[j],mode.dmDisplayFrequency);
    }
    for(int j=0;j<count;++j)rates[j].store(local[j]);
    supported.store(ok);
}
inline bool explicitMode(){
    const int m=selected.load();
    return m>0 && available(m);
}
inline bool apply(const wchar_t* device,int index){
    if(index<=0||!available(index))return false;
    DEVMODEW mode{};mode.dmSize=sizeof(mode);
    mode.dmPelsWidth=sizes[index].w;mode.dmPelsHeight=sizes[index].h;
    mode.dmFields=DM_PELSWIDTH|DM_PELSHEIGHT;
    if(const auto hz=rates[index].load()){mode.dmFields|=DM_DISPLAYFREQUENCY;mode.dmDisplayFrequency=hz;}
    if(ChangeDisplaySettingsExW(device,&mode,nullptr,CDS_TEST,nullptr)!=DISP_CHANGE_SUCCESSFUL)return false;
    return ChangeDisplaySettingsExW(device,&mode,nullptr,CDS_FULLSCREEN,nullptr)==DISP_CHANGE_SUCCESSFUL;
}
}
