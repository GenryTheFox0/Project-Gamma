"""Compile and run the exclusive-access test of desktop_sync.hpp."""
from test_bench import NATIVE,compiler,include,scratch
with scratch('Gamma-sync-') as work:
    work.run([work.build('sync',[compiler(),'-std=c++20','-O2',*include(NATIVE)],NATIVE/'audit/check_desktop_sync.cpp',
                         '-lsynchronization')],timeout=25)
