"""Compare existing linked services and memory_objects in two private processes."""
from pathlib import Path
import hashlib
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next.memory_objects import adapt
from source_edit import one, part as slice_code, source
from test_bench import NATIVE, adapter_flags, include, low_priority, overlay, scratch

SERVICES = ('kernel/xboxkrnl', 'kernel/objects', 'xam/xam')


def linked_services():
    return {key: overlay('api_' + key.replace('/', '_') + '.cpp') for key in SERVICES}


def probe(work, flags, name, code, **options):
    """Run a test program. Return its JSON report and the trace it wrote."""
    exe = work.build(name, flags, work.put(name + '.cpp', code))
    report = json.loads(work.run([exe], quiet=True, **options))
    values = (work / 'memory_values.bin').read_bytes()
    if len(values) != report['samples'] * 4:
        raise RuntimeError('Incomplete trace of ' + name)
    return values, report


def service_test(jobs):
    objects = source(jobs['kernel/objects'])
    kernel = source(jobs['kernel/xboxkrnl'])
    xam = source(jobs['xam/xam'])
    files = source(overlay('api_kernel_files.cpp'))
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
    low_priority()
    with scratch('memory-check-') as work:
        baseline = linked_services()
        candidate = baseline.copy()
        adapt(NATIVE, candidate, source, work.put, one)
        for key, path in candidate.items():
            work.check_syntax(key, path)
        results, recorded = [], []
        test = one(source(NATIVE/'next/memory_check.cpp'), '#include "out/pc_host_addresses.cpp"',
                   source(overlay('pc_host_addresses.cpp')))
        for version, jobs in enumerate((baseline, candidate)):
            flags = adapter_flags('kernel/objects') + include(work.folder) + ['-DGAMMA_MEMORY_PROBE='+str(version)]
            values, result = probe(work, flags, f'memory_probe_{version}',
                                   one(test, '// INSERT LINKED SERVICES', service_test(jobs)))
            print(('Windows' if version else '0.4.3'), result, flush=True)
            results.append(result)
            recorded.append(values)
        before, after = results
        if before['trace'] != after['trace'] or before['samples'] != after['samples']:
            raise RuntimeError('Observable dispatcher behavior changed')
        if recorded[0] != recorded[1]:
            raise RuntimeError('Trace bytes differ between the two runs')
        if before['bytes'] <= 0 or before['retained'] <= 0 or after['bytes'] or after['retained']:
            raise RuntimeError('Unexpected system memory or pointer ownership')
        print('PASS: identical traced results, handle-only storage delta', after['bytes'] - before['bytes'],
              'bytes, pointer table delta', after['retained'] - before['retained'])
        print('PASS: four concurrent address readers, pool exhaustion/retry, pointer lifetime and caller ownership')
        print('SHA256', hashlib.sha256(recorded[0]).hexdigest())


if __name__ == '__main__':
    check()
