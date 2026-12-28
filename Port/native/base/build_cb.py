"""Build isolated Native16 GPU-callback candidate with real Vulkan/D3D12 timeline completion."""
from pathlib import Path
import hashlib
import json
import os
import subprocess as sp

here = Path(__file__).resolve().parent
gamma = here.parents[1]
root = gamma.parent
build = root / 'build'
sdk = build / '_deps/hulk_xex_sdk-src/runtime'
run = here / 'candidate'
tmp = here / 'obj_cb'
tmp.mkdir(exist_ok=True)
os.environ['TEMP'] = os.environ['TMP'] = str(tmp)
os.chdir(tmp)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def apply(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f'Missing/ambiguous patch point: {old[:80]}')
    return source.replace(old, new)


plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
[obj] = [c for c in plan if c['output'].endswith('/runtime/cpu/dispatch.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
[d3d_entry] = [c for c in plan if c['output'].endswith('/runtime/xdk/d3d9.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
[d3d12_entry] = [c for c in plan if c['output'].endswith('/runtime/gpu/d3d12.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
[link] = [c for c in plan if c['output'] == 'HulkXexNative.exe']
cc = obj['command'].split(' -MD -MT ')[0].split()
if Path(cc[0]).name.lower() != 'clang++.exe':
    raise RuntimeError('Expected LLVM compiler')
cc += ['-I', here]

# Patch d3d9.cpp privately to expose gamma16::QueueAfterGpu() using the real
# render-owner WaitForEventQuery() timeline and a dedicated guest callback thread.
d3d_src = (sdk / 'xdk/d3d9.cpp').read_text(encoding='utf-8')
d3d_src = apply(d3d_src, '#include <atomic>\n', '#include <atomic>\n#include <condition_variable>\n#include <deque>\nextern "C" std::atomic<uint32_t> g_fl_in, g_fl_out, g_flcb_in, g_flcb_out, g_fl_last_cb, g_fl_last_sem;\n')
d3d_src = apply(d3d_src, 'std::unique_ptr<gpu::Backend> g_backend;',
                'std::unique_ptr<gpu::Backend> g_backend;\nstd::atomic<uint32_t> g_dbg_draws = 0, g_dbg_clears = 0, g_dbg_resolves = 0;')
d3d_src = apply(d3d_src, '    Backend()->Clear(s, flags, rgba, z, stencil, rect);',
                '    g_dbg_clears.fetch_add(1, std::memory_order_relaxed);\n    Backend()->Clear(s, flags, rgba, z, stencil, rect);')
d3d_src = apply(d3d_src, '    Backend()->Resolve(s, r);',
                '    g_dbg_resolves.fetch_add(1, std::memory_order_relaxed);\n    Backend()->Resolve(s, r);')
d3d_src = d3d_src.replace('    Draw(a[0], d);',
                          '    g_dbg_draws.fetch_add(1, std::memory_order_relaxed);\n    Draw(a[0], d);')
d3d_src = apply(d3d_src, '    Draw(a[0], d, a[3], *bytes, a[4]);',
                '    g_dbg_draws.fetch_add(1, std::memory_order_relaxed);\n    Draw(a[0], d, a[3], *bytes, a[4]);')
d3d_src = apply(d3d_src, '    Draw(a[0], d, p->vertex_address, p->room.vertex_bytes, a[8]);',
                '    g_dbg_draws.fetch_add(1, std::memory_order_relaxed);\n    Draw(a[0], d, p->vertex_address, p->room.vertex_bytes, a[8]);')
d3d_src = apply(d3d_src, '        RunRecorded(Backend(), p.draw, TilingNow(), 0);',
                '        g_dbg_draws.fetch_add(1, std::memory_order_relaxed);\n        RunRecorded(Backend(), p.draw, TilingNow(), 0);')
d3d_src = apply(
    d3d_src,
    '            if (front_texture) {\n                uint32_t front[6];\n                for (uint32_t i = 0; i < 6; i++)\n                    front[i] = R32(front_texture + XDK_Texture_FetchConstant + i * 4);\n                front[1] = mem::PhysicalFromVirtual(front[1] & 0xFFFFF000) | (front[1] & 0xFFF);\n                Backend()->Present(front);\n            }',
    '''            if (front_texture) {
                uint32_t front[6];
                for (uint32_t i = 0; i < 6; i++)
                    front[i] = R32(front_texture + XDK_Texture_FetchConstant + i * 4);
                front[1] = mem::PhysicalFromVirtual(front[1] & 0xFFFFF000) | (front[1] & 0xFFF);
                static std::atomic<uint32_t> s_swaps{0};
                const uint32_t sw = s_swaps.fetch_add(1, std::memory_order_relaxed) + 1;
                if (sw == 1950 || sw == 2150 || sw == 2350 || sw == 2550 || sw == 2650 || sw == 2800) gpu::g_capture.store(true);
                if (sw <= 10 || (sw % 60) == 0) {
                    LOGR("CBTRACE Swap#%u draws=%u clears=%u resolves=%u fl=%u/%u flcb=%u/%u cb=%08X sem=%08X front=%08X", sw,
                         g_dbg_draws.load(std::memory_order_relaxed), g_dbg_clears.load(std::memory_order_relaxed),
                         g_dbg_resolves.load(std::memory_order_relaxed),
                         g_fl_in.load(std::memory_order_relaxed), g_fl_out.load(std::memory_order_relaxed),
                         g_flcb_in.load(std::memory_order_relaxed), g_flcb_out.load(std::memory_order_relaxed),
                         g_fl_last_cb.load(std::memory_order_relaxed), g_fl_last_sem.load(std::memory_order_relaxed),
                         front_texture);
                }
                Backend()->Present(front);
            }'''
)
d3d_src = apply(d3d_src, '    Backend()->Run([ticket](gpu::Backend& renderer, uint64_t) {\n        ticket->Finish(renderer.WaitForEventQuery());\n    });',
                '    static std::atomic<uint32_t> s_qe{0};\n    const uint32_t qen = s_qe.fetch_add(1, std::memory_order_relaxed) + 1;\n    if (qen <= 12 || (qen % 60) == 0) LOGR("CBTRACE QEvt#%u q=%08X dev=%08X queued", qen, query, dev);\n    Backend()->Run([ticket, qen, query](gpu::Backend& renderer, uint64_t) {\n        const bool ok = renderer.WaitForEventQuery();\n        if (qen <= 12 || !ok || (qen % 60) == 0) LOGR("CBTRACE QEvt#%u q=%08X done ok=%d", qen, query, ok ? 1 : 0);\n        ticket->Finish(ok);\n    });')
d3d_src = apply(d3d_src, '        result = ReadEvent(ticket ? ticket->Status() : EventStatus::Failed, data, size);\n        if (result.write) W32(data, result.value);\n        ctx.r[3] = result.result;\n        return;',
                '        const auto st = ticket ? ticket->Status() : EventStatus::Failed;\n        result = ReadEvent(st, data, size);\n        static std::atomic<uint32_t> s_qg{0};\n        const uint32_t qgn = s_qg.fetch_add(1, std::memory_order_relaxed) + 1;\n        if (qgn <= 12 || (qgn % 5000000) == 0 || st == EventStatus::Failed) LOGR("CBTRACE QGet#%u q=%08X st=%d ret=%08X", qgn, query, int(st), result.result);\n        if (result.write) W32(data, result.value);\n        if (result.result == 1u) ::SwitchToThread();\n        ctx.r[3] = result.result;\n        return;')
d3d_src = apply(d3d_src, '        } else if (flags & 1u) {\n            W8(query + 0x10u, 1u);',
                '        } else if (flags & 1u) {\n            static std::atomic<uint32_t> s_qi{0};\n            const uint32_t qin = s_qi.fetch_add(1, std::memory_order_relaxed) + 1;\n            if (qin <= 12 || (qin % 60) == 0) LOGR("CBTRACE QIss#%u q=%08X flags=%u dev=%08X", qin, query, flags, dev);\n            W8(query + 0x10u, 1u);')
d3d_src = apply(
    d3d_src,
    '}  // namespace d3d\n',
    '''namespace {
struct GpuCbItem { uint32_t cb; uint32_t data; };
std::mutex g_cb_mu;
std::condition_variable g_cb_cv;
std::deque<GpuCbItem> g_cb_q;
std::once_flag g_cb_thread_once;
std::atomic<uint32_t> g_cb_done_seq{0};

void StartGpuCbThread() {
    kernel::StartHostThread("Native16 GPU CB", [](PPCContext& ctx) {
        for (;;) {
            GpuCbItem item{};
            {
                std::unique_lock lk(g_cb_mu);
                g_cb_cv.wait(lk, [] { return !g_cb_q.empty(); });
                item = g_cb_q.front();
                g_cb_q.pop_front();
            }
            kernel::CallGuest(ctx, item.cb, {item.data});
        }
    });
}
}  // namespace

bool QueueAfterGpu(uint32_t cb, uint32_t data, uint32_t /*flags*/) {
    std::call_once(g_cb_thread_once, StartGpuCbThread);
    std::lock_guard lock(g_lock);
    if (g_hulk_gpu_fence_failed.load(std::memory_order_acquire)) return false;
    Backend()->Run([cb, data](gpu::Backend& renderer, uint64_t) {
        if (g_hulk_gpu_fence_failed.load(std::memory_order_acquire)) return;
        const bool ok = renderer.WaitForEventQuery();
        const uint32_t n = g_cb_done_seq.fetch_add(1, std::memory_order_relaxed) + 1;
        if (n <= 12 || !ok) LOGR("CBTRACE GpuWait#%u ok=%d cb=%08X data=%08X", n, ok ? 1 : 0, cb, data);
        if (!ok) {
            g_hulk_gpu_fence_failed.store(true, std::memory_order_release);
            return;
        }
        {
            std::lock_guard lk(g_cb_mu);
            g_cb_q.push_back({cb, data});
        }
        g_cb_cv.notify_one();
    });
    const uint32_t marker = g_hulk_gpu_fence_barrier_value.fetch_add(1, std::memory_order_relaxed) + 1;
    Backend()->Signal(&g_hulk_gpu_fence_barrier, __builtin_bswap32(marker));
    return true;
}
}  // namespace d3d
'''
)
(tmp / 'd3d9.cpp').write_text(d3d_src, encoding='utf-8')
d3d_cc = d3d_entry['command'].split(' -MD -MT ')[0].split()
sp.run(d3d_cc + ['-c', tmp / 'd3d9.cpp', '-o', 'd3d9.obj'], check=True)

d12_src = (sdk / 'gpu/d3d12.cpp').read_text(encoding='utf-8')
d12_src = apply(d12_src, '    if (tex.stable >= kWatchAfter) {',
                '    if (false && tex.stable >= kWatchAfter) {')
d12_src = apply(d12_src, '    tex.hash = h;\n    tex.stable = 0;\n    UploadTexture(tex, t);',
                '    static std::atomic<uint32_t> s_up{0}; const uint32_t un = s_up.fetch_add(1, std::memory_order_relaxed) + 1;\n    if (t.width == 1280 && t.height == 720 && (un <= 12 || (un % 60) == 0)) LOGR("CBTRACE Tex1280#%u base=%08X fmt=%u h=%016llX", un, t.base, uint32_t(t.format), (unsigned long long)h);\n    tex.hash = h;\n    tex.stable = 0;\n    UploadTexture(tex, t);')
d12_src = apply(d12_src, '    uint64_t h = !watching && tex.hashed_for == presents_ ? NextHash(tex) : GuestHash(t, levels);',
                '    uint64_t h = GuestHash(t, levels);')
(tmp / 'd3d12.cpp').write_text(d12_src, encoding='utf-8')
d12_cc = d3d12_entry['command'].split(' -MD -MT ')[0].split() + ['-I', sdk / 'gpu']
sp.run(d12_cc + ['-c', tmp / 'd3d12.cpp', '-o', 'd3d12.obj'], check=True)

# Patch trace.h privately into obj_cb/threads.cpp so GAMMA_NATIVE16_DIAG samples at 20s & 24s (EOR.USM stall!)
tr_src = (here / 'trace.h').read_text(encoding='utf-8')
tr_src = apply(tr_src, 'std::this_thread::sleep_for(std::chrono::milliseconds(2450));',
               'std::this_thread::sleep_for(std::chrono::milliseconds(n == 0 ? 55000 : 5000));')
(tmp / 'trace.h').write_text(tr_src, encoding='utf-8')
th_src = (sdk / 'kernel/threads.cpp').read_text(encoding='utf-8')
th_src = apply(th_src, 'namespace kernel {', '#include "trace.h"\nnamespace kernel {')
th_src = apply(th_src, '        uint32_t code = uint32_t(RunStart(ctx, s));',
               '        gamma16::TraceGuest(t);\n        uint32_t code = uint32_t(RunStart(ctx, s));')
# HULK/XBOX-ORDER: release the guest order while a thread stands suspended
th_src = apply(
    th_src,
    'void SuspendPoint() {\n    Thread* t = Current();\n    if (!t || t->suspend.load() <= 0) return;\n    std::unique_lock<std::mutex> lock(t->apc_lock);',
    '''void SuspendPoint() {
    Thread* t = Current();
    if (!t || t->suspend.load() <= 0) return;
    int GuestParkBegin();
    void GuestParkEnd(int);
    const int gp_d_ = GuestParkBegin();
    struct GuestParkTL_ {
        int d;
        ~GuestParkTL_() { GuestParkEnd(d); }
    } gp_{gp_d_};
    std::unique_lock<std::mutex> lock(t->apc_lock);''')
# the host thread dies inside the guest frame: hand the guest order back or it stalls forever
th_src = apply(
    th_src,
    'void ExitThread(uint32_t code) {\n    Thread* t = Current();',
    '''void ExitThread(uint32_t code) {
    extern std::mutex g_guest_exec;
    extern thread_local int t_guest_depth;
    if (t_guest_depth > 0) {
        t_guest_depth = 0;
        g_guest_exec.unlock();
    }
    Thread* t = Current();''')
(tmp / 'threads.cpp').write_text(th_src, encoding='utf-8')
th_cc = [str(x) for x in cc[:-2]] + ['-I', str(tmp), '-I', str(sdk / 'kernel')]
sp.run(th_cc + ['-c', str(tmp / 'threads.cpp'), '-o', 'threads.obj'], check=True)

# Patch files.cpp privately to log USM reads (pos, len, done, status).
[files_entry] = [c for c in plan if c['output'].endswith('/runtime/kernel/files.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
fl_src = (sdk / 'kernel/files.cpp').read_text(encoding='utf-8')
fl_src = apply(
    fl_src,
    '    if (!write && len && !n) return Finish(*f, kEndOfFile, 0, c);\n    return Finish(*f, kSuccess, n, c);',
    '''    const uint32_t st_out = (!write && len && !n) ? kEndOfFile : kSuccess;
    if (!write && f->xbox.find(".USM") != std::string::npos) {
        static std::atomic<uint32_t> s_usm_rd{0};
        const uint32_t rn = s_usm_rd.fetch_add(1, std::memory_order_relaxed) + 1;
        if (rn <= 12 || n < len || (rn % 25) == 0)
            LOGR("CBTRACE UsmRd#%u %s pos=%llu len=%u got=%u st=%08X seg=%d ev=%08X apc=%08X",
                 rn, f->xbox.c_str(), (unsigned long long)pos, len, n, st_out, segments ? 1 : 0, c.event, c.apc);
    }
    return Finish(*f, st_out, n, c);'''
)
(tmp / 'files.cpp').write_text(fl_src, encoding='utf-8')
fl_cc = files_entry['command'].split(' -MD -MT ')[0].split()
sp.run(fl_cc + ['-c', str(tmp / 'files.cpp'), '-o', 'files.obj'], check=True)

# Patch client.cpp privately to honor GAMMA_QA_MUTE=1 during automated runs while still logging real PCM peak/max_peak.
cl_src = '#include <cstdlib>\n' + (here / 'client.cpp').read_text(encoding='utf-8')
cl_src = apply(
    cl_src,
    '    audio::Submit(pcm.data(),kFrames);\n    ++c->packets;\n    if (c->packets == 1 || c->packets == 32 || c->packets == 512 || (peak>0 && !c->nonzero)) {\n        LOGR("GAMMA Native16: PCM packet %u, peak %.6f, XAudio2 queue %u",c->packets,peak,audio::QueuedBuffers());\n    }\n    c->nonzero |= peak>0;',
    '''    static float s_max_peak = 0.0f;
    static unsigned s_over_logs = 0;
    const bool new_max = peak > s_max_peak;
    if (new_max) s_max_peak = peak;
    if (std::getenv("GAMMA_QA_MUTE")) pcm.fill(0.0f);
    audio::Submit(pcm.data(),kFrames);
    ++c->packets;
    if (peak > 1.25f && (s_over_logs < 25 || new_max)) {
        ++s_over_logs;
        float cp[kChannels] = {};
        unsigned best_c = 0;
        for (unsigned ch=0; ch<kChannels; ++ch) {
            for (unsigned n=0; n<kFrames; ++n) {
                float v = std::bit_cast<float>(R32(samples+(ch*kFrames+n)*4));
                if (std::isfinite(v)) cp[ch] = std::max(cp[ch], std::abs(v));
            }
            if (cp[ch] > cp[best_c]) best_c = ch;
        }
        float b0 = std::bit_cast<float>(R32(samples+(best_c*kFrames+0)*4));
        float b1 = std::bit_cast<float>(R32(samples+(best_c*kFrames+1)*4));
        float b2 = std::bit_cast<float>(R32(samples+(best_c*kFrames+2)*4));
        float b3 = std::bit_cast<float>(R32(samples+(best_c*kFrames+3)*4));
        LOGR("GAMMA PCM_OVER pkt=%u peak=%.6f max=%.6f addr=%08X ch=[%.3f,%.3f,%.3f,%.3f,%.3f,%.3f] best=%u s=[%.4f,%.4f,%.4f,%.4f] q=%u",
             c->packets, peak, s_max_peak, samples, cp[0], cp[1], cp[2], cp[3], cp[4], cp[5], best_c, b0, b1, b2, b3, audio::QueuedBuffers());
    }
    if (c->packets == 1 || c->packets == 32 || c->packets == 512 || (c->packets % 400) == 0 || (peak>0 && !c->nonzero)) {
        LOGR("GAMMA Native16: PCM packet %u, peak %.6f, max_peak %.6f, muted=%d, addr=%08X, q=%u",c->packets,peak,s_max_peak,std::getenv("GAMMA_QA_MUTE")?1:0,samples,audio::QueuedBuffers());
    }
    c->nonzero |= peak>0;'''
)
(tmp / 'client.cpp').write_text(cl_src, encoding='utf-8')
sp.run(cc + ['-c', str(tmp / 'client.cpp'), '-o', 'client.obj'], check=True)

# HULK/XBOX-ORDER: the console never runs guest code beside its DPCs, APCs and timer
# callbacks on one processor. The candidate restores that order: every host->guest
# entry takes one guest-order lock, and every kernel park (wait, suspend, delay)
# releases it, so a blocked guest never stalls the single order. Depth gates the
# outermost frame per host thread; parks zero the depth so nested APC calls relock.
disp2 = (here / 'obj' / 'dispatch.cpp').read_text(encoding='utf-8')
disp2 = apply(
    disp2,
    '// the callee gets a frame with its back chain and the stack argument slots, and the registers Args reads come back\n',
    '''// HULK/XBOX-ORDER: one guest-order lock; the depth gates the outermost frame per host thread.
std::mutex g_guest_exec;
thread_local int t_guest_depth = 0;
static void GuestEnter() { if (++t_guest_depth == 1) g_guest_exec.lock(); }
static void GuestLeave() { if (--t_guest_depth == 0) g_guest_exec.unlock(); }
int GuestParkBegin() {
    int d = t_guest_depth;
    t_guest_depth = 0;
    if (d > 0) g_guest_exec.unlock();
    return d;
}
void GuestParkEnd(int d) {
    if (d > 0) g_guest_exec.lock();
    t_guest_depth = d;
}

// the callee gets a frame with its back chain and the stack argument slots, and the registers Args reads come back
''')
disp2 = apply(
    disp2,
    'uint64_t CallGuest(PPCContext& ctx, uint32_t fn, const uint32_t* args, size_t count) {\n    constexpr uint32_t kLinkArea = 0x50;',
    'uint64_t CallGuest(PPCContext& ctx, uint32_t fn, const uint32_t* args, size_t count) {\n    GuestEnter();\n    constexpr uint32_t kLinkArea = 0x50;')
disp2 = apply(
    disp2,
    '    uint64_t result = ctx.r[3];\n    std::memcpy(&ctx.r[3], saved_args, sizeof(saved_args));\n    ctx.lr = saved_lr;\n    ctx.r[1] = saved_sp;\n    return result;',
    '    uint64_t result = ctx.r[3];\n    std::memcpy(&ctx.r[3], saved_args, sizeof(saved_args));\n    ctx.lr = saved_lr;\n    ctx.r[1] = saved_sp;\n    GuestLeave();\n    return result;')
(tmp / 'dispatch.cpp').write_text(disp2, encoding='utf-8')
sp.run(cc + ['-I', sdk / 'cpu', '-c', tmp / 'dispatch.cpp', '-o', 'dispatch2.obj'], check=True)

[objects_entry] = [c for c in plan if c['output'].endswith('/runtime/kernel/objects.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
obj_src = (sdk / 'kernel/objects.cpp').read_text(encoding='utf-8')
obj_src = apply(
    obj_src,
    'static uint32_t WaitFor(const std::vector<ObjectRef>& objs, bool wait_all, int64_t timeout, bool alertable) {',
    'int GuestParkBegin();\nvoid GuestParkEnd(int);\nstatic uint32_t WaitFor(const std::vector<ObjectRef>& objs, bool wait_all, int64_t timeout, bool alertable) {')
obj_src = apply(
    obj_src,
    '    std::unique_lock<std::mutex> lock(g_dispatch);\n    Queued queued{objs};',
    '''    const int guest_park_d_ = GuestParkBegin();
    struct GuestPark_ {
        int d;
        ~GuestPark_() { GuestParkEnd(d); }
    } guest_park_{guest_park_d_};
    std::unique_lock<std::mutex> lock(g_dispatch);
    Queued queued{objs};''')
(tmp / 'objects.cpp').write_text(obj_src, encoding='utf-8')
obj_cc = objects_entry['command'].split(' -MD -MT ')[0].split()
sp.run(obj_cc + ['-c', tmp / 'objects.cpp', '-o', 'objects2.obj'], check=True)

[xkrnl_entry] = [c for c in plan if c['output'].endswith('/runtime/kernel/xboxkrnl.cpp.obj') and 'HulkXexNative.dir/' in c['output']]
xk_src = (sdk / 'kernel/xboxkrnl.cpp').read_text(encoding='utf-8')
xk_src = apply(xk_src, '// (mode, alertable, interval)',
               'int GuestParkBegin();\nvoid GuestParkEnd(int);\n// (mode, alertable, interval)')
xk_src = apply(
    xk_src,
    '''    for (int64_t left = deadline - now(); left > 0; left = deadline - now()) {
        std::this_thread::sleep_for(nanoseconds(std::min(left, kSlice)));
        if (alertable && RunApcs(*t)) return kUserApc;
    }
    return kSuccess;''',
    '''    const int guest_park_ = GuestParkBegin();
    for (int64_t left = deadline - now(); left > 0; left = deadline - now()) {
        std::this_thread::sleep_for(nanoseconds(std::min(left, kSlice)));
        if (alertable && RunApcs(*t)) {
            GuestParkEnd(guest_park_);
            return kUserApc;
        }
    }
    GuestParkEnd(guest_park_);
    return kSuccess;''')
(tmp / 'xboxkrnl.cpp').write_text(xk_src, encoding='utf-8')
xk_cc = xkrnl_entry['command'].split(' -MD -MT ')[0].split()
sp.run(xk_cc + ['-c', tmp / 'xboxkrnl.cpp', '-o', 'xboxkrnl2.obj'], check=True)

sp.run(cc + ['-c', here / 'cb_probe.cpp', '-o', 'cb_probe.obj'], check=True)

base_obj = here / 'obj'
for req in ('dispatch.obj', 'memory.obj', 'client.obj'):
    if not (base_obj / req).exists():
        raise RuntimeError(f'Missing {base_obj / req}')

cmd = link['command'].split(' && ')[1].split()
cmd[cmd.index(obj['output'])] = (tmp / 'dispatch2.obj').as_posix()
cmd[cmd.index(d3d_entry['output'])] = (tmp / 'd3d9.obj').as_posix()
cmd[cmd.index(d3d12_entry['output'])] = (tmp / 'd3d12.obj').as_posix()
memobj = obj['output'].replace('/cpu/dispatch.cpp.obj', '/kernel/memory.cpp.obj')
cmd[cmd.index(memobj)] = (base_obj / 'memory.obj').as_posix()
cmd[cmd.index(memobj.replace('memory.cpp.obj', 'threads.cpp.obj'))] = (tmp / 'threads.obj').as_posix()
cmd[cmd.index(memobj.replace('memory.cpp.obj', 'files.cpp.obj'))] = (tmp / 'files.obj').as_posix()
cmd[cmd.index(objects_entry['output'])] = (tmp / 'objects2.obj').as_posix()
cmd[cmd.index(xkrnl_entry['output'])] = (tmp / 'xboxkrnl2.obj').as_posix()
cmd.insert(cmd.index('-o'), (tmp / 'client.obj').as_posix())
cmd.insert(cmd.index('-o'), (tmp / 'cb_probe.obj').as_posix())
for i, token in enumerate(cmd):
    if token.endswith(('.obj', '.lib')) and not token.startswith(('-', '/')):
        cmd[i] = (build / token).resolve(strict=True).as_posix()
out_exe = run / 'HulkXexNative-cb.exe'
cmd[cmd.index('-o') + 1] = out_exe.as_posix()
(tmp / 'link.rsp').write_text(sp.list2cmdline(cmd[1:]), encoding='utf-8')
sp.run([cmd[0], '@link.rsp'], check=True)
print('Built:', out_exe, 'SHA256:', digest(out_exe))
