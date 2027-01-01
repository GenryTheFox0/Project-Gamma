"""Use local Ninja artifacts. Never put an upstream checkout over the legacy Source folder."""
from pathlib import Path
import ctypes

from gamma_edition import EUROPE, PROFILE

def build_root():
    port=Path(__file__).resolve().parents[1]
    external=port.parent
    isolated=port/PROFILE['folder']
    if EUROPE:return isolated
    # Retain support for a deliberately preconfigured sibling NativePC workspace.
    if (not isolated.exists() and not (external/'.git').exists()
            and (external/'source/xexrecomp_port/CMakeLists.txt').is_file()
            and (external/'build/build.ninja').is_file()):
        return external
    return isolated

def arguments(command):
    """Split a Ninja command as Windows does, so quoted paths with spaces stay whole."""
    count=ctypes.c_int()
    parse=ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)]
    parse.restype=ctypes.POINTER(ctypes.c_wchar_p)
    items=parse(command,ctypes.byref(count))
    if not items:raise ctypes.WinError()
    try:return [items[i] for i in range(count.value)]
    finally:
        free=ctypes.windll.kernel32.LocalFree
        free.argtypes=[ctypes.c_void_p]
        free(items)

if __name__=='__main__':
    print(build_root())
