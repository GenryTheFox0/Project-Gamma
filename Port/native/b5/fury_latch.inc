    if(tex.fury_key){
        const unsigned step=(gamma_fury::bit(tex.fury_key)&15u)&&(gamma_fury::loaded.load()&128u)
            ?gamma_fury::play.step:(gamma_fury::play.red?33u:0u);
        if(step!=tex.fury_step){
            tex.fury_step=step;
            if(!step)tex.swap=nullptr; // Green can be the original when the HD group is off.
            tex.pack_key=step==33?gamma_fury::alt(tex.fury_key):step?gamma_fury::phaseKey(step):tex.fury_key;
        }
    }
    if(tex.pack_key)LatchPackImage(tex);
    if(tex.fury_key && !tex.pack_key){
        const bool phases=(gamma_fury::bit(tex.fury_key)&15u)&&(gamma_fury::loaded.load()&128u);
        if(tex.fury_warm< (phases?33:1)){
            auto* current=tex.swap;
            tex.pack_key=tex.fury_warm?gamma_fury::phaseKey(tex.fury_warm):gamma_fury::alt(tex.fury_key);
            LatchPackImage(tex);
            if(!tex.pack_key)++tex.fury_warm;
            tex.swap=current;tex.pack_key=0;
        }
    }

