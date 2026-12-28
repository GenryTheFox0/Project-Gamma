"""Compare the actual linked USA fragments, the direct calls and address entries.

python -B next/system_pc_test.py --baseline <PC-Next> --work <private test folder>
The input directory is read-only. No title image, profile or game is run.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import system_pc


def source(path):
    return path.read_text(encoding="utf-8-sig")


def one(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'Unexpected marker {old!r}: {text.count(old)}')
    return text.replace(old, new)


def section(text, start, stop):
    begin = text.index(start)
    return text[begin:text.index(stop, begin)]


def title(here, ref, jobs, hits):
    contract = json.loads(source(here / 'desktop_services.json'))
    original = source(ref['ppc0'])
    unit = source(jobs['ppc0'])
    identifiers = {name: addr for addr, name in re.findall(
        r'PPC_FUNC\(__imp__sub_(\w+)\) \{ GammaApi_(\w+)\(ctx, base\); \}', original)}
    result, switch = [], []
    for slot in sorted(hits):
        _, ordinal, name = contract[slot]
        address = identifiers[name]
        entry = 'PPC_FUNC(__imp__sub_' + address + ') {'
        result.append(section(unit, entry, '\nPPC_WEAK_FUNC'))
        switch.append(f'case {ordinal}: return useAddress ? kernel::probes[0][ordinal] : __imp__sub_{address};')
    for idx, addresses in [(26, ['824C2300', '824C25C0', '824C2810']),
                           (27, ['824C63C0', '824C72B8']),
                           (65, ['828ABC70', '828ACFB8', '828AD330', '828AD388', '828AEEB8',
                                 '828B37A0', '828B37D0', '828B3DB0'])]:
        text = source(jobs['ppc'+str(idx)])
        for address in addresses:
            start = text.index('PPC_FUNC(__imp__sub_' + address + ') {')
            begin = text.rindex('#define PPC_SPILL', 0, start)
            result.append(text[begin:text.index('\nPPC_WEAK_FUNC', start)])
    # Forward declarations as emitted in the actual game units.
    declarations = re.findall(r'^(?:extern "C" (?:[^\n]+ )?Gamma(?:System|Api)_\w+\([^\n]*\);'
                              r'|namespace (?:kernel|mem) \{ [^\n]+ \})$', unit, re.M)
    fragments = '\n'.join(['#include "cpu/ppc_ops.h"'] + declarations + result)
    entries = re.findall(r'PPC_FUNC\((__imp__sub_\w+)\)', fragments)
    if len(set(entries)) != 95:
        raise RuntimeError('Expected 82 entry points and 13 complete USA callers')
    header = '\n'.join(['PPC_EXTERN_FUNC(' + name + ');' for name in entries] +
                       ['PPCFunc* titleEntry(unsigned ordinal) {', 'switch (ordinal) {'] +
                       switch + ['default: return nullptr; }}'])
    return fragments, header


def harness(here, header, baseline):
    files = source(baseline / 'api_kernel_files.cpp')
    sessions = source(baseline / 'memory_sessions.cpp')
    imports = '\n'.join([source(baseline / 'host64_objects.cpp'), 'namespace kernel {',
                         section(files, 'std::string ReadAnsiString(', 'std::string g_data_dir;'),
                         'using namespace xam;',
                         section(sessions, 'GAMMA_LINKED_API(::kernel::Library::Xam,0x316,XamSessionCreateHandle)',
                                 '}  // namespace kernel'), '}',
                         'bool useAddress = false; PPCFunc* titleEntry(unsigned);',
                         'namespace probe { extern std::array<bool, 1024> covered; }'])
    base = source(here / 'next/memory_check.cpp')
    base = one(base, '// INSERT LINKED SERVICES', imports)
    base = one(base, '#include "out/pc_host_addresses.cpp"', source(baseline / 'host64_memory.cpp'))
    base = base.replace('mem::g_system.Used()', 'mem::pcSystem.bytes()')
    base = one(base, 't->kthread = 0x7F000040;', 'if(!t->kthread) t->kthread = 0x7F000040;')
    base = one(base, 'bool RunApcs(Thread&) { return false; }',
               'thread_local unsigned apcsBeforeDelivery = 0;\n'
               'bool RunApcs(Thread&) { return apcsBeforeDelivery && !--apcsBeforeDelivery; }')
    base = one(base, '    auto fn=probes[unsigned(lib)][ordinal];',
               '    auto fn=probes[unsigned(lib)][ordinal];\n'
               '    if (lib == Library::Kernel) if (auto target = titleEntry(ordinal)) {\n'
               '        covered[ordinal] = true; fn = target;\n'
               '    }')
    tests = one(source(here / 'next/system_pc_test.cpp'), '// INSERT TITLE', header)
    base = one(base, 'int main() {', tests + '\nint main(int argc, char**) {\n    useAddress = argc > 1;')
    return one(base, '    stress();', '    stress();\n    systemCases();')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--skip-syntax', action='store_true')
    args = parser.parse_args()
    here = Path(__file__).resolve().parents[1]
    root = here.parents[1]
    build = root / 'build'
    sdk = build / '_deps/hulk_xex_sdk-src/runtime'
    baseline = args.baseline.resolve(strict=True)
    work = args.work.resolve()
    if work == baseline or baseline in work.parents or root == work or root in work.parents:
        raise RuntimeError('Choose a separate QA output folder')
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEMP=str(work), TMP=str(work))
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()

    def put(name, text):
        output = work / name
        output.write_bytes(text.encode('utf-8'))
        return output

    def run(args, timeout=180):
        child = sp.run(args, cwd=work, env=env, timeout=timeout, capture_output=True,
                       creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW)
        if child.returncode or child.stderr:
            print(child.stderr.decode(errors='replace')[:8000], flush=True)
        child.check_returncode()
        return child.stdout

    plan = json.loads(run(['ninja', '-C', build, '-t', 'compdb', '-x']))
    def flags(name):
        suffix = 'ppc_recomp.' + name[3:] if name.startswith('ppc') else name
        job = next(item for item in plan if 'HulkXexNative.dir/' in item['output'] and
                   item['output'].endswith('/' + suffix + '.cpp.obj'))
        cmd = job['command'].split(' -MD -MT ')[0].split()
        return cmd + [
            '-I', str(here / 'base'), '-I', str(here), '-I', str(here / 'ui'),
            '-I', str(here / 'base/ui'), '-I', str(here / 'base/mods'), '-I', str((sdk / name).parent)]

    previous = {'ppc'+p.stem.split('_')[-1]: p for p in baseline.glob('linked_unit_*.cpp')}
    previous.update({'ppc26': baseline / 'pc_endpoint.cpp', 'kernel/xboxkrnl': baseline / 'host64_system.cpp',
                     'kernel/rtl': baseline / 'api_kernel_rtl.cpp'})
    if len(previous) != 22:
        raise RuntimeError('Expected the 20 linked USA units plus both runtime providers')
    candidate = previous.copy()
    hits = system_pc.adapt(here, root, candidate, source, put, one)
    contract = json.loads(source(here / 'desktop_services.json'))
    removed = {contract[i][2] for i in hits}
    if sum(hits.values()) != 347 or len(hits) != 82 or hits[134] != 2 or hits[135] != 1:
        raise RuntimeError('Unexpected USA slot counts after offline')
    remaining = set()
    checked_units = []
    for key, path in candidate.items():
        text = source(path)
        if key.startswith('ppc'):
            remaining.update(re.findall(r'\bGammaApi_(\w+)\b', text))
        if path != previous[key] and not args.skip_syntax:
            run(flags(key) + ['-fsyntax-only', path])
            checked_units.append(key)
            print('syntax', key, '0', flush=True)
    if remaining & removed or not system_pc.EXCEPTIONS <= remaining:
        raise RuntimeError('Incomplete PC direct linkage')
    print('PASS 82 removed ABI targets, 5 preserved diagnostic paths', flush=True)
    cc = flags('kernel/xboxkrnl') + ['-UNDEBUG', '-DGAMMA_MEMORY_PROBE=1',
                                     '-D_WIN32_WINNT=0x0A00', '-DNTDDI_VERSION=0x0A000005']
    results, symbols = {}, {}
    nm = Path(cc[0]).with_name('llvm-nm.exe')
    dump = Path(cc[0]).with_name('llvm-objdump.exe')
    for version, jobs in [('reference', previous), ('direct', candidate)]:
        fragments, header = title(here, previous, jobs, hits)
        obj = work / (version + '_usa.obj')
        run(flags('ppc0') + ['-c', put(version + '_usa.cpp', fragments), '-o', obj])
        if nm.exists():
            imports = run([nm, '-u', obj]).decode()
            put(version + '_symbols.txt', imports)
            symbols[version] = imports.count('GammaApi_')
            if symbols[version] != (82 if version == 'reference' else 0):
                raise RuntimeError('Unexpected machine-code references to ABI adapters')
            print(version, 'USA object ABI references', symbols[version], flush=True)
        code = put(version + '_probe.cpp', harness(here, header, baseline))
        exe = work / (version + '_probe.exe')
        mode = ['-DGAMMA_TEST_PC_DELAY'] if version == 'direct' else []
        run(cc + mode + [code, obj, jobs['kernel/xboxkrnl'], jobs['kernel/rtl'], '-fuse-ld=lld',
                         '-Xlinker', '/threads:1', '-o', exe])
        if dump.exists() and version == 'direct':
            imports = run([dump, '-p', exe]).decode(errors='replace')
            windows = ('CreateWaitableTimerExW', 'SetWaitableTimer', 'SwitchToThread',
                       'SystemTimeToFileTime', 'FileTimeToSystemTime')
            if not all(name in imports for name in windows):
                raise RuntimeError('Missing Windows timer / UTC imports')
            symbols['windows'] = windows
        for extra in ([[]] if version == 'reference' else [[], ['by-address']]):
            kind = extra[0] if extra else version
            report = json.loads(run([exe] + extra, timeout=30))
            values = (work / 'memory_values.bin').read_bytes()
            if len(values) != report['samples'] * 4:
                raise RuntimeError('Partial trace ' + kind)
            (work / (kind + '.bin')).write_bytes(values)
            results[kind] = dict(report, sha256=hashlib.sha256(values).hexdigest())
            print(kind, results[kind], flush=True)
    if not results['reference'] == results['direct'] == results['by-address']:
        raise RuntimeError('Observable execution changed')
    put('comparison.json', json.dumps(dict(results=results, hits=hits, syntax=checked_units, symbols=symbols,
        output_sha256={k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in candidate.items()
                       if p != previous[k]},
        input_sha256={k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in previous.items()}), indent=2))
    print('PASS 82 USA entry points, 13 full caller fragments, memory lifetimes, timers, strings, UTC and stack arguments')


if __name__ == '__main__':
    main()
