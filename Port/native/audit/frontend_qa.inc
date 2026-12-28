    if(trace() && std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_MOVE_FRONTEND")){
        static unsigned samples[5]{};
        if(actual>=0&&actual<5&&++samples[actual]==14){
            auto save=[&](const char* name,const char* type,uint32_t a){
                if(!a)return;
                std::array<uint8_t,960> bytes{};
                char fn[160];
                if(!read(a,bytes.data(),bytes.size()))return;
                std::snprintf(fn,sizeof(fn),"Row%d_%s_%s_%08x.bin",actual,name,type,a);
                if(auto* f=std::fopen(fn,"wb")){std::fwrite(bytes.data(),1,bytes.size(),f);std::fclose(f);}
                auto resource=WidgetWord(a,124,read).value_or(0);
                if(resource&&read(resource,bytes.data(),128)){
                    std::snprintf(fn,sizeof(fn),"Row%d_%s_%s_res_%08x.bin",actual,name,type,resource);
                    if(auto* f=std::fopen(fn,"wb")){std::fwrite(bytes.data(),1,128,f);std::fclose(f);}
                }
            };
            OriginalWidgetApi ui(read,caller,false);
            save("main","root",menu.object());
            for(auto name:{"AnimTextTitle","OnlineChoice","ExtrasChoice","SettingsChoice","NativePC_AwardsChoice","NativePC_ExitChoice","Selection0","Selection1","Selection2","Selection3","Selection4"}){
                auto row=ui.Find(menu.object(),WidgetSymbol(name));if(!row)continue;
                save(name,"row",row->object);
                if(auto id=ui.Find(row->object,label))save(name,"text",id->object);
                if(auto id=ui.Find(row->object,marker))save(name,"sel",id->object);
            }
        }
    }