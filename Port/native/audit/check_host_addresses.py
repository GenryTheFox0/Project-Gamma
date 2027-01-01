"""Compile and compare the old allocator and Windows regions in two fresh processes."""
from pathlib import Path
import hashlib
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host_addresses import adapt
from win_memory import windows_allocations
from win_title import desktop_title


from source_edit import one, source
from test_bench import NATIVE as here, WINDOWS_1803, include, adapter_flags, overlay, scratch


def exports(kernel):
    found = []
    for label in ('NtAllocateVirtualMemory', 'NtFreeVirtualMemory', 'NtProtectVirtualMemory',
                  'NtQueryVirtualMemory', 'MmQueryAllocationSize', 'MmQueryAddressProtect', 'MmQueryStatistics'):
        start = kernel.rindex('KERNEL_EXPORT(', 0, kernel.index(', ' + label + ')'))
        pos = kernel.index('{', start) + 1
        depth = 1
        while depth:
            depth += int(kernel[pos] == '{') - int(kernel[pos] == '}')
            pos += 1
        found.append(kernel[start:pos])
    return 'namespace kernel {\n' + '\n'.join(found) + '\n}\n'


def check():
    cc = adapter_flags('kernel/memory')
    with scratch('GammaHostAddresses-') as work:
        put = work.put
        # pc_clock emits pc_system.cpp again after host_addresses. Recreate
        # its actual input from the earlier overlays, never the final output.
        intermediate = {k: overlay(k.split('/')[1] + '.cpp') for k in
                        ('kernel/boot', 'kernel/xboxkrnl', 'kernel/rtl', 'xam/achievements', 'xam/content', 'xam/stats')}
        desktop_title(here, intermediate, source, one, put, source(here/'base/obj/dispatch.cpp'), '')
        baseline = {'kernel/memory': windows_allocations(here, here/'base', source, one, put),
                    'kernel/xboxkrnl': put('original.cpp', source(intermediate['kernel/xboxkrnl']) + '\n' +
                                          source(here/'more_services.inc')),
                    'kernel/boot': intermediate['kernel/boot'], 'kernel/threads': overlay('threads.cpp'),
                    'kernel/objects': overlay('pc_objects.cpp')}
        candidate = baseline.copy()
        adapt(here, candidate, source, put, one)
        # Restrict header declarations to Windows 10 version 1803. This
        # catches dependencies newer than the 22H2 deployment target.
        pc = cc + [*WINDOWS_1803, '-DWINVER=0x0A00']
        for src in candidate.values():
            work.run(pc + ['-c', src, '-o', work/(src.name+'.obj')])
        dump = Path(cc[0]).with_name('llvm-objdump.exe')
        if dump.is_file():
            obj = work/'pc_host_addresses.cpp.obj'
            asm = work.run([dump, '-d', '--no-show-raw-insn', obj], quiet=True)
            assert not re.search(r'(?im)^\s*[0-9a-f]+:\s+v[a-z0-9]+\s|\b[yz]mm\d+', asm)
            print('PASS: Win10 1803 SDK target, no AVX/YMM/ZMM in the memory object')
        results = []
        for index, units in enumerate((baseline, candidate)):
            impl = source(units['kernel/memory'])
            if index:
                for obsolete in ('struct Reservation {', 'g_reserved', 'MarkCommitted(', 'g_committed[',
                                 'r->permissions', 'static Ranges g_large;', 'static Ranges g_virtual;',
                                 'g_stacks', 'g_stack_tops', 'g_physical_committed'):
                    if obsolete in impl:
                        raise RuntimeError('Old page tracker survived: ' + obsolete)
            program = source(here/'audit/host_addresses.cpp')
            program = one(program, '// INSERT MEMORY', impl)
            program = one(program, '// INSERT EXPORTS', exports(source(units['kernel/xboxkrnl'])))
            exe = work.build(f'memory-{index}', cc + [f'-DHOST_ADDRESS_TEST={index}'], put('probe.cpp', program))
            work.run([exe], timeout=60)
            results.append((work/'trace.txt').read_bytes())
        if results[0] != results[1]:
            before, after = [data.splitlines() for data in results]
            i = next((i for i, pair in enumerate(zip(before, after)) if pair[0] != pair[1]),
                     min(len(before), len(after)))
            raise RuntimeError(f'Trace divergence at {i}: {before[i:i+1]} vs {after[i:i+1]}')
        print('PASS: identical records', len(results[0].splitlines()), 'SHA256', hashlib.sha256(results[0]).hexdigest())
        # Inject failures into a private copy only. The generated kernel
        # retains the actual loader, allocation and thread rollback paths.
        body = source(candidate['kernel/memory'])
        for api in ('VirtualAlloc', 'CreateFileMappingW', 'AddVectoredExceptionHandler'):
            body = body.replace(api + '(', 'Probe' + api + '(')
        put('fault_memory.inc', body)
        threads = one(source(candidate['kernel/threads']), '::CreateThread(', '::ProbeCreateThread(')
        put('fault_threads.inc', threads)
        table = source(candidate['kernel/objects'])
        table = (table[table.index('std::mutex g_ptr_lock;'):table.index('constexpr uint32_t kSemaphoreLimit')] +
                 table[table.index('static void Stamp('):table.index('ObjectRef FromPointer(')])
        put('fault_objects.inc', table)
        work.run([work.build('faults', pc + include(work.folder), here/'audit/host_addresses_faults.cpp')], timeout=30)


if __name__ == '__main__':
    check()
