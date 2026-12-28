"""Live camera overlay, in place of replaying the previous swap image."""
def adapt(here,jobs,source,put,one,replay):
    d=source(jobs['gpu/d3d12'])
    marker='(photo::Active() || gamma_awards::Active())'
    if d.count(marker)!=3:raise ValueError('Photo pause changed')
    d=d.replace(marker,'(gamma_awards::Active())')
    jobs['gpu/d3d12']=put('fly_view.cpp',d)
    t=source(jobs['+photo'])
    t='#include "next/freeflight.h"\n'+t
    t=one(t,'void Reset(){','void Reset(){\n    gamma_camera::stop();')
    t=one(t,'    if(!Supported()){Reset();return false;}','    if(!Supported()){Reset();return false;}\n    if(gamma_camera::message(msg,wp,lp))return true;')
    t=one(t,'            model={};block_until=GetTickCount64()+170;active.store(!Active(),std::memory_order_release);',
        '''            if(!Active())gamma_camera::start();else gamma_camera::stop();
            model={};block_until=GetTickCount64()+170;active.store(!Active(),std::memory_order_release);''')
    t=one(t,'    if(reset&&click){m.image={};ApplyLook(0);}','    if(reset&&click){m.image={};ApplyLook(0);gamma_camera::recenter();}')
    t=one(t,'        else{block_until=GetTickCount64()+170;active=false;}','        else{block_until=GetTickCount64()+170;active=false;gamma_camera::stop();}')
    t=one(t,'    row(0,"- / +"','    const bool flyControls=gamma_camera::status().fly;\n    row(0,"- / +"')
    for key in ['Q / E','A / D','Z / X','W / S','C / V']:
        t=one(t,',"'+key+'",tr(', ',flyControls?"":"'+key+'",tr(')
    a=t.index('    char res[72]');b=t.index('    const float wid=422.f;',a)
    t=t[:a]+source(here/'next/freeflight_panel.inc')+'\n'+t[b:]
    qa=''
    if replay:
        qa=source(here/'next/freeflight_qa.inc')
        t='extern "C" unsigned long long GammaCameraQAStart();\n'+t
        inp=source(jobs['xam/input'])
        inp=one(inp,'    if(!p.connected){ctx.r[3]=ERROR_DEVICE_NOT_CONNECTED;return;}',
                '''    if(photo::Active()){p={};p.connected=true;}
    if(!p.connected){ctx.r[3]=ERROR_DEVICE_NOT_CONNECTED;return;}''')
        jobs['xam/input']=put('fly_input.cpp','#include "coop/photo.h"\n'+inp)
    t=one(t,'void Render(double){','void Render(double){\n'+qa+'\n    gamma_camera::tick();')
    jobs['+photo']=put('fly_photo.cpp',t)
    pc=source(here/'next/freeflight.cpp')
    for f in ('freeflight.h','camera_pose.h'):
        pc=one(pc,'#include "next/'+f+'"',source(here/'next'/f).removeprefix('#pragma once\n'))
    jobs['+freeflight']=put('fly_controls.cpp',pc)
