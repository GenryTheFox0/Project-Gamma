// Host handle owners. Inserted into kernel/objects.cpp. The C++ dispatcher
// object is authoritative. Only an explicit pointer request creates a
// 32-bit view in the title address space.
namespace {
struct HandleObject final : Object {
    const uint8_t header_type;
    const uint8_t words;
    std::atomic<uint32_t> handles{0};
    uint32_t references = 0; // protected by g_dispatch, as is Object::guest
    HandleObject(ObjType kind, uint8_t type, uint8_t size)
        : Object(kind), header_type(type), words(size) {}
};
// The common case is a process with no exported dispatcher bodies. Skip
// the address-table and dispatch locks for ordinary handle closes and the
// title's KTHREAD dereferences in that case.
std::atomic<uint32_t> exportedBodies{0};

// Keep the same pointer across duplicate handles and repeated references.
// Always release the handle-table lock before taking the dispatcher lock.
// Pointer lookups return shared owners, so in-flight waits remain valid.
void RetireBody(const ObjectRef& object, bool drop_reference) {
    auto* owned = dynamic_cast<HandleObject*>(object.get());
    if (!owned) return;
    uint32_t body = 0;
    {
        std::lock_guard dispatch(g_dispatch);
        if (drop_reference) {
            if (!owned->references) return;
            --owned->references;
        }
        if (!owned->guest || owned->references || owned->handles.load(std::memory_order_acquire)) return;
        std::lock_guard pointers(g_ptr_lock);
        auto entry = g_by_ptr.find(owned->guest);
        if (entry == g_by_ptr.end() || entry->second.obj.get() != owned) return;
        body = owned->guest;
        owned->guest = 0;
        g_by_ptr.erase(entry);
        exportedBodies.fetch_sub(1, std::memory_order_release);
    }
    mem::FreeSystem(body);
}
}  // namespace

ObjectRef NewHandleObject(ObjType kind, uint8_t type, uint8_t words) {
    try { return std::make_shared<HandleObject>(kind, type, words); }
    catch (const std::bad_alloc&) { return {}; }
}

uint32_t NewHandle(ObjectRef obj) {
    std::lock_guard<std::mutex> lock(g_handles_lock);
    while (!g_next_handle || g_handles.contains(g_next_handle)) g_next_handle += 4;
    const uint32_t handle = g_next_handle;
    auto* owned = dynamic_cast<HandleObject*>(obj.get());
    g_handles.emplace(handle, std::move(obj));
    g_next_handle += 4;
    if (owned) owned->handles.fetch_add(1, std::memory_order_release);
    return handle;
}

ObjectRef FromHandle(uint32_t handle) {
    if (handle == 0xFFFFFFFE) return CurrentRef();
    std::lock_guard<std::mutex> lock(g_handles_lock);
    auto it = g_handles.find(handle);
    return it == g_handles.end() ? nullptr : it->second;
}

bool CloseHandle(uint32_t handle) {
    ObjectRef old;
    bool last = false;
    {
        std::lock_guard<std::mutex> lock(g_handles_lock);
        const auto it = g_handles.find(handle);
        if (it == g_handles.end()) return false;
        old = std::move(it->second);
        g_handles.erase(it);
        if (auto* owned = dynamic_cast<HandleObject*>(old.get()))
            last = owned->handles.fetch_sub(1, std::memory_order_acq_rel) == 1;
    }
    if (last && exportedBodies.load(std::memory_order_acquire)) RetireBody(old, false);
    return true;
}

void ReleaseHandleAddress(uint32_t address) {
    // The title also dereferences KTHREADs and caller-owned KE records.
    // Their lifetime remains with the subsystem that supplied the pointer.
    if (address < mem::kSystemBase || address >= mem::kSystemEnd ||
        !exportedBodies.load(std::memory_order_acquire)) return;
    ObjectRef object;
    {
        std::lock_guard lock(g_ptr_lock);
        const auto it = g_by_ptr.find(address);
        if (it == g_by_ptr.end()) return;
        object = it->second.obj;
    }
    RetireBody(object, true);
}

uint32_t ReferenceHandleAddress(const ObjectRef& object, uint32_t& result, bool session) {
    if (!object) return kInvalidHandle;
    if (!session && object->type == ObjType::Thread && object->guest) {
        result = object->guest; // the thread owns a stable address before publication
        return kSuccess;
    }
    auto* owned = dynamic_cast<HandleObject*>(object.get());
    if (session && (!owned || owned->type != ObjType::Other)) return kInvalidHandle;
    std::lock_guard dispatch(g_dispatch);
    if (owned && owned->references == UINT32_MAX) return kNoMemory;
    if (!object->guest) {
        const auto bytes = owned ? uint32_t(owned->words) * 4 : 32u;
        const uint32_t body = mem::AllocSystem(bytes);
        if (!body) return kNoMemory;
        // AllocSystem zeroes the new backing. Snapshot the CURRENT signal
        // under the same lock as Consume / SetSignal, including any waits
        // completed since the handle was first created.
        if (owned && owned->type != ObjType::Other) {
            W8(body, owned->header_type);
            W8(body+2, owned->words);
            W32(body+kHeaderSignal, uint32_t(owned->signal));
            if (owned->type == ObjType::Semaphore) W32(body+kSemaphoreLimit, uint32_t(owned->limit));
        }
        try {
            Bind(object, body);
            if (owned) exportedBodies.fetch_add(1, std::memory_order_release);
        } catch (const std::bad_alloc&) {
            object->guest = 0;
            mem::FreeSystem(body);
            return kNoMemory;
        }
    }
    if (owned) ++owned->references;
    result = object->guest;
    return kSuccess;
}
