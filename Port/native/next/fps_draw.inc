namespace gamma_cap {
void drawTrack(){
    auto state=view.load(std::memory_order_acquire);
    if(!state||!gamma_menu::Visible()||photo::Active()||gamma_awards::Active())return;
    const auto size=ImGui::GetIO().DisplaySize;
    if(size.x<8||size.y<8)return;
    const Canvas c(size.x,size.y,app::Widescreen());
    auto* l=ImGui::GetForegroundDrawList();
    const float k=c.h/720.f,a=c.x(left),b=c.x(right),y=c.y(state);
    int drag=preview.load(),fps=drag?drag:int(gamma_menu::Fps());
    float x=c.knob(fps);
    const bool focused=std::abs(state)>1||drag;
    const ImU32 accent=focused?IM_COL32(241,195,54,252):IM_COL32(130,155,158,228);
    l->AddRectFilled({a-2*k,y-2.5f*k},{b+2*k,y+2.5f*k},IM_COL32(0,0,0,205),k*2);
    l->AddRectFilled({a,y-1.6f*k},{b,y+1.6f*k},IM_COL32(65,75,80,251),k);
    if(x>a)l->AddRectFilled({a,y-1.6f*k},{x,y+1.6f*k},accent,k);
    for(int point:{30,60,120,165,200,240}){
        const auto d=c.knob(point);
        l->AddLine({d,y-3*k},{d,y+3*k},d<=x?accent:IM_COL32(106,122,122,230),k);
    }
    const float r=(focused?7.2f:5.5f)*k;
    l->AddQuadFilled({x,y-r},{x+r*.82f,y},{x,y+r},{x-r*.82f,y},accent);
    l->AddCircleFilled({x,y},2.f*k,IM_COL32(22,25,25,255));
    if(drag){
        char txt[24]{};std::snprintf(txt,sizeof(txt),"%d FPS",fps);
        float h=16*k;
        const ImVec2 s=ImGui::GetFont()->CalcTextSizeA(h,200*k,0.f,txt);
        l->AddRectFilled({x-s.x*.5f-9*k,y-35*k},{x+s.x*.5f+9*k,y-10*k},IM_COL32(14,17,18,253),4*k);
        l->AddText(ImGui::GetFont(),h,{x-s.x*.5f,y-31*k},IM_COL32(244,242,225,255),txt);
    }
}
}
