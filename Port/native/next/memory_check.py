"""Compare existing linked services and memory_objects in two private processes."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile

from memory_objects import adapt


def source(path):
    return path.read_text(encoding="utf-8-sig")


def one(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'Unexpected marker {old!r} in the reviewed build')
    return text.replace(old, new)


def slice_code(text, start, stop):
    begin = text.index(start)
    return text[begin:text.index(stop, begin)]


def service_test(here, jobs):
    objects = source(jobs['kernel/objects'])
    kernel = source(jobs['kernel/xboxkrnl'])
    xam = source(jobs['xam/xam'])
    files = source(here/'out/api_kernel_files.cpp')
    # Keep the original macros, registry, wait lists, timer, member layout,
    # handle/dispatcher implementation and all relevant linked entry points.
    fragments = [objects, 'namespace kernel {',
                 slice_code(files, 'std::string ReadAnsiString(', 'std::string ReadCString('),
                 slice_code(kernel, 'int64_t TimeoutOf(', 'uint32_t Me()'),
                 slice_code(kernel, 'void InitHeader(', 'constexpr uint8_t kNotificationEvent'),
                 slice_code(kernel, 'GAMMA_LINKED_API(::kernel::Library::Kernel,0xCF,NtClose)',
                            '// (thread id, KTHREAD out)'),
                 slice_code(kernel, 'GAMMA_LINKED_API(::kernel::Library::Kernel,0x10D,ObOpenObjectByName)',
                            'GAMMA_LINKED_API(::kernel::Library::Kernel,0xE1,NtProtectVirtualMemory)'),
                 'using namespace xam;',
                 slice_code(xam, 'GAMMA_LINKED_API(::kernel::Library::Xam,0x316,XamSessionCreateHandle)',
                            '}  // namespace kernel'), '}']
    return '\n'.join(fragments)


def check():
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise RuntimeError('Cannot lower priority of this test')
    here = Path(__file__).resolve().parents[1]
    build = here.parents[1]/'build'
    sdk = build/'_deps/hulk_xex_sdk-src/runtime'
    # The only writable path in this test is a temporary child of next/.
    with tempfile.TemporaryDirectory(prefix='memory-check-', dir=here/'next') as work:
        tmp = Path(work)
        env = dict(os.environ, TEMP=work, TMP=work)

        def put(name, data):
            output = tmp/name
            output.write_text(data, encoding='utf-8')
            return output

        def run(cmd, **kwargs):
            return sp.run(cmd, check=True, cwd=tmp, env=env, timeout=180,
                          creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW, **kwargs)

        baseline = {k: here/'out'/('api_'+k.replace('/', '_')+'.cpp')
                    for k in ('kernel/xboxkrnl', 'kernel/objects', 'xam/xam')}
        candidate = baseline.copy()
        adapt(here, candidate, source, put, one)
        # -t compdb prints the existing plan, without building any target.
        plan = json.loads(run(['ninja', '-C', build, '-t', 'compdb', '-x'], capture_output=True).stdout)
        unit = next(x for x in plan if 'HulkXexNative.dir/' in x['output']
                    and x['output'].endswith('/runtime/kernel/objects.cpp.obj'))
        cc = unit['command'].split(' -MD -MT ')[0].split()
        cc += ['-I', str(here), '-I', str(here/'base'), '-I', str(here/'ui'), '-I', str(here/'base/ui'),
               '-I', str(here/'base/mods'), '-I', work]
        for key, path in candidate.items():
            run(cc + ['-I', str((sdk/key).parent), '-c', path, '-o', tmp/(path.name+'.obj')])
            print('CC', key, '0', flush=True)

        results, recorded = [], []
        test = source(here/'next/memory_check.cpp')
        for version, jobs in enumerate((baseline, candidate)):
            body = one(test, '// INSERT LINKED SERVICES', service_test(here, jobs))
            code = put('memory_probe.cpp', body)
            exe = tmp/f'memory_probe_{version}.exe'
            run(cc + ['-UNDEBUG', '-DGAMMA_MEMORY_PROBE='+str(version), code, '-fuse-ld=lld', '-o', exe])
            result = json.loads(run([exe], stdout=sp.PIPE).stdout)
            print(('Windows' if version else '0.4.3'), result, flush=True)
            results.append(result)
            recorded.append((tmp/'memory_values.bin').read_bytes())
        before, after = results
        if before['trace'] != after['trace'] or before['samples'] != after['samples']:
            raise RuntimeError('Observable dispatcher behavior changed')
        if recorded[0] != recorded[1] or len(recorded[1]) != 4*after['samples']:
            raise RuntimeError('Trace bytes differ between the two runs')
        if before['bytes'] <= 0 or before['retained'] <= 0 or after['bytes'] or after['retained']:
            raise RuntimeError('Unexpected system memory or pointer ownership')
        print('PASS: identical traced results, handle-only storage delta', after['bytes'] - before['bytes'],
              'bytes, pointer table delta', after['retained'] - before['retained'])
        print('PASS: four concurrent address readers, pool exhaustion/retry, pointer lifetime and caller ownership')
        print('SHA256', hashlib.sha256(recorded[0]).hexdigest())


if __name__ == '__main__':
    check()
