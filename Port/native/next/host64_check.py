"""Independent low-priority address, object, TLS and allocator tests."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile

import host64
import memory_objects
from memory_check import one, source, service_test, slice_code


def startup_sections(jobs):
    threads = source(jobs['kernel/threads'])
    kernel = source(jobs['kernel/xboxkrnl'])
    # Use the actual setup and failure cleanup functions. No title thread
    # or untrusted image is started; only a small local data fixture exists.
    code = [slice_code(threads, "// the image's TLS directory:", 'void InitContext('),
            slice_code(threads, 'void SetTlsTemplate(', 'ThreadRef CreateThread('),
            slice_code(kernel, 'constexpr uint32_t kLdrSize', 'uint64_t InterruptTime()'),
            slice_code(kernel, 'void PutTitleModule(', '}  // namespace\n\nbool WindowsTitleReady()')]
    return '\n'.join(code)


def check():
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise RuntimeError('Cannot lower priority of this test')
    here = Path(__file__).resolve().parents[1]
    build = here.parents[1]/'build'
    sdk = build/'_deps/hulk_xex_sdk-src/runtime'
    with tempfile.TemporaryDirectory(prefix='host64-check-',dir=here/'next') as cwd:
        tmp = Path(cwd)
        env = dict(os.environ, TEMP=cwd, TMP=cwd)

        def put(name, data):
            output = tmp/name
            output.write_text(data,encoding='utf-8')
            return output

        def run(args, **kw):
            return sp.run(args, cwd=tmp, env=env, check=True, timeout=180,
                          creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW, **kw)

        plan = json.loads(run(['ninja','-C',build,'-t','compdb','-x'],capture_output=True).stdout)
        unit = next(x for x in plan if 'HulkXexNative.dir/' in x['output']
                    and x['output'].endswith('/runtime/kernel/memory.cpp.obj'))
        cc = unit['command'].split(' -MD -MT ')[0].split()
        cc += ['-I',str(here),'-I',str(here/'base'),'-I',str(here/'ui'),'-I',str(here/'base/ui'),
               '-I',str(here/'base/mods'),'-I',cwd,'-D_WIN32_WINNT=0x0A00','-DNTDDI_VERSION=0x0A000005']
        baseline = {k: here/'out'/('api_'+k.replace('/','_')+'.cpp')
                    for k in ('kernel/xboxkrnl','kernel/objects','xam/xam')}
        baseline.update({'kernel/memory':here/'out/pc_host_addresses.cpp',
                         'kernel/threads':here/'out/desktop_threads.cpp'})
        memory_objects.adapt(here,baseline,source,put,one)
        candidate = baseline.copy()
        host64.adapt(here,candidate,source,put,one)
        for key, path in candidate.items():
            if baseline[key] == path:
                continue
            run(cc + ['-I',str((sdk/key).parent),'-c',path,'-o',tmp/(path.name+'.obj')])
            print('CC',key,'0',flush=True)

        def probe(name, text, version):
            code = put('host64_probe.cpp',text)
            exe = tmp/'host64_probe.exe'
            run(cc + ['-UNDEBUG', '-DHOST64_PROBE='+str(version), '-DGAMMA_MEMORY_PROBE=1',
                      code,'-fuse-ld=lld','-o',exe])
            result = json.loads(run([exe],stdout=sp.PIPE).stdout)
            values = (tmp/'memory_values.bin').read_bytes()
            if len(values) != result['samples'] * 4:
                raise RuntimeError('Incomplete trace')
            print(name,version,result,flush=True)
            return values, result

        traces, service_traces, metrics = [], [], []
        for version,jobs in enumerate((baseline,candidate)):
            impl = source(jobs['kernel/memory'])
            # Only in the isolated probes: deliberately choose a base above
            # 4 GiB, displaced from a 16 MiB boundary. Instrument the calls
            # to Windows itself, not just the ABI wrappers.
            impl = one(impl, '{0x100000000ull, 0x200000000ull, 0x300000000ull, 0ull}',
                       '{0x12345010000ull, 0x34567030000ull, 0x789AB050000ull, 0ull}')
            traced = impl.replace('VirtualAlloc(', 'ProbeAlloc(')
            body = one(source(here/'next/host64_check.cpp'),'// INSERT MEMORY',traced)
            body = one(body,'// INSERT STARTUP',startup_sections(jobs))
            values, result = probe('allocation',body,version)
            traces.append(values)
            metrics.append(result)
            # Reuse the exact dispatcher tests from the previous step.
            test = one(source(here/'next/memory_check.cpp'), '// INSERT LINKED SERVICES',service_test(here,jobs))
            test = one(test, '#include "out/pc_host_addresses.cpp"', impl)
            if version:
                test = test.replace('mem::g_system.Used()','mem::pcSystem.bytes()')
            values, result = probe('objects',test,version)
            if result['bytes'] or result['retained']:
                raise RuntimeError('Object lifetime regression')
            service_traces.append(values)
        for name, pair in [('pools',traces),('objects',service_traces)]:
            if pair[0] != pair[1]:
                off=next((i for i,(a,b) in enumerate(zip(*pair)) if a!=b),min(map(len,pair)))
                raise RuntimeError(f'{name} divergence at word {off//4}')
            print('MATCH',name,len(pair[0])//4,'words, SHA256',hashlib.sha256(pair[0]).hexdigest(),flush=True)
        if metrics[1]['sys_commit'] != 1 or metrics[0]['sys_commit'] != 256:
            raise RuntimeError('Unexpected commit count for one private page')
        if metrics[1]['shared_commit'] != 1 or metrics[0]['shared_commit'] != 96:
            raise RuntimeError('Repeated backing commitment on an already mapped page')
        print('PASS: identical live blocks, all alias windows, independent native spans, decommit and failure retry')


if __name__ == '__main__':
    check()
