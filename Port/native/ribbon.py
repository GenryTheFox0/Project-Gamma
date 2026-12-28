"""Preserve ownership of EoR trail textures through the last queued draw.

The Xbox game calls 825D2C68 to retire a visual. It calls virtual +12 first,
sets the byte at +4 and queues deletion. A concurrent render list can still
visit the marked strip in 825C7BC8 and forward +116/+120 to its material.
Keep these two original references alive until that very object's destructor.
"""
def protect(text,one,trace=False):
    live='PPC_FUNC(__imp__sub_8262ADA0) {'
    end='PPC_FUNC(__imp__sub_8262AE88) {'
    for a in ('8262A0B8 stw r11, 116(r31)','8262A0C0 stw r11, 120(r31)',
              '8262A188 bl 0x825CC048','8262A198 bl 0x825CC048',
              '8262ADC8 bl 0x825CBFD0','8262ADDC bl 0x825CBFD0',
              '8262ADCC stw r30, 116(r31)','8262ADE0 stw r30, 120(r31)',
              '8262AF04 bl 0x8262AE88'):
        assert text.count('// '+a)==1,a
    def report(where):
        return ('GammaStripTrace("'+where+'",self, uint32_t(ctx.lr));' if trace else '')
    if trace:text='extern "C" void GammaStripTrace(const char*,unsigned,unsigned);\n'+text
    text=one(text,live,'''static void GammaReleaseStripTextures(PPCContext& __restrict ctx,uint8_t* base);
PPC_FUNC(__imp__sub_8262ADA0) {
    const uint32_t self=uint32_t(ctx.r[3]);
    // Only the queue-retire callback of the USA strip visual, never direct frees.
    if(uint32_t(ctx.lr)==0x825D2C94u && ppc_ld32(PPC_DISP(self,0))==0x8206A09Cu) {
        '''+report('keep')+'''
        return;
    }
    '''+report('other')+'''
    GammaReleaseStripTextures(ctx,base);
}
static void GammaReleaseStripTextures(PPCContext& __restrict ctx,uint8_t* base) {''')
    return one(text,end,end+'''
    {
        const auto caller=ctx.r[3];
        const uint32_t self=uint32_t(caller);
        // Only retired objects. The original routine decrements both references
        // and clears both fields. Keep the current ABI for the destructor.
        if(ppc_ld32(PPC_DISP(self,0))==0x8206A09Cu && ppc_ld8(PPC_DISP(self,4))==1) {
            '''+report('free')+'''
            const auto saved_lr=ctx.lr;
            GammaReleaseStripTextures(ctx,base);
            ctx.lr=saved_lr;
            ctx.r[3]=caller;
        }
    }''')
