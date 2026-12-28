extern "C" void GammaStripTrace(const char* label, unsigned self,unsigned lr){
    LOGR("G3 strip %s src=%08x first=%08x second=%08x lr=%08x mark=%u",label,self,R32(self+116),R32(self+120),lr,unsigned(R8(self+4)));
}
extern "C" void GammaGuestDraw(unsigned id,unsigned data,unsigned material,unsigned kind,unsigned values,unsigned dev){
    const auto get=[](unsigned root, unsigned offset=0)->uint32_t{
        if (root<0x10000 || root>0xffffff00 || (root & 3) || !mem::IsCommitted(root+offset))return 0;
        return R32(root+offset);
    };
    auto dump=[&](unsigned addr) {
       char msg[16]; std::string r;
       for(unsigned k=0;k<12;k++) {
           snprintf(msg,sizeof(msg),"%08x.",get(addr,k*4)); r+=msg;
       }
       return r;
    };
    unsigned key=get(kind,id==42?196:184), arr=get(values,8),slot=arr+((key&1023)*16);
    auto h=get(data,8);
    if(id>100) {
      LOGR("G3 make %u data=%08x n=%u h=%08x target=%08x src=%08x chain=%08x flag=%u origin=%s src12=%s h12=%s",id,data,get(data,4),h,get(data),material,get(material,96),get(material,144),dump(material+96).c_str(),dump(material).c_str(),dump(h).c_str());
      return;
    }
    LOGR("G3 mat %u data=%08x n=%u h=%08x m=%08x k=%08x vals=%08x dev=%08x key=%08x slot=%08x obj=%08x desc=%08x h12=%s hNext=%s slot12=%s",
       id,data,get(data,4),h,material,kind,values,dev,key,slot,get(dev,0x3100),get(dev,0x484),dump(h).c_str(),dump(get(h,20)).c_str(),dump(slot).c_str());
}