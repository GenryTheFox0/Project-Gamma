"""Use local Ninja artifacts. Never put an upstream checkout over the legacy Source folder."""
from pathlib import Path

def build_root():
    port=Path(__file__).resolve().parents[1]
    external=port.parent
    isolated=port/'out'
    # Retain support for a deliberately preconfigured sibling NativePC workspace.
    if (not isolated.exists() and not (external/'.git').exists()
            and (external/'source/xexrecomp_port/CMakeLists.txt').is_file()
            and (external/'build/build.ninja').is_file()):
        return external
    return isolated

if __name__=='__main__':
    print(build_root())
