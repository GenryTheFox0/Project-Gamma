"""Use after desktop_link and next.memory_objects, before next.offline."""

_API = '''
namespace mem {
uint8_t* AllocateSystemStorage(size_t bytes, size_t alignment);
void ReleaseSystemStorage(uint8_t* data);
uint32_t SystemAddress(const uint8_t* data);
}
'''


def adapt(here, jobs, source, put, one):
    def replace_section(text, start, stop, new):
        begin = text.index(start)
        end = text.index(stop, begin)
        return one(text, text[begin:end], new.rstrip() + '\n\n')

    memory = source(jobs['kernel/memory'])
    # Map the arenas inside the reviewed Windows address layout. Only the
    # original compiler-facing physical views and stack/data windows remain.
    memory = replace_section(memory, '// physical memory is committed as it is handed out',
                             'static uint8_t* Reserve() {', '')
    memory = one(memory, 'static void EnsureRanges();', 'static void InitHostPools(uint8_t*);')
    memory = one(memory, '        try { EnsureRanges(); }', '        try { InitHostPools(b); }')
    memory = replace_section(memory, '// first fit allocator over a guest range',
                             '// Embedded inside namespace mem, in place of Reservation',
                             source(here/'next/host64_pool.inc'))
    memory = replace_section(memory, 'uint32_t AllocPhysical(uint32_t size, uint32_t protect,',
                             '// One private Windows reservation per translated stack',
                             source(here/'next/host64_storage.inc'))
    memory = one(memory, '    EnsureRanges();\n    const uint32_t first = base &',
                 '    if (!g_base) return false;\n    const uint32_t first = base &')
    memory = one(memory, '    EnsureRanges();\n    if (!size || base >= kLargeEnd)',
                 '    if (!g_base || !size || base >= kLargeEnd)')
    memory = one(memory, '''    if (InPhysical(va)) return g_physical.SizeOf(PhysicalFromVirtual(va));
    if (uint32_t s = g_system.SizeOf(va)) return s;''', '''    if (!g_base) return 0;
    if (InPhysical(va)) return uint32_t(pcPhysical.size(CanonicalView(va)));
    if (va >= kSystemBase && va < kSystemLimit) return uint32_t(pcSystem.size(g_base + va));''')
    memory = one(memory, 'g_physical.Used() / kPage', 'pcPhysical.bytes() / kPage')
    memory = one(memory, 'g_system.Used() / kPage', 'pcSystem.bytes() / kPage')
    if any(old in memory for old in ('class Ranges', 'g_system.', 'g_physical.', 'EnsureRanges(', 'CommitPhysical(')):
        raise RuntimeError('Unexpected 32-bit pool bookkeeping remains')
    jobs['kernel/memory'] = put('host64_memory.cpp', memory)

    def api(key, include):
        text = source(jobs[key])
        marker = '#include "' + include + '"'
        return one(text, marker, marker + '\n' + _API)

    # The thread sees only its published PCR, KTHREAD and TLS addresses.
    # Allocate and seed the three independent, aligned blocks as host spans.
    threads = api('kernel/threads', 'kernel/kernel.h')
    threads = one(threads, '''uint32_t g_tls_raw = 0;
uint32_t g_tls_raw_size = 0;
uint32_t g_tls_size = 0;''', '''const uint8_t* tlsSource = nullptr;
size_t tlsCopied = 0, tlsSize = 0;''')
    threads = one(threads, '''    g_tls_raw = raw_data;
    g_tls_raw_size = std::min(raw_size, data_size);
    g_tls_size = data_size;''', '''    tlsCopied = std::min(raw_size, data_size);
    tlsSize = data_size;
    tlsSource = raw_data && uint64_t(raw_data)+tlsCopied <= 0x100000000ull
                ? static_cast<const uint8_t*>(HostPtr(raw_data)) : nullptr;''')
    threads = replace_section(threads, 'uint32_t NewTlsBlock() {', 'void ReleaseUnstarted(Thread& t)', '')
    threads = replace_section(threads, '    t.pcr = mem::AllocSystem(kPcrSize, 64);',
                              'void InitContext(Thread& t, PPCContext& ctx)', '''    if (tlsCopied && !tlsSource) return false;
    auto* pcr = mem::AllocateSystemStorage(kPcrSize, 64);
    auto* thread = pcr ? mem::AllocateSystemStorage(kKthreadSize, 64) : nullptr;
    auto* tls = thread && tlsSize ? mem::AllocateSystemStorage(tlsSize, 16) : nullptr;
    if (!thread || (tlsSize && !tls)) {
        mem::ReleaseSystemStorage(thread);
        mem::ReleaseSystemStorage(pcr);
        return false;
    }
    if (tlsCopied) std::memcpy(tls, tlsSource, tlsCopied);
    t.pcr = mem::SystemAddress(pcr);
    t.kthread = mem::SystemAddress(thread);
    t.tls = mem::SystemAddress(tls);
    ppc_st32(pcr + kPcrTls, t.tls);
    ppc_st32(pcr + kPcrCurrentThread, t.kthread);
    pcr[kPcrProcessor] = t.processor;
    thread[0] = kThreadObject;
    ppc_st32(thread + kKthreadId, t.id);
    return true;
}''')
    jobs['kernel/threads'] = put('host64_threads.cpp', threads)

    objects = api('kernel/objects', 'kernel/exports.h')
    objects = one(objects, '''        const auto bytes = owned ? uint32_t(owned->words) * 4 : 32u;
        const uint32_t body = mem::AllocSystem(bytes);
        if (!body) return kNoMemory;
        // AllocSystem zeroes the new backing. Snapshot the CURRENT signal''',
                  '''        const auto bytes = owned ? size_t(owned->words) * 4 : size_t(32);
        auto* body = mem::AllocateSystemStorage(bytes, 16);
        if (!body) return kNoMemory;
        // The native block starts zeroed. Snapshot the CURRENT signal''')
    objects = one(objects, '''            W8(body, owned->header_type);
            W8(body+2, owned->words);
            W32(body+kHeaderSignal, uint32_t(owned->signal));
            if (owned->type == ObjType::Semaphore) W32(body+kSemaphoreLimit, uint32_t(owned->limit));''',
                  '''            body[0] = owned->header_type;
            body[2] = owned->words;
            ppc_st32(body+kHeaderSignal, uint32_t(owned->signal));
            if (owned->type == ObjType::Semaphore) ppc_st32(body+kSemaphoreLimit, uint32_t(owned->limit));''')
    objects = one(objects, '            Bind(object, body);',
                  '            Bind(object, mem::SystemAddress(body));')
    objects = one(objects, '            mem::FreeSystem(body);', '            mem::ReleaseSystemStorage(body);')
    jobs['kernel/objects'] = put('host64_objects.cpp', objects)

    kernel = api('kernel/xboxkrnl', 'kernel/exports.h')
    kernel = replace_section(kernel, 'void PutTitleModule(const gamma_data::DesktopTitle& img) {',
                             '}  // namespace\n\nbool WindowsTitleReady()', '''void PutTitleModule(const gamma_data::DesktopTitle& img) {
    auto* record = mem::AllocateSystemStorage(img.id.size(), 16);
    if (!record) return;
    auto* module = mem::AllocateSystemStorage(kLdrSize, 16);
    if (!module) { mem::ReleaseSystemStorage(record); return; }
    std::memcpy(record, img.id.data(), img.id.size());
    g_execution_record = mem::SystemAddress(record);
    g_title_module = mem::SystemAddress(module);
    ppc_st32(module + kLdrDllBase, img.base);
    ppc_st32(module + kLdrImageSize, img.length);
    ppc_st32(module + kLdrXexHeaderBase, g_execution_record);
    W32(kdata_XexExecutableModuleHandle, g_title_module);
}''')
    jobs['kernel/xboxkrnl'] = put('host64_system.cpp', kernel)
