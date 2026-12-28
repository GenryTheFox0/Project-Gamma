"""Lower USA kernel + RTL calls after desktop_link, memory/pool and offline.

adapt(here, root, jobs, source, put, one) returns {import slot: actual sites}.
The counts include the title's callable import entries in ppc0 and exclude
probes already removed by offline. CONSTANTS identifies inlined fixed results.
Only the address registry still accepts a complete CPU frame for these slots.
The five trap / exception paths that inspect such a frame remain unchanged.
"""
from collections import Counter
import json
import re


# Named scalar positions in the USA contract. A gap means the corresponding
# argument is ignored. Do not fetch an unused output, flag or padding word.
SCALARS = {
    'HalReturnToFirmware': '0',
    'ExGetXConfigSetting': '01234',
    'KeDelayExecutionThread': '12',
    'NtAllocateVirtualMemory': '0123',
    'NtFreeVirtualMemory': '012',
    'NtQueryVirtualMemory': '01',
    'MmAllocatePhysicalMemoryEx': '12345',
    'MmFreePhysicalMemory': '1',
    'MmGetPhysicalAddress': '0',
    'MmQueryAllocationSize': '0',
    'MmQueryAddressProtect': '0',
    'MmQueryStatistics': '0',
    'NtClose': '0',
    'NtDuplicateObject': '012',
    'NtCreateEvent': '0123',
    'NtSetEvent': '01',
    'NtClearEvent': '0',
    'NtCreateMutant': '012',
    'NtReleaseMutant': '01',
    'NtCreateSemaphore': '0123',
    'NtReleaseSemaphore': '012',
    'NtCreateTimer': '012',
    'NtSetTimerEx': '012467',
    'NtCancelTimer': '01',
    'KeInitializeSemaphore': '012',
    'KeReleaseSemaphore': '02',
    'KeSetEvent': '0',
    'KeResetEvent': '0',
    'NtWaitForSingleObjectEx': '023',
    'NtWaitForMultipleObjectsEx': '01245',
    'KeWaitForSingleObject': '034',
    'KeWaitForMultipleObjects': '01256',
    'ObReferenceObjectByHandle': '02',
    'ObDereferenceObject': '0',
    'ObOpenObjectByPointer': '01',
    'ObLookupThreadByThreadId': '01',
    'ExCreateThread': '0123456',
    'ExTerminateThread': '0',
    'NtResumeThread': '01',
    'NtSuspendThread': '01',
    'KeResumeThread': '0',
    'KeSetAffinityThread': '012',
    'KeSetBasePriorityThread': '01',
    'KeQueryBasePriorityThread': '0',
    'RtlImageXexHeaderField': '01',
    'XexGetModuleHandle': '01',
    'XexLoadImage': '03',
    'XexUnloadImage': '0',
    'XexGetProcedureAddress': '012',
    'XexCheckExecutablePrivilege': '0',
    'ObOpenObjectByName': '03',
    'NtProtectVirtualMemory': '01234',
    'XexGetModuleSection': '0123',
    'XexUnloadImageAndExitThread': '1',
    'NtQueueApcThread': '01234',
    'ExAllocatePoolWithTag': '0',
    'ExFreePool': '0',
    'MmAllocatePhysicalMemory': '12',
    'RtlCompareMemory': '012',
    'RtlInitAnsiString': '01',
    'RtlMultiByteToUnicodeN': '01234',
    'RtlUnicodeToMultiByteN': '01234',
    'RtlNtStatusToDosError': '0',
    'RtlTimeFieldsToTime': '01',
    'RtlTimeToTimeFields': '01',
}
# The game's timebase is derived from the focus-aware Windows clock at 50 MHz.
# A raw QueryPerformanceFrequency result here would change gameplay speed.
CONSTANTS = {140: 1, 167: 0, 206: 0, 207: 0, 224: 50_000_000, 232: 0,
             243: 0, 254: 0, 257: 0, 261: 0, 262: 0, 276: 0}
EXCEPTIONS = {'KeBugCheck', 'KeBugCheckEx', 'RtlRaiseException', 'RtlUnwind', '__C_specific_handler'}
FORMATS = {'sprintf': '01', 'DbgPrint': '0', '_vsnprintf': '0123', 'vsprintf': '012'}
# These functions can run a title callback or log a complete stack before
# returning. Leave the caller's saved r3 intact across their scalar calls.
REENTRANT = {'NtWaitForSingleObjectEx', 'NtWaitForMultipleObjectsEx',
             'KeWaitForSingleObject', 'KeWaitForMultipleObjects', 'KeDelayExecutionThread',
             'ExTerminateThread', 'XexUnloadImageAndExitThread', 'HalReturnToFirmware'}

# Where the host implementation already exists, call it straight from the
# generated title. Check the original body before substituting the expression.
BYPASS = {
    'ObDereferenceObject': (
        'ReleaseHandleAddress(a[0]); return 0;',
        'namespace kernel { void ReleaseHandleAddress(uint32_t); }',
        '(::kernel::ReleaseHandleAddress(a[0]), 0u)'),
    'MmAllocatePhysicalMemoryEx': (
        'return mem::AllocPhysical(a[1], a[2], a[3], a[4], a[5]);',
        'namespace mem { uint32_t AllocPhysical(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t); }',
        '::mem::AllocPhysical(a[1], a[2], a[3], a[4], a[5])'),
    'MmAllocatePhysicalMemory': (
        'return mem::AllocPhysical(a[1],a[2],0,UINT32_MAX,0);',
        'namespace mem { uint32_t AllocPhysical(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t); }',
        '::mem::AllocPhysical(a[1], a[2], 0u, 0xFFFFFFFFu, 0u)'),
    'MmFreePhysicalMemory': (
        'mem::FreePhysical(a[1]); return 0;',
        'namespace mem { void FreePhysical(uint32_t); }',
        '(::mem::FreePhysical(a[1]), 0u)'),
    'MmGetPhysicalAddress': (
        'return mem::PhysicalFromVirtual(a[0]);',
        'namespace mem { uint32_t PhysicalFromVirtual(uint32_t); }',
        '::mem::PhysicalFromVirtual(a[0])'),
    'MmQueryAllocationSize': (
        'return mem::AllocationSize(a[0]);',
        'namespace mem { uint32_t AllocationSize(uint32_t); }',
        '::mem::AllocationSize(a[0])'),
    'NtClose': (
        'return CloseHandle(a[0]) ? kSuccess : kInvalidHandle;',
        'namespace kernel { bool CloseHandle(uint32_t); }',
        '(::kernel::CloseHandle(a[0]) ? 0u : 0xC0000008u)'),
}

# These two reviewed translation units have column-zero function braces.
# Separate the one-line form to avoid eating intervening namespace blocks.
API = re.compile(r'^GAMMA_LINKED_API\(::kernel::Library::Kernel,(0x[0-9A-Fa-f]+),(\w+)\)'
                 r'[ \t]*\{([^\n]*\}$|[^\n]*\n.*?^\}$)', re.M | re.S)
ARG = re.compile(r'\ba\[(\d+)\]')
CALL = re.compile(r'\bGammaApi_(\w+)\(ctx, base\)')
DECL = re.compile(r'^extern "C" void GammaApi_(\w+)\(PPCContext&,uint8_t\*\);\n', re.M)


def _word(index):
    return 'ctx.r[' + str(3 + int(index)) + ']'


def _low(index):
    return 'uint32_t(' + _word(index) + ')'


def _body(name, body, one):
    if name == 'KeDelayExecutionThread':
        if 'RunApcs(*t)' not in body or 'ToDeadline(interval)' not in body:
            raise RuntimeError('Unexpected USA delay implementation')
        return '\n    return gamma_system::delay((a[1] & 0xFFu) != 0, int64_t(R64(a[2])));\n'
    if name == 'RtlCompareMemory':
        first = body.index('    uint32_t offset=0;')
        return body[:first] + '    return gamma_system::prefix(x, y, size);\n'
    # Windows rejects pre-1601 and invalid dates. Keep the original result
    # and normalization in those cases, including zero-filled saved fields.
    if name == 'RtlTimeFieldsToTime':
        return '\n    if (gamma_system::packDate(a[0], a[1])) return 1;' + body
    if name == 'RtlTimeToTimeFields':
        marker = '    int64_t t = int64_t(R64(a[0]));'
        return one(body, marker, marker + '\n    if (gamma_system::unpackDate(uint64_t(t), a[1])) return 0;')
    return body


def _format_inputs(text, include, one):
    first = text.index('// Variadic arguments fill 8 byte slots')
    end = text.index('std::string ReadWide(', first)
    text = text[:first] + include + '\n' + text[end:]
    text = one(text, 'GuestArgs& args', 'FormatValues& args')
    text = one(text, 'GuestArgs args', 'FormatValues args')
    # This additional export is addressable by name but not in the USA list.
    words = ', '.join(_word(i) for i in range(8))
    return one(text, 'GuestArgs(ctx, a[2], true), true',
               '(a[2] ? FormatValues(a[2]) : FormatValues(uint32_t(ctx.r[1])+0x50u, {'
               + words + '})), true')


def _typed(name, body, one):
    """Produce the function, declarations and caller expression from one spec."""
    fields = SCALARS.get(name, FORMATS.get(name, ''))
    actual = ''.join(sorted(set(ARG.findall(body))))
    if actual != fields:
        raise RuntimeError(f'Unreviewed argument positions for {name}: {actual}, expected {fields}')
    args = [('uint32_t arg' + i, _low(i)) for i in fields]
    return_type = 'uint64_t' if name in ('sprintf', 'vsprintf') else 'uint32_t'
    declarations, functions = [], []

    def emit(suffix, parameters, code):
        if re.search(r'\b(ctx|GuestArgs|PPCContext|Args)\b|\ba\[', code):
            raise RuntimeError('CPU frame escaped into direct function ' + name)
        symbol = 'GammaSystem_' + name + suffix
        sig = f'extern "C" {return_type} {symbol}(' + ', '.join(a for a, _ in parameters) + ')'
        declarations.append(sig + ';')
        functions.append(sig + ' {' + code + '}')
        return symbol + '(' + ', '.join(v for _, v in parameters) + ')'

    if name == 'DbgBreakPoint':
        args = [('uint32_t caller', 'uint32_t(ctx.lr)')]
        body = one(body, 'uint32_t(ctx.lr)', 'caller')
    body = ARG.sub(lambda m: 'arg' + m[1], body)
    if name in FORMATS:
        def variadic(first):
            words = [('uint64_t w' + str(i), _word(i)) for i in range(first, 8)]
            values = ', '.join('w' + str(i) for i in range(first, 8))
            return words + [('uint32_t stack', 'uint32_t(ctx.r[1])+0x50u')], 'FormatValues(stack, {' + values + '})'

        if name in ('sprintf', 'DbgPrint'):
            extra, values = variadic(len(fields))
            args.extend(extra)
            body = one(body, f'GuestArgs(ctx, {len(fields)})', values)
        else:
            # Valid va_lists take a single memory address. Legacy callers
            # with a null list consumed all eight words and the stack tail.
            last = fields[-1]
            old = 'GuestArgs(ctx, arg' + last + ', true)'
            extra, values = variadic(0)
            fallback = one(body, old, values)
            for i in fields:
                fallback = fallback.replace('arg' + i, 'uint32_t(w' + i + ')')
            null_call = emit('_null', extra, fallback)
            normal = emit('', args, one(body, old, 'FormatValues(arg' + last + ')'))
            result = '(' + _low(last) + ' ? ' + normal + ' : ' + null_call + ')'
            return '\n'.join(functions), '\n'.join(declarations), result
    result = emit('', args, body)
    return '\n'.join(functions), '\n'.join(declarations), result


def _implementation(name, slot, body, one):
    flat = ' '.join(body.split())
    if slot in CONSTANTS:
        if flat != 'return ' + str(CONSTANTS[slot]) + ';':
            raise RuntimeError('Fixed system operation now has side effects: ' + name)
        return '', '', str(CONSTANTS[slot]) + 'u'
    if name == 'ObDereferenceObject' and flat == 'return 0;':
        # The optional pre-memory build has no references to retire.
        return '', '', '0u'
    if name in BYPASS:
        expected, declaration, expression = BYPASS[name]
        if flat != expected:
            raise RuntimeError('Direct Windows target changed: ' + name)
        return '', declaration, ARG.sub(lambda m: _low(m[1]), expression)
    if name not in SCALARS and name not in FORMATS and name != 'DbgBreakPoint':
        raise RuntimeError('Unreviewed kernel service: ' + name)
    return _typed(name, _body(name, body, one), one)


def _providers(here, jobs, source, put, one):
    contract = json.loads(source(here / 'desktop_services.json'))
    slots = {name: (i, ordinal) for i, (library, ordinal, name) in enumerate(contract)
             if library == 'xboxkrnl.exe'}
    targets = {}
    exceptions = set()
    for module, extra in [('kernel/xboxkrnl', 'win'), ('kernel/rtl', 'clock')]:
        unit = source(jobs[module])
        if module == 'kernel/rtl':
            unit = _format_inputs(unit, source(here / 'next/system_pc_format.inc'), one)
        marker = '#include "kernel/exports.h"'
        unit = one(unit, marker, marker + '\n' + source(here / ('next/system_pc_' + extra + '.inc')))

        def publish(match):
            ordinal, name, block = match.groups()
            slot, expected = slots[name]
            if int(ordinal, 0) != expected or name in targets:
                raise RuntimeError('Service ordinal mismatch at ' + name)
            if name in EXCEPTIONS:
                exceptions.add(name)
                return match[0]
            code, declaration, result = _implementation(name, slot, block[:-1], one)
            targets[name] = slot, declaration, result
            # The export registry is used only for addresses obtained as data.
            # Both paths reach the very same Windows code and return bit pattern.
            return (code + '\nstatic void byAddress_' + name + '(PPCContext& ctx, uint8_t*) {\n'
                    '    ctx.r[3] = ' + result + ';\n}\n'
                    'static const bool registered_' + name + ' = '
                    '(RegisterExport(Library::Kernel, ' + ordinal + ', byAddress_' + name + '), true);')

        unit = API.sub(publish, unit)
        jobs[module] = put('system_pc_' + module.split('/')[1] + '.cpp', unit)
    if exceptions != EXCEPTIONS or len(targets) != 82:
        raise RuntimeError(f'Unexpected USA providers: {len(targets)} direct, {exceptions} traps')
    return targets


def _unit(text, targets, hits):
    declarations, parts = set(), []
    start = 0
    for m in CALL.finditer(text):
        name = m[1]
        if name not in targets:
            continue
        slot, declaration, result = targets[name]
        if declaration:
            declarations.add(declaration)
        hits[slot] += 1
        # The previous ABI saved r3 only to read it back in the callee. For
        # a non-reentrant scalar call consume the live local value instead.
        # Keep every other published value and the original reload boundary.
        line = text.rfind('\n', start, m.start()) + 1
        line = max(line, start)
        prefix = text[line:m.start()]
        if name not in REENTRANT:
            for reg in re.findall(r'ctx\.r\[(\d+)\] = r\1; ', prefix):
                result = result.replace('ctx.r[' + reg + ']', 'r' + reg)
            prefix = prefix.replace('ctx.r[3] = r3; ', '', 1)
        parts.extend((text[start:line], prefix, 'ctx.r[3] = ', result))
        start = m.end()
    parts.append(text[start:])
    text = DECL.sub(lambda m: '' if m[1] in targets else m[0], ''.join(parts))
    if declarations:
        text = '#include <cstdint>\n' + '\n'.join(sorted(declarations)) + '\n' + text
    return text


def adapt(here, root, jobs, source, put, one):
    targets = _providers(here, jobs, source, put, one)
    tree = root / 'source/xexrecomp_port/generated/game'
    hits = Counter()
    units = 0
    for i in range(128):
        key = 'ppc' + str(i)
        if key not in jobs:
            continue  # desktop_link publishes every unit containing an import.
        text = source(jobs.get(key, tree / f'ppc_recomp.{i}.cpp'))
        if 'GammaApi_' not in text:
            continue
        updated = _unit(text, targets, hits)
        if updated == text:
            continue
        jobs[key] = put(f'system_pc_unit_{i}.cpp', updated)
        units += 1
    if set(hits) != {slot for slot, _, _ in targets.values()}:
        raise RuntimeError('Missing USA system calls in the linked units')
    folded = sum(hits[i] for i in CONSTANTS)
    print(f'PC system: {len(hits)} direct services at {sum(hits.values())} sites in {units} units, '
          f'{folded} fixed results inline, {len(EXCEPTIONS)} frame-dependent exceptions', flush=True)
    return dict(hits)
