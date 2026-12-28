#pragma once
#include "cpu/ppc_context.h"
#include <cstdint>
// The operating-system boundary consumes a typed record, a call address and
// a stack cursor. Only the title invokes its compiled C filters. No fault
// is turned into a successful operation merely because its target is absent.
struct GammaFaultWalk {
    uint32_t record,pc,sp,origin,initialStack,depth,scope,pointers;
    PPCFunc* filter;
};
extern "C" void GammaFirstFilter(GammaFaultWalk* walk);
extern "C" void GammaAdvanceFilter(GammaFaultWalk* walk,int32_t action);
extern "C" [[noreturn]] void GammaTerminalFault(uint32_t cause,uint32_t pc,uint32_t sp,
    uint32_t code,uint32_t a,uint32_t b,uint32_t c,uint32_t d);
extern "C" uint64_t GammaDesktopPrompt(uint32_t stack,uint32_t caption,uint32_t body,
    uint32_t count,uint32_t options,uint32_t selected,uint32_t output,bool extended);
extern "C" uint64_t GammaDesktopMail(uint32_t stack);

// Invoked only for continuable title exceptions. Keep the title's nested
// call frame in the recompiled caller, as for other indirect function calls.
// No complete processor context is passed to the Windows exception router.
#define GAMMA_DISPATCH_FILTERS(cpu,memory) do { \
    GammaFaultWalk walk{}; \
    walk.record=uint32_t((cpu).r[3]);walk.origin=uint32_t((cpu).lr); \
    walk.initialStack=uint32_t((cpu).r[1]); \
    GammaFirstFilter(&walk); \
    while(walk.filter){ \
        uint64_t gammaSaved[8]; \
        __builtin_memcpy(gammaSaved,&(cpu).r[3],sizeof(gammaSaved)); \
        uint64_t savedSp=(cpu).r[1],savedLr=(cpu).lr; \
        const uint32_t sp=uint32_t(savedSp)-0x50u; \
        uint32_t back=__builtin_bswap32(uint32_t(savedSp)); \
        __builtin_memcpy((memory)+sp,&back,4); \
        (cpu).r[3]=walk.pointers;(cpu).r[4]=walk.sp; \
        (cpu).r[1]=sp;(cpu).lr=0; \
        walk.filter((cpu),(memory)); \
        const int32_t result=int32_t((cpu).r[3]); \
        __builtin_memcpy(&(cpu).r[3],gammaSaved,sizeof(gammaSaved)); \
        (cpu).lr=savedLr;(cpu).r[1]=savedSp; \
        GammaAdvanceFilter(&walk,result); \
    } \
    (cpu).r[3]=0; \
}while(false)
