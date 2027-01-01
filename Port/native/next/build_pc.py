"""Build the next isolated PC candidate without updating the player's files.

Run with Python from the native directory. Pass individual --audio,
--graphics and --memory switches only after their isolated tests pass.
The standard 0.4.3 build plan and its cached output remain untouched.
"""
from pathlib import Path
import argparse, concurrent.futures, ctypes, importlib, inspect, json, os, subprocess, sys
from types import SimpleNamespace
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import build
import mixer_pc, desktop_link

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
        tools=dict(here=here,root=root,sdk=sdk,jobs=jobs,source=source,put=put,one=one)
        def apply(*names,**extra):
            """Run each module's adapt with the build tools that its signature names."""
            for name in names:
                adapt=importlib.import_module(name).adapt
                result=adapt(**{k:tools[k] for k in inspect.signature(adapt).parameters if k in tools},**extra)
            return result
        if args.memory:
            apply('next.memory_objects')
            if args.pool:
                apply('next.host64')
        apply('next.offline')
        fast={}
        if args.system:
            fast.update(apply('next.system_pc'))
        if args.video:
            fast.update(apply('next.video_pc'))
        if args.game_data:
            apply('next.data_pc', probe=args.probe)
        if args.soldier:
            apply('next.soldier')
            test_input=one(source(jobs['xam/input']), '            if(t<0) p.buttons=0;',source(here/'next/replay_soldier.inc'))
            jobs['xam/input']=put('replay_input.cpp',test_input)
        if args.city:
            apply('next.city_fix')
        if args.streets:
            if not args.city:raise ValueError('Street detail requires PC city')
            apply('next.civilian_range', 'next.traffic_range', 'next.street_props')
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
            apply('next.doors')
        if args.skyline:
            apply('next.skyline')
        if args.residency:
            apply('next.residency')
        if args.city_cache:
            apply('next.city_warm')
        if args.fly:
            apply('next.camera_hook')
            apply('next.freeflight', replay=args.replay)
        if args.chime:
            apply('next.chime')
        if args.services:
            apply('next.services', fast=fast)
        if args.last:
            if not args.services:raise ValueError('Final services require --services')
            from next import final_services
            final_services.finish(here,root,jobs,source,put,one)
        if args.dx11 or args.vkpc:
            apply('next.render_choice', vk=args.vkpc, dx=args.dx11, photo=args.photo_backends)
        if args.page_access:
            apply('next.page_access')
        if args.smooth:
            if not (args.dx11 and args.vkpc and args.photo_backends):raise ValueError('Need both secondary backends')
            apply('next.photo_queue', 'next.cache_exit')
        if args.materials:
            if not args.smooth: raise ValueError('Material preparation requires owned pipeline cache')
            apply('next.vulkan_prepare')
        if args.frame_rate:
            apply('next.fps_pc', 'next.fps_menu', 'next.screen_modes')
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
            apply('next.frame_cost', 'next.query_cost')
        if args.pointers:
            apply('next.native_entries')
        apply('next.community', 'next.skip_intro', 'next.movie_memory')
        units={k:source(jobs[k]) for k in ('+menu','+pc_host','xam/input','gpu/shaders','gpu/d3d12','ppc40')}
        from b5 import lighting,map_build,timing
        map_build.adapt(units,here,source,one)
        lighting.adapt(units,here,source,one)
        timing.adapt(units,here,source,one)
        for key,body in units.items():
            jobs[key]=put('beta5_'+key.replace('/','_').lstrip('+')+'.cpp',body)
        print('Beta 5: pause map, lighting, physics step',flush=True)
        apply('b5.hd', 'b5.fury', 'b5.pspad', 'b5.moves')
    desktop_link.apply=bind
    build.main()
    build.put('features.json',json.dumps(vars(args),default=str,indent=2))
if __name__=='__main__':main()
