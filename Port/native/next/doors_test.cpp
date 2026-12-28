#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "cpu/ppc_ops.h"
#include "core/log.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <io.h>

namespace gamma_doors { double gain(const uint8_t*, uint32_t, uint32_t, double, double); }
namespace logx { void Write(Level, const char*, ...) { std::abort(); } }

// No world is live, so activating an island or dispatching outside the
// actual hkpKeyframedRigidMotion velocity setters must fail this test.
PPC_FUNC(sub_82503290) { std::abort(); }
PPC_FUNC(__imp__sub_824F72A8) { std::abort(); }
void ppc_icall(PPCContext&, uint8_t*, uint32_t) { std::abort(); }
#define sub_824CBDE8 __imp__sub_824CBDE8
#define sub_824F7828 __imp__sub_824F7828
#define sub_8256C490 __imp__sub_8256C490
// TITLE ROUTINES

namespace {
constexpr uint32_t owner=0x12000, controller=0x13000, body=0x14000, list=0x15000;
constexpr uint32_t link=0x16000, hinge=0x17000, world=0x18000, stack=0x30000;
constexpr uint32_t tick=0x82e2c804, active=0x82e2d040, step=0x820011f4;
constexpr uint32_t codeStart=0x82110000, motion=0x8204aefc;
constexpr float horizon=1.0f/30;
std::array<PPCFunc*, ((0x824FA998 - codeStart)/4)+1> table{};
uint8_t* mem;

void read(void* data, size_t n) { assert(std::fread(data, 1, n, stdin) == n); }
float real(uint32_t p) { return float(ppc_ldf32(mem+p)); }
void store(uint32_t p, float f) { ppc_stf32(mem+p, f); }
void word(uint32_t p, uint32_t v) { ppc_st32(mem+p, v); }

void setup() {
    _setmode(_fileno(stdin), _O_BINARY);
    mem = static_cast<uint8_t*>(VirtualAlloc(nullptr, 1ull<<32, MEM_RESERVE, PAGE_NOACCESS));
    assert(mem && VirtualAlloc(mem+0x10000, 0x30000, MEM_COMMIT, PAGE_READWRITE));
    for (unsigned i=0; i!=2; ++i) {
        uint32_t p=0, n=0;
        read(&p, 4); read(&n, 4);
        assert(p>=0x82000000 && p<0x82e40000 && n<1000000);
        assert(VirtualAlloc(mem+p, n, MEM_COMMIT, PAGE_READWRITE));
        read(mem+p, n);
    }
    assert(real(step)==1.0f/60);
    assert(ppc_ld32(mem+motion+64)==0x824FA988);
    assert(ppc_ld32(mem+motion+68)==0x824FA998);
    assert(ppc_ld32(mem+0x8204E724+16)==0x825200D8);
    assert(ppc_ld32(mem+0x82004070+12)==0x826FBC30);
    table[(0x824FA988-codeStart)/4] = __imp__sub_824FA988;
    table[(0x824FA998-codeStart)/4] = __imp__sub_824FA998;
    store(world+20, real(step));
    mem[active]=1;
}

void bind(bool master) {
    word(owner+244,controller);
    word(controller,0x82004070);
    word(body+208,motion);
    word(body+152, master ? list : 0);
    ppc_st16(mem+body+156, master ? 2 : 0);
    word(body+160, master ? 0 : list);
    word(body+164, master ? 0 : 2);
    word(list,0);
    word(list+4, master ? 0 : link);
    word(list+48, master ? link : 0);
    word(link+12,hinge);
    word(link+20,master ? body : 0x19000);
    word(link+24,master ? 0x19000 : body);
    word(hinge,0x8204E724);
}

using Velocity=std::array<float,8>;
float pivotSpeed() {
    // At the authored rest orientation, body B's local hinge pivot is the
    // world position at +272 plus the translation of the +96 hinge frame.
    // 82532BB0 evaluates the velocity of that point, including rotation.
    constexpr uint32_t point=0x1a000, out=0x1a010;
    for (unsigned i=0; i!=12; i+=4) store(point+i,real(body+272+i)+real(hinge+144+i));
    PPCContext ctx{};
    ctx.r[3]=body;
    ctx.r[4]=point;
    ctx.r[5]=out;
    __imp__sub_82532BB0(ctx,mem);
    auto x=real(out), y=real(out+4), z=real(out+8);
    return std::sqrt(x*x+y*y+z*z);
}

Velocity command(PPCFunc* routine, float dt, float x, float yaw) {
    // Input at 821F1D2C: a hand target matrix on the title stack and the
    // actual body's center of mass, world orientation and local offset.
    const float s=std::sin(yaw), c=std::cos(yaw);
    const float pose[16]={c,0,s,0, 0,1,0,0, -s,0,c,0,
                         x,real(body+276),real(body+280),1};
    for (int i=0; i!=16; ++i) store(stack+464+4*i,pose[i]);
    store(owner+280,dt);
    PPCContext ctx{};
    ctx.table=table.data();
    ctx.r[1]=stack;
    ctx.r[24]=body;
    ctx.r[31]=owner;
    ctx.f[30]=1;
    routine(ctx,mem);
    assert(real(owner+280)==0);
    Velocity v{};
    for (int i=0; i!=8; ++i) v[i]=real(body+416+4*i);
    return v;
}

unsigned steps(float dt) {
    store(tick,dt);
    PPCContext ctx{};
    ctx.r[1]=stack;
    ctx.r[31]=world;
    plan_steps(ctx,mem);
    assert(ctx.r[28]<=4);
    return unsigned(ctx.r[28]);
}

void unchanged(float dt) {
    auto a=command(original,dt,1.25f,0.2f);
    auto b=command(candidate,dt,1.25f,0.2f);
    assert(!std::memcmp(a.data(),b.data(),sizeof(a)));
}

void compare() {
    // Data after the vtable includes the authored axes, pivots, friction
    // and limited angle range. The adapter may only change the gain.
    std::array<uint8_t,220> before{};
    std::memcpy(before.data(),mem+hinge+4,before.size());
    const float x=real(body+272)+0.25f;
    const auto at30=command(original,horizon,x,0.2f);
    assert(std::fabs(at30[0])>0.1f && std::fabs(at30[5])>0.1f);
    const float pivot30=pivotSpeed();
    assert(pivot30>0.1f);
    for (float dt : {1.f/24,horizon,1.f/45,1.f/60,1.f/90,1.f/120,1.f/144,1.f/240}) {
        const auto ref=command(original,std::max(dt,horizon),x,0.2f);
        const auto out=command(candidate,dt,x,0.2f);
        assert(!std::memcmp(ref.data(),out.data(),sizeof(out)));
        for (auto v:out) assert(std::isfinite(v));
        if (dt<horizon) {
            assert(pivotSpeed()==pivot30);
            const auto stock=command(original,dt,x,0.2f);
            assert(std::fabs(stock[0])>std::fabs(out[0]));
            assert(std::fabs(stock[5])>std::fabs(out[5]));
            assert(std::abs(pivotSpeed()*dt - pivot30*horizon) < 0.0001f);
        }
    }
    for (auto v:command(candidate,0,x,0.2f)) assert(v==0);
    assert(!std::memcmp(before.data(),mem+hinge+4,before.size()));
    word(owner+244,0); unchanged(1.f/60); // released
    word(owner+244,controller);
    word(controller,0); unchanged(1.f/120);
    word(controller,0x82004070);
    word(hinge,0x8204aefc); unchanged(1.f/60); // another constraint
    word(hinge,0x8204E724);
    word(link+20,0); word(link+24,0); unchanged(1.f/60); // detached
    word(link+24,body);
    ppc_st16(mem+body+156,0); word(body+164,0); unchanged(1.f/60);
}

struct Motion { float peak=0, error=0; unsigned frames=0, ticks=0, skipped=0, doubled=0; };
Motion run(PPCFunc* routine, unsigned rate, bool jitter) {
    // A repeatable 0.25-unit target change. Replay the title's actual
    // fixed-step counts against the emitted velocity, without a solver.
    Motion m{};
    const float start=real(body+272)+real(body+352);
    const float x=real(body+272)+0.25f;
    store(body+304,start);
    store(world+24,0);
    for (unsigned frame=0; frame<rate; ++frame) {
        const float delta=1.f/rate + (jitter ? (frame%2 ? 0.001f : -0.001f) : 0);
        unsigned n=steps(delta);
        const auto v=command(routine,delta,x,0);
        m.peak=std::max(m.peak,std::abs(v[0]));
        ++m.frames;
        m.ticks+=n;
        m.skipped+=n==0;
        m.doubled+=n==2;
        for (unsigned i=0; i<n; ++i) store(body+304, real(body+304)+real(step)*v[0]);
    }
    m.error=std::abs(real(body+304)-start-0.25f);
    return m;
}

void track() {
    // A held object moving continuously must still follow the carry point.
    // At 60 Hz one step of lag is the equilibrium for a two-step horizon.
    constexpr float speed=6.0f;
    const float x=real(body+272), start=x+real(body+352);
    store(body+304,start);
    for (unsigned frame=1; frame<=120; ++frame) {
        const float target=x+speed*real(step)*frame;
        auto v=command(candidate,real(step),target,0);
        store(body+304,real(body+304)+real(step)*v[0]);
        const auto lag=target+real(body+352)-real(body+304);
        assert(lag>=0 && lag<=speed*real(step)+1e-5f);
        if (frame==120) {
            assert(std::abs(v[0]-speed)<0.0001f);
            std::printf("60 fps constant motion: speed=%.5g target=%.5g lag=%.6g s\n",
                        v[0],speed,lag/speed);
        }
    }
}
}

int main() {
    setup();
    uint32_t doors=0;
    read(&doors,4);
    assert(doors==37);
    for (unsigned i=0;i<doors;++i) {
        read(mem+body,512); read(mem+hinge,224);
        assert(real(hinge+196)<real(hinge+200));
        assert(real(body+224)==1 && real(body+244)==1 && real(body+264)==1);
        for (bool master : {false,true}) { bind(master); compare(); }
    }
    std::puts("37 authored door pivots x 2 list layouts: corrected >30 fps point velocities "
              "match the same hand target at 30 fps");
    bind(false);
    track();
    for (unsigned rate : {30,60,61,90,120,144}) {
        for (bool jitter : {false,true}) {
            if (jitter && rate!=60) continue;
            auto a=run(original,rate,jitter);
            auto b=run(candidate,rate,jitter);
            assert(a.ticks==b.ticks && b.ticks>=59 && b.ticks<=60);
            assert(b.peak<=7.501f && b.error<1e-5f);
            if (rate==30) assert(a.peak==b.peak && a.error==b.error);
            else assert(a.peak>b.peak);
            if (rate==120) assert(a.error>0.24f && b.error<0.0001f);
            std::printf("%3u fps%s: steps=%u skipped=%u doubled=%u peak=%.6g -> %.6g "
                        "final error=%.6g -> %.6g\n",rate,jitter?" +/-1ms":"",a.ticks,
                        a.skipped,a.doubled,a.peak,b.peak,a.error,b.error);
        }
    }
    assert(VirtualFree(mem,0,MEM_RELEASE));
    std::puts("PASS: title step planner, matrix/quaternion, keyframe velocities, both array layouts, "
              "unchanged controls and hinge data. No live solver or player.");
}
