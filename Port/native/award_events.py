"""Handle the local XGI context passed by the USA XUserSetContextEx wrapper.

Insert adapt after award_store.adapt. These are transient session values.
Only the existing 0xB0008 achievement service can commit an unlock.
"""

_CONTEXT = r"""
namespace kernel {
namespace {
bool ContextOverlap(uint32_t a, uint32_t n, uint32_t b, uint32_t m) {
    return a && b && uint64_t(a) < uint64_t(b)+m && uint64_t(b) < uint64_t(a)+n;
}
uint32_t ApplyContext(uint32_t msg, uint32_t args, uint32_t bytes, uint32_t ov) {
    // At 824C4CD8 the caller writes user, XUID, context and value at
    // +0,+8,+16,+20. The +4 DWORD is padding and belongs to the caller.
    const bool set = msg == 0xB0006;
    const uint32_t expected = set ? 24 : 32;
    if ((bytes && bytes != expected) || (args & 3) || !xam::AwardSpan(args,expected))
        return ERROR_INVALID_PARAMETER;
    const uint64_t xuid = R64(args+8);
    const uint32_t user = xuid == xam::kOfflineXuid ? 0u : R32(args);
    if ((xuid && xuid != xam::kOfflineXuid) || user >= 4) return ERROR_NO_SUCH_USER;
    std::lock_guard lock(xam::g_lock);
    // MountDefaults selects hdd or hdd-profile-N. A new profile owns
    // a separate session even when the offline XUID is unchanged.
    static std::string root, selected;
    static std::array<std::map<uint32_t,uint32_t>, 4> slots;
    if (root != DataDir() || selected != xam::g_override) {
        for (auto& values : slots) values.clear();
        root = DataDir();
        selected = xam::g_override;
    }
    auto& values = slots[user];
    if (set) {
        const auto key = R32(args+16), value = R32(args+20);
        // 823C6340 clears the presence context on every controller slot,
        // including unsigned slots, when leaving a session.
        if (user) {
            if (key != 0x8001 || value) return ERROR_NO_SUCH_USER;
            values.erase(key);
        } else {
            values.insert_or_assign(key, value);
        }
        return ERROR_SUCCESS;
    }
    if (user) return ERROR_NO_SUCH_USER;
    // 0xB0041 also carries generic property requests. This service owns
    // only its XUSER_CONTEXT pointer and never writes an invented property.
    const auto out = R32(args+16);
    if (!out) return ERROR_NOT_SUPPORTED;
    if ((out & 3) || ContextOverlap(out,8,args,expected) || ContextOverlap(out,8,ov,28) ||
        !xam::AwardSpan(out,8,true)) return ERROR_INVALID_PARAMETER;
    const auto found = values.find(R32(out));
    if (found == values.end()) return ERROR_NOT_FOUND;
    W32(out+4,found->second);
    return ERROR_SUCCESS;
}
}  // namespace

uint32_t DesktopUserContext(uint32_t msg, uint32_t args, uint32_t bytes, uint32_t ov) {
    if (ov && (!CheckAwardIO(ov,0) || ContextOverlap(args,msg==0xB0006?24u:32u,ov,28)))
        return uint32_t(E_INVALIDARG);
    uint32_t result;
    try { result = ApplyContext(msg,args,bytes,ov); }
    catch (...) { result = ERROR_NOT_ENOUGH_MEMORY; }
    // Same HRESULT / LastError / immediate-overlapped convention as the
    // neighbouring write wrapper. Never clear the input or enqueue awards.
    return FinishAwardIO(ov,result);
}
}  // namespace kernel
"""


def adapt(here, objects, source, put, one):
    store = source(objects['xam/achievements'])
    if 'uint32_t FinishAwardIO(' not in store or 'bool AwardSpan(' not in store:
        raise RuntimeError('award_events requires award_store to run first')
    api = source(objects['xam/xam'])
    marker = 'XAM_EXPORT(0x1F6, XMsgSystemProcessCall){'
    api = one(api, marker, '''uint32_t DesktopUserContext(uint32_t, uint32_t, uint32_t, uint32_t);
''' + marker)
    check = '    if (a[0]==0xFB && (a[1]==0xB0006 || a[1]==0xB0041))'
    for point in (marker, 'XAM_EXPORT(0x1F4, XMsgInProcessCall) {'):
        api = one(api, point, point + '\n' + check + '\n        return DesktopUserContext(a[1],a[2],0,0);')
    for point in ('XAM_EXPORT(0x1F7, XMsgStartIORequest) {', 'XAM_EXPORT(0x1FC, XMsgStartIORequestEx) {'):
        api = one(api, point, point + '\n' + check + '\n        return DesktopUserContext(a[1],a[3],a[4],a[2]);')
    objects['xam/achievements'] = put('pc_player_context.cpp', store + '\n' + _CONTEXT)
    objects['xam/xam'] = put('pc_context_messages.cpp', api)


_TEST = r"""
int main() {
    using namespace kernel;
    uint32_t base = 0x10000, size = 0x10000;
    assert(mem::Init() && !mem::AllocateVirtual(base, size, mem::kMemReserve | mem::kMemCommit, PAGE_READWRITE));
    kernel::g_base = mem::Base();
    Current()->kthread = 0x14000;
    W32(0x15100, Current()->kthread);
    constexpr uint32_t last = 0x14160, frame = 0x1F000, input = frame - 128 + 80;
    constexpr uint32_t output = 0x12000, ov = 0x13000, query = 0x11000;
    auto wrapper = [&](uint32_t user, uint32_t id, uint32_t value, uint32_t asynchronous = 0) {
        PPCFunc* imports[36]{};
        imports[35] = registered[503];
        PPCContext ctx{};
        ctx.imports = imports; ctx.r[1] = frame; ctx.r[13] = 0x15000;
        ctx.r[3] = user; ctx.r[4] = id; ctx.r[5] = value; ctx.r[6] = asynchronous;
        __imp__sub_824C4CD8(ctx, kernel::g_base);
        assert(ctx.r[1] == frame);
        return uint32_t(ctx.r[3]);
    };
    W32(last,5);
    W32(input+4,0x76543210);
    const auto rc = wrapper(0,0x800A,1);
    std::printf("XUserSetContextEx: result %u, LastError %u, context %08X, value %u.\n",
                rc, R32(last), R32(input+16), R32(input+20));
    if (!GAMMA_XGI_TEST_FIXED) {
        assert(rc == 1627 && R32(last)==5 && !R32(input+4) && !R32(input+16) && !R32(input+20));
        return 0;
    }
    assert(rc == 0 && !R32(last) && R32(input+4)==0x76543210 && R32(input+16)==0x800A && R32(input+20)==1);
    auto io = [&](uint32_t ordinal, uint32_t message, uint32_t address, uint32_t bytes, uint32_t completion = 0) {
        PPCContext ctx{};
        ctx.r[3] = 0xFB; ctx.r[4] = message; ctx.r[5] = completion; ctx.r[6] = address; ctx.r[7] = bytes;
        registered[ordinal](ctx, kernel::g_base);
        return uint32_t(ctx.r[3]);
    };
    auto get = [&](uint32_t id, uint32_t value) {
        W32(query+16,output); W32(output,id); W32(output+4,~value);
        assert(!io(508,0xB0041,query,32) && R32(output)==id && R32(output+4)==value);
    };
    get(0x800A,1);
    W32(ov+12,42); W32(ov+16,77); W32(ov+20,99);
    assert(wrapper(0,0x800B,0,ov)==997 && R32(ov)==0 && ready->signal==1 && Current()->apcs.size()==1);
    get(0x800B,0);
    assert(!wrapper(0,0x8001,3));
    get(0x8001,3);
    assert(!wrapper(0,0x8001,9));
    get(0x8001,9);
    assert(io(503,0xB0006,input,8)==0x80070057u);
    assert(io(508,0xB0006,0xFFFFFFF8,24)==0x80070057u);
    assert(io(503,0xB0006,input,24,input)==0x80070057u);
    assert(R32(input+16)==0x8001 && R32(input+20)==9);
    W32(output,0x8001); W32(output+4,0xBADDBADD);
    W32(query,2);
    assert(io(508,0xB0041,query,32) && R32(output+4)==0xBADDBADD);
    W32(query,0);
    xam::UseAchievementsFile("separate-profile.bin");
    assert(io(508,0xB0041,query,32) && R32(output+4)==0xBADDBADD);
    assert(xam::TakeUnlocked().empty());
    std::puts("PASS: local player context, readback, update, completion, canaries, isolation and no rewards");
}
"""


def check():
    import json
    from pathlib import Path
    import subprocess as sp
    import tempfile
    from award_store import standalone
    here = Path(__file__).resolve().parent
    from gamma_workspace import arguments, build_root
    build = build_root() / 'build'
    sdk = build / '_deps/hulk_xex_sdk-src/runtime'
    game = build_root() / 'source/xexrecomp_port/generated/game'
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    unit = next(e for e in plan if 'HulkXexNative.dir/' in e['output']
                and e['output'].endswith('/runtime/xam/xam.cpp.obj'))
    cc = arguments(unit['command'].split(' -MD -MT ')[0])
    cc += ['-I', str(here), '-I', str(here/'base'), '-I', str(here/'ui'), '-I', str(sdk/'xam')]
    def source(path):
        return path.read_text(encoding='utf-8-sig')
    def one(text, old, new):
        if text.count(old) != 1:
            raise RuntimeError(f'Unexpected XGI layout for {old!r}')
        return text.replace(old, new)
    wrapper = source(game/'ppc_recomp.26.cpp')
    helper = wrapper.index('static void local_sub_824C63F8(PPCContext& __restrict ctx, uint8_t* base) {')
    context = wrapper.index('PPC_FUNC(__imp__sub_824C4CD8) {')
    body = wrapper[helper:wrapper.index('\n}', helper)+2] + '\n'
    body += wrapper[wrapper.rindex('#define PPC_SPILL', 0, context):
                    wrapper.index('PPC_WEAK_FUNC(sub_824C4CD8,', context)]
    if body.count('ppc_import(ctx, base, 35)') != 1:
        raise RuntimeError('The USA XUserSetContextEx wrapper has changed')
    with tempfile.TemporaryDirectory(prefix='GammaContextCheck-') as name:
        tmp = Path(name)
        def put(filename, text):
            path = tmp/filename
            path.write_text(text, encoding='utf-8')
            return path
        objects = standalone(here, tmp)
        for version in (0,1):
            if version:
                adapt(here, objects, source, put, one)
                for unit in objects.values():
                    sp.run(cc + ['-c', str(unit), '-o', str(tmp/(unit.name+'.obj'))], cwd=tmp, check=True)
            dispatch = source(objects['xam/xam'])
            routes = dispatch[dispatch.index('namespace xam {'):dispatch.index('uint32_t NewEnumerator(')] + '\n}\n'
            routes += 'namespace kernel { using namespace xam;\n'
            routes += dispatch[dispatch.index('constexpr uint32_t kMsgInviteAccepted'):dispatch.index('// system\n\nXAM_EXPORT(0x280')]
            put('award_dispatch.inc', routes + '\n}\n')
            put('award_wrapper.inc', body)
            harness = source(here/'hardware_awards_test.cpp')
            harness = harness[:harness.index('int main(')]
            harness = one(harness, '#include "pc_award_store.cpp"', '#include "'+objects['xam/achievements'].name+'"')
            harness = one(harness, 'void ReportMessage(uint32_t, uint32_t) { assert(false); }',
                          'void ReportMessage(uint32_t, uint32_t) { assert(!GAMMA_XGI_TEST_FIXED); }')
            test = put('context_check.cpp', harness + _TEST)
            exe = tmp/'events.exe'
            sp.run(cc + ['-I', str(tmp), '-UNDEBUG', '-DGAMMA_XGI_TEST_FIXED='+str(version), str(test), '-fuse-ld=lld',
                         '-o', str(exe)], cwd=tmp, check=True)
            sp.run([str(exe)], cwd=tmp, check=True, timeout=30)
        assert not list(tmp.rglob('achievements.bin'))


if __name__ == '__main__':
    check()
