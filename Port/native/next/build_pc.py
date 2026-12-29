"""Build the next isolated PC candidate without updating the player's files.

Run with Python from the native directory. Pass individual --audio,
--graphics and --memory switches only after their isolated tests pass.
The standard 0.4.3 build plan and its cached output remain untouched.
"""
from pathlib import Path
import argparse, concurrent.futures, ctypes, json, os, subprocess, sys
from types import SimpleNamespace
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import build
import mixer_pc, desktop_link
from next import offline

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--dest', required=True,type=Path)
    for flag in ['graphics','audio','memory','probe','pointers','pool','formats','audio-formats']:
        parser.add_argument('--'+flag,action='store_true')
    for option in ('system','video','game-data','services','city','factory','doors','soldier','chime','replay','skyline','residency','fly','last','streets','city-cache','dx11','vkpc','photo-backends','frame-cost','page-access','smooth','materials','frame-rate'):
        parser.add_argument('--'+option,action='store_true')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=2)
    args=parser.parse_args()
    base=build.tmp.resolve()
    target=args.dest.resolve()
    if not target.is_absolute() or target==base or base in target.parents or target in base.parents or \
       any((target/s).exists() for s in ['Gamma','Gamma.version','GAMMA.exe','HULK.SAV']):
        raise RuntimeError('Expected a separate candidate directory')
    marker=target/'gamma-candidate.json'
    if target.exists() and any(target.iterdir()) and not marker.exists():
        raise RuntimeError('Refusing to overwrite an unrelated directory')
    target.mkdir(parents=True,exist_ok=True)
    marker.write_text(json.dumps({'baseline':str(base),'graphics':args.graphics,'memory':args.memory,
                                  'audio':args.audio,'instrumented':args.probe,
                                  'pool':args.pool,'pointers':args.pointers,'formats':args.formats,
                                  'audio_formats':args.audio_formats},indent=2))
    build.tmp=target
    os.environ['TMP']=os.environ['TEMP']=str(target)
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1),subprocess.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()
    print('Compile priority',hex(ctypes.windll.kernel32.GetPriorityClass(ctypes.c_void_p(-1))),flush=True)
    # Reserve CPU time for the interactive game; no live QA is started here.
    build.cf=SimpleNamespace(ThreadPoolExecutor=lambda n:concurrent.futures.ThreadPoolExecutor(args.workers))
    def run_child(*args,**kwargs):
        check=kwargs.pop("check",False)
        result=subprocess.run(*args,capture_output=True,creationflags=subprocess.IDLE_PRIORITY_CLASS|subprocess.CREATE_NO_WINDOW,**kwargs)
        if result.stdout:print(result.stdout.decode(errors="replace")[:2000],flush=True)
        if result.stderr:print(result.stderr.decode(errors="replace")[:2400],flush=True)
        if check:result.check_returncode()
        return result
    build.sp=SimpleNamespace(list2cmdline=subprocess.list2cmdline,check_output=subprocess.check_output,run=run_child)
    for key in list(os.environ):
        if key.startswith(('GAMMA_QA_','GAMMA_TRACE_','GAMMA_TEST_')):del os.environ[key]
    if args.probe:os.environ['GAMMA_TRACE_PM4']='1'
    stock=build.overlays
    def overlays():
        jobs=stock()
        if args.graphics:
            from next.graphics import adapt
            d9,d12=adapt(HERE,jobs,build.source,build.put,build.one,
                         build.source(jobs['xdk/d3d9']),build.source(jobs['gpu/d3d12']))
            if args.formats:
                from next.formats import adapt as pc_formats
                d12=pc_formats(HERE,build.source,build.one,d12)
            jobs['xdk/d3d9']=build.put('next_graphics.cpp',d9)
            jobs['gpu/d3d12']=build.put('next_display.cpp',d12)
        return jobs
    build.overlays=overlays
    if args.audio:
        from next import audio
        old_audio=mixer_pc.adapt
        def mixer(*params):
            old_audio(*params)
            audio.adapt(*params)
            if args.audio_formats:
                from next.audio_formats import adapt as pc_audio
                pc_audio(*params)
        mixer_pc.adapt=mixer
    link=desktop_link.apply
    def bind(here,root,sdk,jobs,source,put,one):
        link(here,root,sdk,jobs,source,put,one)
        if args.memory:
            from next import memory_objects
            memory_objects.adapt(here,jobs,source,put,one)
            if args.pool:
                from next import host64
                host64.adapt(here,jobs,source,put,one)
        offline.adapt(jobs,source,put,one)
        fast={}
        if args.system:
            from next import system_pc
            fast.update(system_pc.adapt(here,root,jobs,source,put,one))
        if args.video:
            from next import video_pc
            fast.update(video_pc.adapt(here,jobs,source,put,one))
        if args.game_data:
            from next import data_pc
            data_pc.adapt(here,root,jobs,source,put,one,probe=args.probe)
        if args.soldier:
            from next import soldier
            soldier.adapt(here,root,jobs,source,put,one)
            test_input=one(source(jobs['xam/input']), '            if(t<0) p.buttons=0;',source(here/'next/replay_soldier.inc'))
            jobs['xam/input']=put('replay_input.cpp',test_input)
        if args.city:
            from next import city_fix
            city_fix.adapt(here,jobs,source,put,one)
        if args.streets:
            if not args.city:raise ValueError('Street detail requires PC city')
            from next import civilian_range,traffic_range,street_props
            civilian_range.adapt(here,root,jobs,source,put,one)
            traffic_range.adapt(here,root,jobs,source,put,one)
            street_props.adapt(here,root,jobs,source,put,one)
        if args.replay:
            # Tests only. This branch is excluded from distribution.
            replay=one(source(jobs['xam/input']), '        if(epoch>=0 && ms-epoch<17450){', source(here/'next/city_replay.inc'))
            jobs['xam/input']=put('test_city_input.cpp','extern "C" unsigned long long GammaCameraQAStart();\n'+replay)
            trigger=one(source(jobs['+awards']),'        auto recent=xam::TakeUnlocked();','''        auto recent=xam::TakeUnlocked();
        if(!recent.empty() && std::getenv("GAMMA_QA_MUTE") && std::getenv("GAMMA_QA_CAMERA") && !cityStart.load()){
            cityStart.store(GetTickCount64());
            LOGR("PC city: camera replay started");
        }''')
            jobs['+awards']=put('test_city_awards.cpp','''#include <atomic>
static std::atomic<unsigned long long> cityStart{0};
extern "C" unsigned long long GammaCameraQAStart(){return cityStart.load();}
'''+trigger)
        if args.doors:
            from next import doors
            doors.adapt(here,root,jobs,source,put,one)
        if args.skyline:
            from next import skyline
            skyline.adapt(here,root,jobs,source,put,one)
        if args.residency:
            from next import residency
            residency.adapt(here,jobs,source,put,one)
        if args.city_cache:
            from next import city_warm
            city_warm.adapt(here,jobs,source,put,one)
        if args.fly:
            from next import camera_hook,freeflight
            camera_hook.adapt(here,jobs,source,put,one)
            freeflight.adapt(here,jobs,source,put,one,args.replay)
        if args.chime:
            from next import chime
            chime.adapt(here,jobs,source,put,one)
        if args.services:
            from next import services
            services.adapt(here,root,jobs,source,put,one,fast)
        if args.last:
            if not args.services:raise ValueError('Final services require --services')
            from next import final_services
            final_services.finish(here,root,jobs,source,put,one)
        if args.dx11 or args.vkpc:
            from next import render_choice
            render_choice.adapt(here,root,jobs,source,put,one,args.vkpc,args.dx11,args.photo_backends)
        if args.page_access:
            from next import page_access
            page_access.adapt(here,jobs,source,put,one)
        if args.smooth:
            if not (args.dx11 and args.vkpc and args.photo_backends):raise ValueError('Need both secondary backends')
            from next import photo_queue,cache_exit
            photo_queue.adapt(here,jobs,source,put,one)
            cache_exit.adapt(here,jobs,source,put,one)
        if args.materials:
            if not args.smooth: raise ValueError('Material preparation requires owned pipeline cache')
            from next import vulkan_prepare
            vulkan_prepare.adapt(here,jobs,source,put,one)
        if args.frame_rate:
            from next import fps_pc
            fps_pc.adapt(here,jobs,source,put,one)
            from next import fps_menu
            fps_menu.adapt(here,jobs,source,put,one)
            from next import screen_modes
            screen_modes.adapt(here,jobs,source,put,one)
            if args.replay:
                input_code=source(jobs['xam/input'])
                probe='                else if(t>=50300 && t<53700 && (t-50300)%480<170) p.buttons=0x0001;'
                input_code=one(input_code,probe,'''                else if(std::getenv("GAMMA_QA_LIMIT_ROW")){
                    if(t>=50300 && t<52100 && (t-50300)%480<170) p.buttons=0x0001;
                    if(t>=54100 && t<54300) p.buttons=0x0008;
                    if(t>=58200 && t<58400) p.buttons=0x1000;
                }
'''+probe)
                jobs['xam/input']=put('frame_test_input.cpp',input_code)

        if args.frame_cost:
            if not (args.dx11 and args.replay):raise ValueError('Timing only in DX11 QA')
            from next import frame_cost
            frame_cost.adapt(here,jobs,source,put,one)
            from next import query_cost
            query_cost.adapt(here,jobs,source,put,one)
        if args.pointers:
            from next import native_entries
            native_entries.adapt(here,root,jobs,source,put,one)
        from next import community
        community.adapt(here,jobs,source,put,one)
        from next import skip_intro,movie_memory
        skip_intro.adapt(here,root,jobs,source,put,one)
        movie_memory.adapt(here,root,jobs,source,put,one)
        from b5 import map_build, lighting, timing
        units={k:source(jobs[k]) for k in ('+menu','+pc_host','xam/input','gpu/shaders','gpu/d3d12','ppc40')}
        map_build.adapt(units,here,source,one)
        lighting.adapt(units,here,source,one)
        timing.adapt(units,here,source,one)
        for key,body in units.items():
            jobs[key]=put('beta5_'+key.replace('/','_').lstrip('+')+'.cpp',body)
        print('Beta 5: pause map, lighting, physics step',flush=True)
        from b5 import hd
        hd.adapt(here,sdk,jobs,source,put,one)
        from b5 import fury
        fury.adapt(here,jobs,source,put,one)
        from b5 import pspad
        pspad.adapt(here,sdk,jobs,source,put,one)
        from b5 import moves
        moves.adapt(here,sdk,jobs,source,put,one)
    desktop_link.apply=bind
    build.main()
    build.put('features.json',json.dumps(vars(args),default=str,indent=2))
if __name__=='__main__':main()
