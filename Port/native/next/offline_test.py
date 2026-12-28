from pathlib import Path
import json,re,subprocess as sp,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import build
from next.offline import specialize,START

def get(text,number):
    a=text.index('PPC_FUNC(__imp__sub_'+number+') {')
    return text[text.rindex('#define PPC_SPILL',0,a):text.index('\nPPC_WEAK_FUNC',a)]+'\n'

article=build.source(build.tmp/'linked_unit_26.cpp')
messages=build.source(build.tmp/'api_xam_xam.cpp')
pc,profile=specialize(article,messages,build.one)
f=profile.index('    if(a[0]==0xFCu){')
end=profile.index('    if (a[0]==0xFB',f)
program=r'''
#include "cpu/ppc_ops.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <array>
void ppc_icall(PPCContext&,uint8_t*,uint32_t){std::abort();}
unsigned probes,entered;
uint64_t args[3];uint32_t status;
void GammaApi_XamGetSystemVersion(PPCContext& c,uint8_t*){c.r[3]=0x20198601;}
void GammaApi_XexGetModuleHandle(PPCContext& c,uint8_t* b){
    ++probes;auto* p=(uint32_t*)(b+uint32_t(c.r[4]));*p=0x01000000u;c.r[3]=0;
}
void GammaApi_XexGetProcedureAddress(PPCContext& c,uint8_t* b){
    ++probes;assert(c.r[4]==36||c.r[4]==80);*(uint32_t*)(b+uint32_t(c.r[5]))=0;c.r[3]=0xC0000034;
}
void GammaApi_NetDll_XNetStartup(PPCContext& c,uint8_t*){
    assert(c.r[3]==args[0]&&c.r[4]==args[1]);++entered;c.r[3]=status;
}
void GammaApi_NetDll_WSAStartup(PPCContext& c,uint8_t*){
    assert(c.r[5]==args[2]);GammaApi_NetDll_XNetStartup(c,nullptr);
}
uint32_t service(const uint32_t* a){
''' + profile[f:end]+r'''
    return 17;
}
void GammaApi_XMsgInProcessCall(PPCContext& c,uint8_t*){
    uint32_t q[]{uint32_t(c.r[3]),uint32_t(c.r[4])};
    c.r[3]=service(q);
}
'''
for addr in START:
    program+=get(article,addr).replace('__imp__sub_','ref_')
    program+=get(pc,addr)
for addr in ['824C1FA0','824C1D80']:
    program+=get(pc,addr)
program+=r'''
int main(){
    std::array<uint8_t,65536> mem{};
    PPCContext c{};c.r[1]=0xD000;c.lr=0x1F124;
    for(unsigned i=0;i<4096;i++){
        c.r[29]=0xFEC0ull+i;c.r[30]=i;c.r[31]=~i;
        status=(i&1)?0u:10000u+i;
        for(int p=0;p<3;p++)c.r[3+p]=args[p]=uint32_t(0x9E3779B9u*(i+3+p));
        for(auto pair:{std::pair{ref_824BEF40,__imp__sub_824BEF40},std::pair{ref_824C2FA0,__imp__sub_824C2FA0}}){
            auto a=c,b=c;probes=entered=0;
            pair.first(a,mem.data());
            assert(probes==2&&entered==1);
            probes=entered=0;
            pair.second(b,mem.data());assert(!probes&&entered==1&&b.r[3]==status);
            assert(a.r[3]==b.r[3]&&a.r[1]==b.r[1]&&a.lr==b.lr);
            for(unsigned k=14;k<32;k++)assert(a.r[k]==b.r[k]);
        }
    }
    auto leaf=c;
    __imp__sub_824C1D80(leaf,mem.data());assert(leaf.r[3]==0);
    c.r[3]=22;c.r[4]=0x800;
    __imp__sub_824C1FA0(c,mem.data());assert(c.r[3]==1229);
    uint32_t a[2]={0xFCu,0x58020};assert(service(a)==0x80151100);
    a[0]=0xFB;assert(service(a)==17);a[0]=0xFC;a[1]=0x58023;assert(service(a)==17);
    std::puts("PASS 8192 startup pairs, 0 module probes, offline logon/device/friends and unaffected XGI routes");
}
'''
plan=json.loads(sp.check_output(['ninja','-C',build.build,'-t','compdb','-x']))
item=next(v for v in plan if v['output'].endswith('/runtime/xam/xam.cpp.obj') and 'HulkXexNative.dir/' in v['output'])
cc=item['command'].split(' -MD -MT ')[0].split()
with tempfile.TemporaryDirectory() as temp:
    exe=Path(temp)/'offline.exe'
    sp.run(cc+['-UNDEBUG','-x','c++','-','-o',str(exe),'-Xlinker','/threads:1'],cwd=build.build,input=program.encode(),check=True,creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW)
    test=sp.run([exe],cwd=temp,check=True,capture_output=True,timeout=10,creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW)
    print(test.stdout.decode().strip())
