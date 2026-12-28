def adapt(jobs,here,text,one):
    declarations='namespace gamma_light {extern int shadow,ao;}\n'
    host='namespace gamma_light {int shadow=1,ao=0;}\n'+jobs['+pc_host']
    host=one(host,'    pointer::confine=get(L"ConfineCursor",1)!=0;', '''    gamma_light::shadow=get(L"ShadowQuality",1,0,2);
    gamma_light::ao=get(L"AmbientOcclusion",0,0,3);
    LOGR("Beta5 lighting shadow=%d AO=%d",gamma_light::shadow,gamma_light::ao);
    pointer::confine=get(L"ConfineCursor",1)!=0;''')
    jobs['+pc_host']=host
    jobs['gpu/shaders']=declarations+one(jobs['gpu/shaders'],'    return program;\n\n}',text(here/'b5/lighting.inc')+'\n    return program;\n\n}')
    code=jobs['gpu/d3d12']
    code=one(code,'if(GammaUseProgram(*s,opt,*v)){','if((s->stage!=ShaderStage::Pixel||s->hash!=0x81d56ffcbf2fbf90ull||(!gamma_light::ao&&gamma_light::shadow==1))&&GammaUseProgram(*s,opt,*v)){')
    jobs['gpu/d3d12']=declarations+code
