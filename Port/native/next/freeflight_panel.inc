    const auto cam=gamma_camera::status();
    auto label=[](const char* en,const char* ru,const char* es,const char* pt,const char* fr){
        switch(locale_id.load()){case 1:return ru;case 2:return es;case 3:return pt;case 4:return fr;default:return en;}
    };
    constexpr float controlsWidth=448;
    const auto tx=W-controlsWidth,ty=0.f;
    auto fitText=[&](float u,float v,float size,ImU32 color,const char* str,float width,bool heavy=false){
        auto* ft=heavy&&bold?bold:ImGui::GetFont();
        float px=ft->CalcTextSizeA(size*s,10000,0,str).x/s;
        text(u,v,std::min(size,size*width/std::max(px,1.f)),color,str,0,heavy);
    };
    bool over=hover(tx,ty,controlsWidth,48);
    fill(tx,ty,controlsWidth,cam.fly?205.f:99.f,ink,9);
    fill(tx,ty,4,48,cam.linked?acid:muted,2);
    key(tx+18,ty+14,27,"F",over);
    const char* mode=cam.fly?label("Free camera","Свободная камера","Cámara libre","Câmera livre","Caméra libre")
                            :label("Colour","Цвет","Color","Cor","Couleur");
    fitText(tx+58,ty+10,23,cam.linked?acid:soft,mode,232,true);
    char stat[45]{};
    if(cam.linked)std::snprintf(stat,sizeof stat,"Y  %+.1f",double(cam.altitude));
    else std::snprintf(stat,sizeof stat,"%s",label("Waiting","Ожидание","En espera","Aguardando","En attente"));
    text(W-18,ty+14,17,muted,stat,2,true);
    line(tx+18,ty+48,W-18,ty+48,edge);
    if(over&&click)gamma_camera::switchPanel();
    if(cam.fly){
        auto help=[&](int i,const char* k,const char* desc){
            const auto v=ty+60.f+i*34.f;
            key(tx+18,v,108,k);
            fitText(tx+140,v-1,18,soft,desc,287);
        };
        help(0,"W A S D",label("Move","Полёт","Mover","Mover","Déplacement"));
        help(1,"Q / E",label("Down / up","Вниз / вверх","Bajar / subir","Descer / subir","Descendre / monter"));
        help(2,label("RMB","ПКМ","BDR","Botão dir.","Clic droit"),label("Look around or use arrows","Обзор или стрелки","Girar o usar flechas","Girar ou usar as setas","Orienter ou utiliser les flèches"));
        help(3,"Ctrl / Shift",label("Slow / fast","Медленно / быстро","Lento / rápido","Lento / rápido","Lent / rapide"));
    }else{
        fitText(tx+18,ty+64,18,soft,label("Press F to fly","Нажми F для полёта","Pulsa F para volar","Aperte F para voar","Appuyez sur F pour voler"),400);
    }
    const float rz=cam.fly?217.f:111.f;
    fill(W-245,rz,245,39,ink,7);
    char res[72]{};std::snprintf(res,sizeof(res),"%u × %u    /    PNG",unsigned(size.x),unsigned(size.y));
    fill(W-228,rz+13,4,14,acid,1);fill(W-220,rz+13,4,14,acid,1);
    text(W-16,rz+10,17,white,res,2,true);