"""Independent low-priority address, object, TLS and allocator tests."""
from pathlib import Path
import hashlib
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import host64, memory_objects
from next.memory_check import linked_services, probe, service_test
from source_edit import one, part as slice_code, source
from test_bench import NATIVE, WINDOWS_1803, adapter_flags, include, low_priority, overlay, scratch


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
    low_priority()
    with scratch('host64-check-') as work:
        cc = adapter_flags('kernel/memory') + include(work.folder) + [*WINDOWS_1803]
        baseline = linked_services()
        baseline.update({'kernel/memory': overlay('pc_host_addresses.cpp'),
                         'kernel/threads': overlay('desktop_threads.cpp')})
        memory_objects.adapt(NATIVE, baseline, source, work.put, one)
        candidate = baseline.copy()
        host64.adapt(NATIVE, candidate, source, work.put, one)
        for key, path in candidate.items():
            if baseline[key] != path:
                work.check_syntax(key, path)

        traces, service_traces, metrics = [], [], []
        for version,jobs in enumerate((baseline,candidate)):
            impl = source(jobs['kernel/memory'])
            flags = cc + ['-DHOST64_PROBE='+str(version), '-DGAMMA_MEMORY_PROBE=1']
            # Only in the isolated probes: deliberately choose a base above
            # 4 GiB, displaced from a 16 MiB boundary. Instrument the calls
            # to Windows itself, not just the ABI wrappers.
            impl = one(impl, '{0x100000000ull, 0x200000000ull, 0x300000000ull, 0ull}',
                       '{0x12345010000ull, 0x34567030000ull, 0x789AB050000ull, 0ull}')
            traced = impl.replace('VirtualAlloc(', 'ProbeAlloc(')
            body = one(source(NATIVE/'next/host64_check.cpp'),'// INSERT MEMORY',traced)
            body = one(body,'// INSERT STARTUP',startup_sections(jobs))
            values, result = probe(work, flags, 'allocation', body)
            traces.append(values)
            metrics.append(result)
            # Reuse the exact dispatcher tests from the previous step.
            test = one(source(NATIVE/'next/memory_check.cpp'), '// INSERT LINKED SERVICES',service_test(jobs))
            test = one(test, '#include "out/pc_host_addresses.cpp"', impl)
            if version:
                test = test.replace('mem::g_system.Used()','mem::pcSystem.bytes()')
            values, result = probe(work, flags, 'objects', test)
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
