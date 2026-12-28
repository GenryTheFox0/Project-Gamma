def platform(here,sdk,objects,source,put,one):
    # Compile the tested Windows implementation once; keep unrelated
    # exception, timer and file handlers from the unmodified runtime.
    kern=source(objects['kernel/xboxkrnl'])
    pos=kern.index('constexpr uint32_t kTlsSlotCount = 64;')
    kern=kern[:kern.rindex('namespace {',0,pos)]+kern[kern.index('// the image: its XEX header fields',pos):]
    i=kern.index('KERNEL_EXPORT(0x84, KeQuerySystemTime)')
    kern=kern[:i]+kern[kern.index('// (mode, alertable, interval)',i):]
    objects['kernel/xboxkrnl']=put('xboxkrnl.cpp',kern)
    rtl=source(sdk/'kernel/rtl.cpp')
    part=rtl[rtl.index('namespace {'):rtl.index('// strings: ANSI_STRING')]
    if part.count('KERNEL_EXPORT(')!=7:raise RuntimeError('Changed RTL table')
    objects['kernel/rtl']=put('rtl.cpp',one(rtl,part,''))
    threads=one(source(sdk/'kernel/threads.cpp'),'    t.tls_slots.assign(kTlsSlots, 0);','')
    objects['kernel/threads']=put('threads.cpp',threads)
    objects['+win_platform']=here/'win_platform.cpp'
