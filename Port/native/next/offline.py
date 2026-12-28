"""Static startup of the PC socket libraries and offline Live status.

Runs on the already-linked units. The two wrappers are revision-checked:
their only operation is a versioned probe for an optional XAM export,
followed by the same normal startup used for all 0.4.3 gameplay.
"""
import re

START = {
    '824BEF40':('NetDll_XNetStartup',80,0x824befdc),
    '824C2FA0':('NetDll_WSAStartup',36,0x824c303c),
}
def specialize(unit, msg, one):
    for addr,(name,ordinal,pc) in START.items():
        anchor='PPC_FUNC(__imp__sub_'+addr+') {'
        if unit.count(anchor)!=1:raise RuntimeError('Unexpected USA startup '+addr)
        first=unit.index(anchor)
        end=unit.index('\n}',first)+2
        old=unit[first:end]
        calls=re.findall(r'GammaApi_(\w+)\(ctx, base\)',old)
        if calls!=['XamGetSystemVersion','XexGetModuleHandle','XexGetProcedureAddress',name] or \
           old.count('addi r4, r0, '+str(ordinal)+'\n')!=1 or old.count('// %08X bl '%pc)!=1:
            raise RuntimeError(f'Unsupported socket startup layout {addr}: {calls!r}')
        unit=one(unit,old,anchor+'\n    GammaApi_'+name+'(ctx, base);\n}')
    # The single-player title has a local profile. It cannot provide a
    # Live logon handle or online service endpoint. The original callers
    # branch on a failed HRESULT and never consume the output on failure.
    # In particular the service query has a service number, not a pointer.
    code="""    if(a[0]==0xFCu){
        switch(a[1]){
        case 0x58004u: // no online logon id
        case 0x58020u: // online friends cannot be enumerated
            return 0x80151100u;
        case 0x58007u: // see 824C1FEC, mapped to ERROR_CONNECTION_INVALID
            return 0x80151802u;
        }
    }
"""
    anchor='GAMMA_LINKED_API(::kernel::Library::Xam,0x1F4,XMsgInProcessCall) {\n'
    msg=one(msg,anchor,anchor+code)
    return unit,msg

def adapt(jobs,source,put,one):
    unit,api=specialize(source(jobs['ppc26']),source(jobs['xam/xam']),one)
    jobs['ppc26']=put('pc_endpoint.cpp',unit)
    jobs['xam/xam']=put('pc_profile_messages.cpp',api)
