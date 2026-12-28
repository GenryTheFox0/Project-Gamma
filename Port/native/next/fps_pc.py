"""Integer PC presentation limit. Simulation ticks and movie clocks are independent."""
def adapt(here,jobs,source,put,one):
    config=source(jobs['+settings'])
    config=one(config,'{L"TargetFPS",60,30,60,','{L"TargetFPS",60,30,240,')
    config=one(config,'    row[4]=(row[4]==60?60:30);','    row[4]=std::clamp(row[4],30,240);')
    config=one(config,'i==4?30:i==7?25:i==8?5:1','i==7?25:i==8?5:1')
    config=one(config,'if(i==7||i==8)v=std::clamp(v,it.lo,it.hi);','if(i==4||i==7||i==8)v=std::clamp(v,it.lo,it.hi);')
    config=one(config,'bool SelectProfile(int id){','''bool SetLimit(int fps){
    std::lock_guard g(mutex);
    fps=std::clamp(fps,30,240);
    if(fps==val[4])return true;
    auto old=val; val[4]=fps;
    return commit(old,bindings);
}
bool SelectProfile(int id){''')
    jobs['+settings']=put('frame_settings.cpp',config)
    host=one(source(jobs['+pc_host']),'s.fps_cap=get(L"TargetFPS",60,30,60)==60?60:30;',
             's.fps_cap=gamma_menu::Fps();')
    jobs['+pc_host']=put('frame_host.cpp',host)
    main=source(jobs['app/main'])
    main=one(main,'    static clock::time_point next = clock::now();','''    static thread_local clock::time_point next=clock::now();
    static thread_local uint32_t previousCap=0;''')
    main=one(main,'    next += period;\n    if (next < now - period) next = now;', '''    // A changed target or a suspended window must not repay old frame debt.
    if(cap!=previousCap || now>next+period*2){previousCap=cap;next=now;return;}
    next+=period;
    if(next<now-period)next=now;''')
    jobs['app/main']=put('frame_main.cpp',main)
