def adapt(here,jobs,source,put,one):
    # QA only: simple call-site accounting for title memory checks.
    import re
    keys=[]; unique=0
    for name in ('kernel/memory','+menu','xdk/d3d9','+hw','kernel/rtl','xam/xam','kernel/xboxkrnl','+pc_host','+client','+movie'):
        if name not in jobs:continue
        txt=source(jobs[name])
        if 'VirtualQuery(' not in txt:continue
        def rep(m):
            keys.append(name+':'+str(1+txt[:m.start()].count('\n')))
            return '::CheckCostMemory('+str(len(keys)-1)+','
        txt=re.sub(r'(?<!\w)(?:::)?VirtualQuery\(',rep,txt)
        jobs[name]=put('profile_memory_'+name.replace('/','_').replace('+','')+'.cpp','extern "C" unsigned long long CheckCostMemory(unsigned,const void*,void*,unsigned long long);\n'+txt)
    if len(keys)>32:raise ValueError(keys)
    print('QA query analysis',keys)
    cost=one(source(here/'next/query_cost.inc'),'/* SITES */',','.join('"'+s+'"'for s in keys))
    jobs['+cost_query']=put('query_cost.cpp',cost)
    k='gpu/d3d11'
    d='extern "C" void ReportQueryUse(unsigned long long);\n'+source(jobs[k])
    jobs[k]=put('cost_renderer.cpp',one(d,'    costs.frame(presents_);','    costs.frame(presents_);\n    if(presents_%60==0)ReportQueryUse(presents_);'))
