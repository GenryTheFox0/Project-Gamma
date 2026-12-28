"""Use real Windows private allocations at the addresses baked into the title."""


def adapt(here, objects, source, put, one):
    memory = '#include <array>\n#include <bitset>\n#include <new>\n#include <utility>\n' + source(objects['kernel/memory'])

    def replace_section(text, start, stop, new):
        begin = text.index(start)
        end = text.index(stop, begin)
        return one(text, text[begin:end], new.rstrip() + '\n\n')

    # Keep physical aliases, write-watch accounting and the ABI system pool.
    # Windows owns each virtual allocation and translated stack.
    memory = replace_section(memory, '// the last size bytes of the 4 KB window',
                             '// physical memory is committed as it is handed out',
                             source(here/'host_addresses.inc'))
    memory = replace_section(memory, 'static uint8_t* Reserve() {', '// commit maps, one byte per 4 KB page:',
                             source(here/'host_addresses.setup.inc'))
    memory = replace_section(memory, '// commit maps, one byte per 4 KB page:',
                             '// first fit allocator over a guest range',
                             source(here/'host_addresses.pages.inc'))
    memory = replace_section(memory, 'static Ranges g_stacks;', 'static bool g_ranges_ready', '')
    memory = replace_section(memory, 'struct Reservation {', 'static void EnsureRanges() {', '')
    memory = one(memory, '    g_ranges_ready = true;\n', '')
    memory = one(memory, '''    g_stacks.Init(kStackBase, kStackEnd - kStackBase);
    g_virtual.Init(kVirtualBase, kVirtualEnd - kVirtualBase);
    g_large.Init(kLargeBase, kLargeEnd - kLargeBase);
    Commit(kKernelDataBase, kKernelDataSize);''', '    g_ranges_ready = true;')
    memory = replace_section(memory, 'static Ranges& SpaceOf(', '// the page size a physical allocation',
                             source(here/'host_addresses.hpp'))
    memory = replace_section(memory, 'uint32_t AllocStack(uint32_t size) {', 'uint32_t AllocationSize(',
                             source(here/'host_addresses.stacks.inc'))
    memory = one(memory, '    size = std::max((size + 15) & ~15u, 16u);',
                 '    if (size > kSystemEnd-kSystemBase) return 0;\n    size = std::max((size + 15) & ~15u, 16u);')
    memory = one(memory, '    if (!a || !Commit(a, size)) return 0;', '''    if (!a) return 0;
    if (!Commit(a, size)) { g_system.Free(a); return 0; }''')
    memory = one(memory, '    uint32_t page = PhysicalPage(protect);',
                 '    if (size > kPhysicalSize || align > kPhysicalSize) return 0;\n    uint32_t page = PhysicalPage(protect);')
    memory = one(memory, '    for (uint32_t p = pa; p < pa + size; p += kPage) g_physical_committed[p >> 12] = 1;\n', '')
    memory = one(memory, '        if (!g_physical_committed[p]) return false;',
                 '        if (!IsCommitted(kPhysical64k + p*kPage)) return false;')
    memory = one(memory, 'static std::vector<uint8_t> g_watched(kPhysicalSize / kPage, 0);',
                 'static std::bitset<kPhysicalSize / kPage> g_watched;')
    memory = one(memory, 'static std::vector<std::atomic<uint32_t>> g_page_writes(kPhysicalSize / kPage);',
                 'static std::array<std::atomic<uint32_t>, kPhysicalSize / kPage> g_page_writes{};')
    memory = one(memory, '''    uint32_t start;
    if (Reservation* r = FindReservation(va, &start)) return r->size - (va - start);
    return 0;''', '''    return NativeAllocationRemaining(va);''')
    memory = one(memory, '    uint64_t committed = g_committed_pages;',
                 '    uint64_t committed = pcVirtualPages + pcImageBytes / kPage;')
    objects['kernel/memory'] = put('pc_host_addresses.cpp', memory)
    if 'kernel/xboxkrnl' in objects:
        kernel = source(objects['kernel/xboxkrnl'])
        kernel = one(kernel, 'KERNEL_EXPORT(0xC4, MmQueryAddressProtect) { return 4; }  // PAGE_READWRITE',
                     '''KERNEL_EXPORT(0xC4, MmQueryAddressProtect) {
    // A renderer's read-only physical page watch is private to the host.
    if (a[0] >= mem::kLargeEnd) return 4;
    mem::RegionInfo info{};
    return mem::QueryVirtual(a[0], info) ? info.protect : 0u;
}''')
        objects['kernel/xboxkrnl'] = put('pc_host_system.cpp', kernel)
    if 'kernel/boot' in objects:
        _checked_start(objects, source, put, one)


def _checked_start(objects, source, put, one):
    """Reject partial startup before a caller sees a null ABI address."""
    boot = source(objects['kernel/boot'])
    boot = one(boot, '#include "title_descriptor.hpp"', '''#include "title_descriptor.hpp"
namespace mem { bool PrepareNativeImage(uint32_t, uint32_t); }''')
    boot = one(boot, 'bool BootWindows(const std::string& game_dir,const std::string& data_dir) {',
               '''bool WindowsTitleReady();
bool StartPcThread(ThreadRef);
bool BootWindows(const std::string& game_dir,const std::string& data_dir) try {''')
    boot = one(boot, '    mem::ReserveImage(img.base,len);',
               '    if (!mem::PrepareNativeImage(img.base,len)) return false;')
    boot = one(boot, '    SetupWindowsServices(img);', '''    SetupWindowsServices(img);
    if (!WindowsTitleReady()) { LOGE("PC memory: title records unavailable"); return false; }''')
    boot = one(boot, '''    StartThread(CreateThread(start));
    return true;
}''', '''    if (!StartPcThread(CreateThread(start))) {
        LOGE("PC memory: main thread unavailable");
        return false;
    }
    return true;
} catch (const std::bad_alloc&) {
    LOGE("PC memory: out of storage while starting the title");
    return false;
}''')
    objects['kernel/boot'] = put('pc_host_boot.cpp', boot)

    system = source(objects['kernel/xboxkrnl'])
    system = one(system, '    std::memcpy(HostPtr(g_execution_record), img.id.data(), img.id.size());',
                 '''    if (!g_execution_record) return;
    std::memcpy(HostPtr(g_execution_record), img.id.data(), img.id.size());''')
    system = one(system, '    g_title_module = mem::AllocSystem(kLdrSize, 16);',
                 '''    g_title_module = mem::AllocSystem(kLdrSize, 16);
    if (!g_title_module) {
        mem::FreeSystem(g_execution_record);
        g_execution_record = 0;
        return;
    }''')
    system = one(system, 'void SetupWindowsServices(const gamma_data::DesktopTitle& img) {',
                 '''bool WindowsTitleReady() { return g_execution_record && g_title_module; }
bool StartPcThread(ThreadRef);
void SetupWindowsServices(const gamma_data::DesktopTitle& img) {''')
    system = one(system, '''    ThreadRef t = CreateThread(start);
    if (a[0]) W32(a[0], (a[6] & kReturnKthread) ? t->kthread : NewHandle(t));
    if (a[2]) W32(a[2], t->id);
    StartThread(t);''', '''    ThreadRef t = CreateThread(start);
    if (!t) return kNoMemory;
    const uint32_t handle = (a[0] && !(a[6] & kReturnKthread)) ? NewHandle(t) : 0;
    if (a[0]) W32(a[0], handle ? handle : t->kthread);
    if (a[2]) W32(a[2], t->id);
    if (!StartPcThread(t)) {
        if (handle) CloseHandle(handle);
        if (a[0]) W32(a[0], 0);
        if (a[2]) W32(a[2], 0);
        return kNoMemory;
    }''')
    objects['kernel/xboxkrnl'] = put('pc_host_system.cpp', system)

    # Bind() retains a strong reference by guest address. A failed launch
    # has no future consumer and must drop only its own entry before reuse.
    table = source(objects['kernel/objects'])
    table = one(table, 'ObjectRef FromPointer(uint32_t guest) {', '''void ForgetUnstartedThread(Thread* thread) {
    std::lock_guard<std::mutex> lock(g_ptr_lock);
    auto it = g_by_ptr.find(thread->kthread);
    if (it != g_by_ptr.end() && it->second.obj.get() == thread) g_by_ptr.erase(it);
}

ObjectRef FromPointer(uint32_t guest) {''')
    objects['kernel/objects'] = put('pc_host_objects.cpp', table)

    threads = source(objects['kernel/threads'])
    threads = one(threads, 'namespace kernel {', 'namespace kernel {\nvoid ForgetUnstartedThread(Thread*);')
    threads = one(threads, 'void SetupGuestBlocks(Thread& t, uint32_t stack_size) {', '''void ReleaseUnstarted(Thread& t) {
    if (t.guest) ForgetUnstartedThread(&t);
    if (t.tls) mem::FreeSystem(t.tls);
    if (t.kthread) mem::FreeSystem(t.kthread);
    if (t.pcr) mem::FreeSystem(t.pcr);
    if (t.stack_top) mem::FreeStack(t.stack_top);
}

bool SetupGuestBlocks(Thread& t, uint32_t stack_size) {''')
    threads = one(threads, '    t.stack_top = mem::AllocStack(t.stack_size);',
                  '    t.stack_top = mem::AllocStack(t.stack_size);\n    if (!t.stack_top) return false;')
    threads = one(threads, '    t.tls = NewTlsBlock();', '''    if (!t.pcr || !t.kthread) return false;
    t.tls = NewTlsBlock();
    if (g_tls_size && !t.tls) return false;''')
    threads = one(threads, '    W32(t.kthread + kKthreadId, t.id);',
                  '    W32(t.kthread + kKthreadId, t.id);\n    return true;')
    threads = one(threads, '''    auto t = std::make_shared<Thread>();
    t->id = g_next_id.fetch_add(4);
    t->processor = processor;
    SetupGuestBlocks(*t, stack_size);
    Bind(t, t->kthread);
    return t;''', '''    ThreadRef t;
    try {
        t = std::make_shared<Thread>();
        t->id = g_next_id.fetch_add(4);
        t->processor = processor;
        if (SetupGuestBlocks(*t, stack_size)) {
            Bind(t, t->kthread);
            return t;
        }
    } catch (const std::bad_alloc&) {}
    if (t) ReleaseUnstarted(*t);
    return {};''')
    threads = one(threads, '''    if (start.suspended) t->suspend = 1;
    std::lock_guard<std::mutex> lock(g_start_lock);
    g_start[t.get()] = start;
    return t;''', '''    if (!t) return {};
    if (start.suspended) t->suspend = 1;
    try {
        std::lock_guard<std::mutex> lock(g_start_lock);
        g_start[t.get()] = start;
        return t;
    } catch (const std::bad_alloc&) {
        ReleaseUnstarted(*t);
        return {};
    }''')
    threads = one(threads, 'void Spawn(std::function<void()> fn) {', 'bool Spawn(std::function<void()> fn) {')
    threads = one(threads, '    if (h) ::CloseHandle(h);',
                  '    if (!h) { delete f; return false; }\n    ::CloseHandle(h);')
    threads = one(threads, '    pthread_attr_destroy(&attr);\n#endif\n}',
                  '    pthread_attr_destroy(&attr);\n#endif\n    return true;\n}')
    threads = one(threads, '''void StartThread(ThreadRef t) {
    Register(t);
    Spawn([t] {''', '''bool StartPcThread(ThreadRef t) {
    if (!t) return false;
    try {
        Register(t);
        if (Spawn([t] {''')
    threads = one(threads, '''        t_current.reset();
    });
}

void StartHostThread''', '''        t_current.reset();
        })) return true;
    } catch (const std::bad_alloc&) {}
    Unregister(t.get());
    {
        std::lock_guard<std::mutex> lock(g_start_lock);
        g_start.erase(t.get());
    }
    ReleaseUnstarted(*t);
    return false;
}

void StartThread(ThreadRef t) {
    if (!StartPcThread(t)) LOGE("PC memory: thread launch failed");
}

void StartHostThread''')
    threads = one(threads, '''    std::string n = name;
    Spawn([t, fn, n] {''', '''    if (!t) { LOGE("PC memory: no stack for %s", name); return; }
    try {
        std::string n = name;
        if (Spawn([t, fn, n] {''')
    threads = one(threads, '''        fn(ctx);
        t_current.reset();
    });''', '''        fn(ctx);
        t->ctx = nullptr;
        mem::FreeStack(t->stack_top);
        t_current.reset();
        })) return;
    } catch (const std::bad_alloc&) {}
    ReleaseUnstarted(*t);
    LOGE("PC memory: cannot create host thread for %s", name);''')
    objects['kernel/threads'] = put('pc_host_threads.cpp', threads)
