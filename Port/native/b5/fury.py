from pathlib import Path
import math,struct,hashlib,json

def tables(here):
    root=here/'b5'
    raw=(root/'fury_motion.bin').read_bytes()
    assert len(raw)==170*123*12*4
    lines=['namespace gamma_fury {','const Mat clip[170][123]={']
    for f in range(170):
        lines.append('{')
        for b in range(123):
            vals=struct.unpack_from('<12f',raw,(f*123+b)*48)
            assert all(math.isfinite(v) and abs(v)<60 for v in vals)
            lines.append('{{'+','.join('{'+','.join('%.8ef'%w for w in vals[k:k+4])+'}' for k in (0,4,8))+'}},')
        lines.append('},')
    lines+=['};','const Part parts[15]={']
    for part in json.loads((root/'fury_parts.json').read_text(encoding='utf-8-sig')):
        ids=part['bones']
        assert len(ids)<=31 and max(ids)<123
        lines.append('{%d,%d,{%s},%d,%d,{%s}},'%(part['indices'],part['size'],','.join(map(str,bytes.fromhex(part['first']))),part['model'],len(ids),','.join(map(str,ids))))
    return '\n'.join(lines+['};','}'])

def adapt(here,jobs,source,put,one):
    header='#ifndef NOMINMAX\n#define NOMINMAX\n#endif\n#include "b5/fury.hpp"\n// '+hashlib.sha256((here/'b5/fury.hpp').read_bytes()).hexdigest()+'\n'
    s=source(jobs['+freeflight'])
    mark='bool overridePose(const Pose& original,Pose& desired){'
    jobs['+freeflight']=put('crimson_camera.cpp',header+one(s,mark,mark+'\n'+source(here/'b5/fury_shot.inc')))
    s=source(jobs['+pc_host'])
    before='    if((!test||gamma_map::qa())&&gamma_map::post(hwnd,msg,wp,lp)){*result=0;return true;}'
    s=one(s,before,'''    if((msg==WM_KEYDOWN||msg==WM_KEYUP)&&wp==VK_F7&&gamma_fury::loaded.load()&&
          ((test&&gamma_fury::qa())||(!test&&GetForegroundWindow()==hwnd&&!gamma_menu::Visible()&&!photo::SuppressInput()))){
        if(msg==WM_KEYDOWN&&!(lp&(1ll<<30)))gamma_fury::key();
        *result=0;return true;
    }
'''+before)
    jobs['+pc_host']=put('crimson_host.cpp',header+s+'\n'+source(here/'b5/fury_sfx.inc')+'\n'+tables(here)+'\n')
    s=source(jobs['xam/input'])
    mark='        if(epoch>=0 && ms-epoch<17450){'
    s=one(s,mark,'        if(gamma_fury::pauseTestPad.load()){if(gamma_fury::dismissTip.load())p.buttons=0x1000;}else '+mark.strip())
    jobs['xam/input']=put('crimson_input.cpp',header+s)
    s=source(jobs['gpu/texturedumper'])
    mark='            LOGR("GAMMA HD mod=%s indexed=%u total=%u MiB=%.2f",id.c_str(),count,total,double(bytes)/1048576.);'
    s=one(s,mark,source(here/'b5/fury_pack.inc')+'\n'+mark)
    s=one(s,'    g.files.clear();','    g.files.clear();\n    unsigned crimson=0;')
    s=one(s,'bytes+=expected;g.files[key]=p;++count;++total;', '''bytes+=expected;
                if(id=="Crimson_HD"&&gamma_fury::bit(key)){
                    crimson|=gamma_fury::bit(key);g.files[gamma_fury::alt(key)]=p;
                }else g.files[key]=p;
                ++count;++total;''')
    mark='    LOGR("texture pack: %zu images in %s", g.files.size(), Utf8(dir).c_str());'
    s=one(s,mark,'    gamma_fury::loaded.store(crimson);\n'+mark)
    jobs['gpu/texturedumper']=put('crimson_textures.cpp',header+s)
    for api,cls in [('d3d12','D3D12'),('d3d11','D3D11'),('vulkan','Vulkan')]:
        job='gpu/'+api
        s=source(jobs[job])
        s=one(s,'    uint64_t pack_key = 0;','''    uint64_t pack_key = 0;
    uint64_t fury_key = 0;
    unsigned char fury_step = 0, fury_warm = 0;''')
        s=one(s,'    tex.pack_key = 0;\n    tex.gamma_image = nullptr;', '''    tex.pack_key = 0;
    tex.fury_key = 0;
    tex.fury_step = tex.fury_warm = 0;
    tex.gamma_image = nullptr;''')
        s=one(s,'    if (texturedumper::Replacing()) tex.pack_key = key;', '''    if (texturedumper::Replacing()){
        tex.pack_key = key;
        if(gamma_fury::loaded.load()&gamma_fury::bit(key))tex.fury_key=key;
    }''')
        s=one(s,'    if (tex.pack_key) LatchPackImage(tex);',source(here/'b5/fury_latch.inc'))
        mark='void '+cls+'Backend::Draw(const State& s, const DrawArgs& a) '+('try ' if api=='d3d12' else '')+'{'
        s=one(s,mark,mark.replace('State& s','State& original')+'\n    const State& s=gamma_fury::apply(original,a);')
        mark='void '+cls+'Backend::'+('Present(const uint32_t front[6])' if api=='d3d11' else 'PresentDesktop(const DesktopFrameView& image)')+' {'
        s=one(s,mark,mark+'''
    if(gamma_fury::present([]{
        HWND w=static_cast<HWND>(app::Window());
        PostMessageW(w,WM_KEYDOWN,VK_F7,1);
        PostMessageW(w,WM_KEYDOWN,VK_F7,(1ll<<30)|1);
        PostMessageW(w,WM_KEYUP,VK_F7,(3ll<<30)|1);
    }))g_capture.store(true);''')
        if api=='d3d12':
            # A single frame can be recorded by several pool threads. Discover the
            # root on the owner and copy the same playback state to each batch lane.
            mark='        Prepare(*batch_[i].first);'
            s=one(s,mark,'''        gamma_fury::apply(*batch_[i].first,*batch_[i].second,true);
'''+mark)
            mark='    lane_pool_.Run(lanes, [&](size_t i) {'
            s=one(s,mark,'''    const auto poseForBatch=gamma_fury::play;
'''+mark+'''
        gamma_fury::play=poseForBatch;''')
        jobs[job]=put('crimson_'+api+'.cpp',header+s)
    print('Crimson: F7, 97 + 73 samples at 30 Hz, embedded rig and dual live materials',flush=True)

