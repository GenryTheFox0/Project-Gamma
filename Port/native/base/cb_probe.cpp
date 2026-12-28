#include <atomic>
#include <cstdint>

#include "core/log.h"
#include "cpu/ppc_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"

extern "C" void __imp__sub_825E0858(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_825E08D0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_826354D8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8263B1E0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82886858(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_826DD030(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_826390F8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82637808(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_825DDDC0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8284A888(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8260C848(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82850868(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82850998(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82851910(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_828546A8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82852FA8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_828592A8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82854DA0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_8284F348(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82850968(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_829B67D0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_829B67E0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_829B67F0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_829B6800(PPCContext& __restrict ctx, uint8_t* base);

namespace d3d {
bool QueueAfterGpu(uint32_t cb, uint32_t data, uint32_t flags);
}

namespace {
inline uint32_t SafeU32(uint32_t addr) {
    if (!addr || (addr & 3u) || !mem::IsCommitted(addr)) return 0xDEADDEADu;
    return kernel::R32(addr);
}
std::atomic<uint32_t> g_wait_seq{0};
std::atomic<uint32_t> g_rel_seq{0};
std::atomic<uint32_t> g_enq_seq{0};
std::atomic<uint32_t> g_work_seq{0};
std::atomic<uint32_t> g_cb_seq{0};
std::atomic<uint32_t> g_insert_seq{0};
std::atomic<uint32_t> g_tracked_sem{0};
}  // namespace
extern "C" std::atomic<uint32_t> g_fl_in{0}, g_fl_out{0}, g_flcb_in{0}, g_flcb_out{0};
extern "C" std::atomic<uint32_t> g_fl_last_cb{0}, g_fl_last_sem{0};

extern "C" void sub_825E0858(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_wait_seq.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t obj = uint32_t(ctx.r[3]);
    const uint32_t sem = obj + 44u;
    const uint32_t handle = SafeU32(sem);
    const uint32_t lr = uint32_t(ctx.lr);
    if (n == 1) g_tracked_sem.store(sem, std::memory_order_relaxed);
    if (n <= 12) LOGR("CBTRACE Wait#%u enter obj=%08X sem=%08X h=%08X lr=%08X", n, obj, sem, handle, lr);
    __imp__sub_825E0858(ctx, base);
    if (n <= 12) LOGR("CBTRACE Wait#%u exit  obj=%08X sem=%08X h=%08X", n, obj, sem, SafeU32(sem));
}

extern "C" void sub_825E08D0(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_enq_seq.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t obj = uint32_t(ctx.r[3]);
    const uint32_t sem = obj + 44u;
    if (n <= 12) LOGR("CBTRACE Enq#%u  obj=%08X sem=%08X h=%08X lr=%08X", n, obj, sem, SafeU32(sem), uint32_t(ctx.lr));
    __imp__sub_825E08D0(ctx, base);
    if (n <= 12) LOGR("CBTRACE Enq#%u  done", n);
}

extern "C" void sub_826354D8(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_work_seq.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t r3 = uint32_t(ctx.r[3]);
    const uint32_t r4 = uint32_t(ctx.r[4]);
    if (n <= 12) LOGR("CBTRACE Work#%u r3=%08X r4=%08X [r3+8]=%08X lr=%08X", n, r3, r4, SafeU32(r3 + 8u), uint32_t(ctx.lr));
    __imp__sub_826354D8(ctx, base);
}

extern "C" void sub_8263B1E0(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_cb_seq.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t r3 = uint32_t(ctx.r[3]);
    if (n <= 12 || (n % 60) == 0) LOGR("CBTRACE GpuCb#%u r3=%08X h=%08X lr=%08X", n, r3, SafeU32(r3), uint32_t(ctx.lr));
    __imp__sub_8263B1E0(ctx, base);
}

extern "C" void sub_82886858(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_insert_seq.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t dev = uint32_t(ctx.r[3]);
    const uint32_t flags = uint32_t(ctx.r[4]);
    const uint32_t cb = uint32_t(ctx.r[5]);
    const uint32_t data = uint32_t(ctx.r[6]);
    const uint32_t lr = uint32_t(ctx.lr);
    if (n <= 16 || (n % 60) == 0) {
        LOGR("CBTRACE InsertCb#%u dev=%08X flags=%08X cb=%08X data=%08X h=%08X lr=%08X",
             n, dev, flags, cb, data, SafeU32(data), lr);
    }
    __imp__sub_82886858(ctx, base);
    if (cb && !(cb & 3u) && mem::IsCommitted(cb)) {
        const bool ok = d3d::QueueAfterGpu(cb, data, flags);
        if (n <= 16) LOGR("CBTRACE InsertCb#%u queued=%d r3=%08X", n, ok ? 1 : 0, uint32_t(ctx.r[3]));
    }
}

extern "C" void sub_826DD030(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t sem = uint32_t(ctx.r[3]);
    const uint32_t tracked = g_tracked_sem.load(std::memory_order_relaxed);
    const uint32_t lr = uint32_t(ctx.lr);
    const bool interesting = (lr == 0x825E080Cu || lr == 0x825E0814u || (tracked && sem == tracked));
    const uint32_t n = interesting ? g_rel_seq.fetch_add(1, std::memory_order_relaxed) + 1 : 0;
    const uint32_t h = interesting ? SafeU32(sem) : 0;
    __imp__sub_826DD030(ctx, base);
    if (interesting && n <= 16) {
        LOGR("CBTRACE Rel#%u sem=%08X h=%08X lr=%08X ret=%08X", n, sem, h, lr, uint32_t(ctx.r[3]));
    }
}

extern "C" void sub_826390F8(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_fl_in.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t r3 = uint32_t(ctx.r[3]);
    g_fl_last_sem.store(SafeU32(r3 + 852u), std::memory_order_relaxed);
    if (n <= 40 || (n % 60) == 0) LOGR("CBTRACE Flush#%u enter r3=%08X sem=%08X h=%08X lr=%08X qh=%08X qt=%08X",
        n, r3, r3 + 852u, SafeU32(r3 + 852u), uint32_t(ctx.lr), SafeU32(r3 + 84u), SafeU32(r3 + 88u));
    __imp__sub_826390F8(ctx, base);
    const uint32_t o = g_fl_out.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40 || (n % 60) == 0) LOGR("CBTRACE Flush#%u exit (out=%u)", n, o);
}

extern "C" void sub_82637808(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t n = g_flcb_in.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t r3 = uint32_t(ctx.r[3]);
    g_fl_last_cb.store(r3, std::memory_order_relaxed);
    if (n <= 40 || (n % 60) == 0) LOGR("CBTRACE FlushCb#%u enter r3=%08X [r3+4]=%08X h=%08X",
        n, r3, SafeU32(r3 + 4u), SafeU32(SafeU32(r3 + 4u)));
    __imp__sub_82637808(ctx, base);
    const uint32_t o = g_flcb_out.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 40 || (n % 60) == 0) LOGR("CBTRACE FlushCb#%u exit (out=%u)", n, o);
}

extern "C" void sub_825DDDC0(PPCContext& __restrict ctx, uint8_t* base) {
    if (uint32_t(ctx.lr) == 0x821ECC64u) {
        static std::atomic<uint32_t> s{0};
        const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
        if (n <= 5 || (n % 60) == 0 || (n >= 400 && n <= 420)) {
            const uint32_t p_obj = uint32_t(ctx.r[27]) - 8140u;
            const uint32_t obj = SafeU32(p_obj);
            const uint32_t vt = (obj && obj != 0xDEADDEADu) ? SafeU32(obj) : 0;
            const uint32_t fn28 = (vt && vt != 0xDEADDEADu) ? SafeU32(vt + 28u) : 0;
            const uint32_t r28 = uint32_t(ctx.r[28]);
            const uint32_t f36_bits = SafeU32(r28 + 36u);
            float f36 = 0.0f;
            __builtin_memcpy(&f36, &f36_bits, 4);
            LOGR("CBTRACE Mov#%u obj=%08X vt=%08X fn28=%08X r29=%u r31=%u r28+16=%08X +20=%08X +32=%08X t=%.3f o+4=%08X o+8=%08X o+12=%08X o+16=%08X o+20=%08X",
                 n, obj, vt, fn28, uint32_t(ctx.r[29]) & 0xFFu, uint32_t(ctx.r[31]) & 0xFFu,
                 SafeU32(r28 + 16u), SafeU32(r28 + 20u), SafeU32(r28 + 32u), f36,
                 SafeU32(obj + 4u), SafeU32(obj + 8u), SafeU32(obj + 12u), SafeU32(obj + 16u), SafeU32(obj + 20u));
        }
    }
    __imp__sub_825DDDC0(ctx, base);
}

static std::atomic<uint32_t> g_last_ply_stat{0xFFFFFFFFu};
extern "C" void sub_8284A888(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t ply = uint32_t(ctx.r[3]);
    __imp__sub_8284A888(ctx, base);
    const uint32_t st = uint32_t(ctx.r[3]);
    const uint32_t prev = g_last_ply_stat.exchange(st, std::memory_order_relaxed);
    if (st != prev) {
        const uint32_t sfd = SafeU32(ply + 8u);
        LOGR("CBTRACE PlyStat ply=%08X sfd=%08X stat=%u (prev=%u) [2540]=%08X [2544]=%08X [2496]=%08X",
             ply, sfd, st, prev, SafeU32(sfd + 2540u), SafeU32(sfd + 2544u), SafeU32(sfd + 2496u));
    }
}

extern "C" void sub_82850868(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t a = uint32_t(ctx.r[3]);
    __imp__sub_82850868(ctx, base);
    if (n <= 4 || (n % 2000) == 0) {
        const uint32_t tbl = SafeU32(0x830F5F68u);
        const uint32_t fn20 = (tbl && tbl != 0xDEADDEADu) ? SafeU32(tbl + 20u) : 0;
        LOGR("CBTRACE EndA_0868#%u r3=%08X ret=%u tbl=%08X fn20=%08X [a+0]=%08X +4=%08X +8=%08X +12=%08X +16=%08X",
             n, a, uint32_t(ctx.r[3]), tbl, fn20,
             SafeU32(a), SafeU32(a + 4u), SafeU32(a + 8u), SafeU32(a + 12u), SafeU32(a + 16u));
    }
}

extern "C" void sub_82850998(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t a = uint32_t(ctx.r[3]);
    __imp__sub_82850998(ctx, base);
    if (n <= 4 || (n % 200) == 0) LOGR("CBTRACE EndB_0998#%u r3=%08X ret=%u lr=%08X", n, a, uint32_t(ctx.r[3]), uint32_t(ctx.lr));
}

extern "C" void sub_82851910(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t a = uint32_t(ctx.r[3]);
    const uint32_t sfd = uint32_t(ctx.r[4]);
    __imp__sub_82851910(ctx, base);
    if (n <= 4 || (n % 500) == 0) {
        const uint32_t crid = SafeU32(sfd + 2468u);
        const uint32_t crid_b4 = (crid && crid != 0xDEADDEADu) ? SafeU32(crid + 4u) : 0;
        const uint32_t a0 = SafeU32(a), acnt = SafeU32(a + 8u);
        const uint32_t a0_12 = (a0 && a0 != 0xDEADDEADu) ? SafeU32(a0 + 12u) : 0;
        const uint32_t a0_12_st = (a0_12 && a0_12 != 0xDEADDEADu) ? SafeU32(a0_12 + 12u) : 0;
        LOGR("CBTRACE EndC_1910#%u ret=%u crid=%08X c4=%08X f2464=%u a0=%08X acnt=%u a12=%08X a12_st=%08X [2496]=%u",
             n, uint32_t(ctx.r[3]), crid, crid_b4, SafeU32(sfd + 2464u), a0, acnt, a0_12, a0_12_st, SafeU32(sfd + 2496u));
    }
}

extern "C" void sub_828546A8(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t a = uint32_t(ctx.r[3]);
    __imp__sub_828546A8(ctx, base);
    if (n <= 3 || (n % 500) == 0) {
        LOGR("CBTRACE AudExec#%u a=%08X st=%u eof=%u q=%u [292]=%u [296]=%u [300]=%u [304]=%u [16]=%u [24]=%u [284]=%08X [320]=%u",
             n, a, SafeU32(a + 12u), SafeU32(a + 20u), SafeU32(a + 288u),
             SafeU32(a + 292u), SafeU32(a + 296u), SafeU32(a + 300u), SafeU32(a + 304u),
             SafeU32(a + 16u), SafeU32(a + 24u), SafeU32(a + 284u), SafeU32(a + 320u));
    }
}

extern "C" void sub_82852FA8(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 4 || (n % 200) == 0) LOGR("CBTRACE AudSetEof#%u a=%08X lr=%08X", n, uint32_t(ctx.r[3]), uint32_t(ctx.lr));
    __imp__sub_82852FA8(ctx, base);
}

extern "C" void sub_828592A8(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t r3 = uint32_t(ctx.r[3]);
    const uint32_t r4 = uint32_t(ctx.r[4]);
    const uint32_t p0 = SafeU32(r4), p4 = SafeU32(r4 + 4u);
    __imp__sub_828592A8(ctx, base);
    const uint32_t ret = uint32_t(ctx.r[3]);
    if (n <= 3 || (n >= 270 && n <= 295) || ret != 0) {
        static std::atomic<uint32_t> s_nz{0};
        const uint32_t nz = ret ? s_nz.fetch_add(1, std::memory_order_relaxed) + 1 : 0;
        if (!ret || nz <= 8 || (nz % 1000) == 0)
            LOGR("CBTRACE AudDemux#%u r3=%08X p0=%08X p4=%u ret=%d (nz=%u)", n, r3, p0, p4, int32_t(ret), nz);
    }
}

static thread_local bool t_in_adx_eof = false;
static thread_local uint32_t t_adx_eof_seq = 0;

extern "C" void sub_82854DA0(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t a = uint32_t(ctx.r[3]);
    const bool eof_mode = (SafeU32(a + 8u) == 1u);
    static std::atomic<uint32_t> s_eof_n{0};
    const uint32_t en = eof_mode ? s_eof_n.fetch_add(1, std::memory_order_relaxed) + 1 : 0;
    const bool trace_this = eof_mode && (en <= 6 || (en % 1000) == 0);
    t_in_adx_eof = trace_this;
    t_adx_eof_seq = en;
    if (trace_this) {
        LOGR("CBTRACE AdxEof#%u ENTER a=%08X f8=%u st=%08X sj=%08X f20=%08X f24=%08X f28=%08X",
             en, a, SafeU32(a + 8u), SafeU32(a + 12u), SafeU32(a + 16u),
             SafeU32(a + 20u), SafeU32(a + 24u), SafeU32(a + 28u));
    }
    __imp__sub_82854DA0(ctx, base);
    t_in_adx_eof = false;
    if (n <= 4 || (n % 500) == 0 || trace_this) {
        LOGR("CBTRACE AdxExec#%u(e%u) a=%08X f8=%u st=%08X sj=%08X f20=%08X f24=%08X f28=%08X",
             n, en, a, SafeU32(a + 8u), SafeU32(a + 12u), SafeU32(a + 16u),
             SafeU32(a + 20u), SafeU32(a + 24u), SafeU32(a + 28u));
    }
}

extern "C" void sub_829B6800(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t sj = uint32_t(ctx.r[3]), id = uint32_t(ctx.r[4]), lr = uint32_t(ctx.lr);
    __imp__sub_829B6800(ctx, base);
    if (t_in_adx_eof)
        LOGR("CBTRACE   e%u SJ_Num sj=%08X id=%u lr=%08X -> %u", t_adx_eof_seq, sj, id, lr, uint32_t(ctx.r[3]));
}

extern "C" void sub_829B67D0(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t sj = uint32_t(ctx.r[3]), id = uint32_t(ctx.r[4]), nreq = uint32_t(ctx.r[5]), out = uint32_t(ctx.r[6]), lr = uint32_t(ctx.lr);
    __imp__sub_829B67D0(ctx, base);
    if (t_in_adx_eof)
        LOGR("CBTRACE   e%u SJ_Get sj=%08X id=%u n=%d lr=%08X -> ptr=%08X len=%u", t_adx_eof_seq, sj, id, int32_t(nreq), lr, SafeU32(out), SafeU32(out + 4u));
}

extern "C" void sub_829B67E0(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t sj = uint32_t(ctx.r[3]), id = uint32_t(ctx.r[4]), ck = uint32_t(ctx.r[5]), lr = uint32_t(ctx.lr);
    if (t_in_adx_eof)
        LOGR("CBTRACE   e%u SJ_Unget sj=%08X id=%u ptr=%08X len=%u lr=%08X", t_adx_eof_seq, sj, id, SafeU32(ck), SafeU32(ck + 4u), lr);
    __imp__sub_829B67E0(ctx, base);
}

extern "C" void sub_829B67F0(PPCContext& __restrict ctx, uint8_t* base) {
    const uint32_t sj = uint32_t(ctx.r[3]), id = uint32_t(ctx.r[4]), ck = uint32_t(ctx.r[5]), lr = uint32_t(ctx.lr);
    if (t_in_adx_eof)
        LOGR("CBTRACE   e%u SJ_Put sj=%08X id=%u ptr=%08X len=%u lr=%08X", t_adx_eof_seq, sj, id, SafeU32(ck), SafeU32(ck + 4u), lr);
    __imp__sub_829B67F0(ctx, base);
}

extern "C" void sub_8284F348(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    static std::atomic<uint32_t> s_last_c4{0xFFFFFFFFu};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t sfd = uint32_t(ctx.r[3]);
    __imp__sub_8284F348(ctx, base);
    const uint32_t crid = SafeU32(sfd + 2468u);
    const uint32_t c4 = (crid && crid != 0xDEADDEADu) ? SafeU32(crid + 4u) : 0xDEADDEADu;
    const uint32_t prev = s_last_c4.exchange(c4, std::memory_order_relaxed);
    if (n <= 6 || c4 != prev || (n % 500) == 0) {
        LOGR("CBTRACE Demux#%u sfd=%08X st=%u f1848=%u f2464=%u f2496=%u f2572=%u crid=%08X c4=%08X c8=%u c12=%u c20=%08X sj2480=%08X",
             n, sfd, SafeU32(sfd + 4u), SafeU32(sfd + 1848u), SafeU32(sfd + 2464u),
             SafeU32(sfd + 2496u), SafeU32(sfd + 2572u), crid, c4,
             (crid && crid != 0xDEADDEADu) ? SafeU32(crid + 8u) : 0,
             (crid && crid != 0xDEADDEADu) ? SafeU32(crid + 12u) : 0,
             (crid && crid != 0xDEADDEADu) ? SafeU32(crid + 20u) : 0,
             SafeU32(sfd + 2480u));
    }
}

extern "C" void sub_82850968(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    if (n <= 6 || (n % 200) == 0) LOGR("CBTRACE VidSetEof#%u a=%08X lr=%08X", n, uint32_t(ctx.r[3]), uint32_t(ctx.lr));
    __imp__sub_82850968(ctx, base);
}

extern "C" void sub_8260C848(PPCContext& __restrict ctx, uint8_t* base) {
    static std::atomic<uint32_t> s{0};
    const uint32_t n = s.fetch_add(1, std::memory_order_relaxed) + 1;
    const uint32_t obj = uint32_t(ctx.r[3]);
    __imp__sub_8260C848(ctx, base);
    const uint32_t ret = uint32_t(ctx.r[3]);
    if (ret == 0 || (n % 60) == 0 || n <= 5) {
        const uint32_t snd = SafeU32(0x82E72CBCu);
        const uint32_t svt = (snd && snd != 0xDEADDEADu) ? SafeU32(snd) : 0;
        const uint32_t sfn12 = (svt && svt != 0xDEADDEADu) ? SafeU32(svt + 12u) : 0;
        LOGR("CBTRACE PlyUpd#%u obj=%08X ret=%u lastStat=%u snd=%08X svt=%08X sfn12=%08X",
             n, obj, ret, g_last_ply_stat.load(std::memory_order_relaxed), snd, svt, sfn12);
    }
}
