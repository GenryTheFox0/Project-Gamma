// CAPTION is shared across languages. Watch the original pause owner chain.
struct PauseMapState {
    OriginalPcOwnerWitness title{},bar{},page{};
    gamma_map::Page mode=gamma_map::Page::closed;
};
static thread_local PauseMapState pauseMap;
static void observeMap(uint8_t* mem,uint32_t text){
    auto read=[&](uint32_t a,uint8_t*p,size_t n){if(!readable(mem,a,n))return false;memcpy(p,mem+a,n);return true;};
    const auto id=ReadOriginalWidget(text,read);
    if(!id||id->symbol!=0x715C0E7Bu||id->definition!=kTextTemplate)return;
    const auto bar=ReadOriginalWidget(id->parent,read);if(!bar)return;
    const auto root=ReadOriginalWidget(bar->parent,read);if(!root)return;
    auto mode=gamma_map::Page::closed;
    if(bar->definition==0xB4FE3D09u&&root->definition==0xDAA01A0Cu)mode=gamma_map::Page::map;
    if(bar->definition==0x8410832Cu&&root->definition==0xF9043341u)mode=gamma_map::Page::status;
    const auto a=CaptureOriginalPcOwner(*id,read),b=CaptureOriginalPcOwner(*bar,read),c=CaptureOriginalPcOwner(*root,read);
    if(!a||!b||!c)return;
    pauseMap={*a,*b,*c,mode};
    if(gamma_map::qa())LOGR("Map owner=%08X state=%08X flags=%08X mode=%u",root->object,
         word(mem,c->resource+24),word(mem,root->object+16),unsigned(mode));
}
static void checkMap(uint8_t* mem){
    if(pauseMap.mode==gamma_map::Page::closed){
        if(gamma_map::active())gamma_map::select(gamma_map::Page::closed);
        return;
    }
    auto read=[&](uint32_t a,uint8_t*p,size_t n){if(!readable(mem,a,n))return false;memcpy(p,mem+a,n);return true;};
    if(!OriginalPcOwnerStillOwned(pauseMap.title,read)||!OriginalPcOwnerStillOwned(pauseMap.bar,read)||
       !OriginalPcOwnerStillOwned(pauseMap.page,read)){
        pauseMap={};gamma_map::select(gamma_map::Page::closed);return;
    }
    auto flags=WidgetWord(pauseMap.page.id.object,16,read).value_or(UINT32_MAX);
    const bool ready=!(flags&0x20000000u)&&ReadOriginalPcTextHidden(pauseMap.title.id.object,read)==false;
    gamma_map::select(ready?pauseMap.mode:gamma_map::Page::closed);
}
