"""Handle-only Windows dispatcher objects. Apply after desktop_link.apply."""

DECLARATIONS = '''
namespace kernel {
ObjectRef NewHandleObject(ObjType, uint8_t header_type, uint8_t words);
uint32_t ReferenceHandleAddress(const ObjectRef&, uint32_t& result, bool session);
void ReleaseHandleAddress(uint32_t address);
}
'''


def adapt(here, jobs, source, put, one):
    table = source(jobs['kernel/objects'])
    kernel = source(jobs['kernel/xboxkrnl'])
    xam = source(jobs['xam/xam'])
    for text, marker in ((kernel, '0x110,ObReferenceObjectByHandle'),
                         (table, '0xE2,NtPulseEvent'), (xam, '0x317,XamSessionRefObjByHandle')):
        if text.count(marker) != 1 or '#define GAMMA_LINKED_API' not in text:
            raise RuntimeError('Apply memory_objects after the reviewed desktop_link overlay: ' + marker)

    start = table.index('uint32_t NewHandle(ObjectRef obj) {')
    stop = table.index('uint32_t DuplicateHandle(', start)
    table = one(table, table[start:stop], source(here/'next/memory_objects.inc') + '\n\n')
    kernel = one(kernel, '#include "kernel/exports.h"', '#include "kernel/exports.h"\n' + DECLARATIONS)
    xam = one(xam, '#include "xam/xam.h"', '#include "xam/xam.h"\n' + DECLARATIONS)

    # NtCreate* returns a handle. No client can read a 32-bit header until
    # it has obtained an object pointer explicitly.
    kernel = one(kernel, '''// a new named or unnamed object with its guest body, or the existing one of that name
uint32_t Publish(ObjectRef o, uint32_t body, const std::string& name, uint32_t handle_out) {
    Bind(o, body);''', '''// Only the handle and optional name are published on creation.
uint32_t Publish(ObjectRef o, const std::string& name, uint32_t handle_out) {''')
    for kind, code, words, body in (
        ('Event', 'uint8_t(a[2])', 4, '''    uint32_t body = mem::AllocSystem(16);
    InitHeader(body, uint8_t(a[2]), 4, o->signal);'''),
        ('Mutant', 'kMutantObject', 8, '''    uint32_t body = mem::AllocSystem(32);
    InitHeader(body, kMutantObject, 8, o->signal);'''),
        ('Semaphore', 'kSemaphoreObject', 5, '''    uint32_t body = mem::AllocSystem(20);
    InitHeader(body, kSemaphoreObject, 5, count);
    W32(body + kSemaphoreLimit, uint32_t(limit));'''),
        ('Timer', 'uint8_t(kNotificationTimer + (a[2] ? 1 : 0))', 10, '''    uint32_t body = mem::AllocSystem(kTimerBytes);
    InitHeader(body, uint8_t(kNotificationTimer + (a[2] ? 1 : 0)), kTimerBytes / 4, 0);'''),
    ):
        marker = ',NtCreate' + kind + ') {'
        kernel = one(kernel, marker, marker + '\n    if (!a[0]) return kInvalidParameter;')
        kernel = one(kernel, '    auto o = std::make_shared<Object>(ObjType::' + kind + ');',
                     f'    auto o = NewHandleObject(ObjType::{kind}, {code}, {words});\n'
                     '    if (!o) return kNoMemory;')
        kernel = one(kernel, body + '\n    return Publish(o, body, name, a[0]);',
                     '    return Publish(o, name, a[0]);')
    kernel = one(kernel, '    constexpr uint32_t kTimerBytes = 0x28;\n', '')
    kernel = one(kernel, '''    if (!o->guest) Bind(o, mem::AllocSystem(32));
    W32(a[2], o->guest);''', '''    if (!a[2]) return kInvalidParameter;
    uint32_t address = 0;
    if (const auto status = ReferenceHandleAddress(o, address, false)) return status;
    W32(a[2], address);''')
    kernel = one(kernel, '0x105,ObDereferenceObject) { return 0; }',
                 '0x105,ObDereferenceObject) { ReleaseHandleAddress(a[0]); return 0; }')
    xam = one(xam, '''    auto o = std::make_shared<Object>(ObjType::Other);
    Bind(o, mem::AllocSystem(16));''', '''    if (!a[0]) return kErrorInvalidParameter;
    auto o = NewHandleObject(ObjType::Other, 0, 4);
    if (!o) return kErrorFunctionFailed;''')
    xam = one(xam, '    W32(a[1], o->guest);', '''    if (!a[1]) return kErrorInvalidParameter;
    uint32_t address = 0;
    if (const auto status = ReferenceHandleAddress(o, address, true)) return status;
    W32(a[1], address);''')
    jobs['kernel/objects'] = put('memory_objects.cpp', table)
    jobs['kernel/xboxkrnl'] = put('memory_system.cpp', kernel)
    jobs['xam/xam'] = put('memory_sessions.cpp', xam)
