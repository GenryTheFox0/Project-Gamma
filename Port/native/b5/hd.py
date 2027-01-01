def adapt(here,sdk,jobs,source,put,one):
    path=sdk/'gpu/texturedumper.cpp'
    s=source(path)
    s=one(s,'#include "gpu/texturedumper.h"','#include "gpu/texturedumper.h"\n#include "mods.hpp"')
    mark='    LOGR("texture pack: %zu images in %s", g.files.size(), Utf8(dir).c_str());'
    s=one(s,mark,source(here/'b5/hd_mod.inc')+'\n'+mark)
    s=one(s,'    g.pack_dir = root / "replacement";','''    g.pack_dir = root / "replacement";
    if(now.replacing)g.changed=Clock::time_point{};''')
    jobs['gpu/texturedumper']=put('mod_textures.cpp',s)
    for api in ('d3d12','d3d11','vulkan'):
        job='gpu/'+api
        s=source(jobs[job])
        mark='        CreatePackTexture(it->second, img);'
        check='it->second.img.image' if api=='vulkan' else 'it->second.res'
        s=one(s,mark,mark+'''
        if('''+check+''' && std::getenv("GAMMA_QA_MUTE"))
            LOGR("GAMMA HD '''+api+''' ready %016llx %ux%u mips=%u",static_cast<unsigned long long>(tex.pack_key),
                 img.width,img.height,unsigned(img.levels.size()));''')
        jobs[job]=put('hd_'+api+'.cpp',s)
    print("GAMMA HD: BC1, BC2, BC3, BC7 and RGBA8 archive packs, PC replacement cache and priority per enabled mod",flush=True)
