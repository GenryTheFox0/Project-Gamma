"""Correct XDK6534 extended-register unpack selection in generated units only."""
import re
# See ReXGlue src/codegen/instruction_dispatch.cpp DispatchInstruction.
# The unpack pair with the extended VA field == 0x60 expands signed halfwords.
_PAIR = re.compile(r'(?m)^([ \t]*// ([0-9A-Fa-f]{8}) vupk)([hl])sb128 (v\d+), v96, (v\d+)\n([ \t]*)\4 = ppc_vupk\3sb\(\5\);')
def correct(block, expected):
    def fix(m):
        prefix,ip,half,out,src,indent=m.groups()
        return (f"{prefix}{half}sh128 {out}, v96, {src}\n"
                f"{indent}{out} = ppc_vupk{half}sh({src});")
    result,changed=_PAIR.subn(fix,block)
    if changed!=expected:
        raise RuntimeError(f"VMX128 unpack count {changed} vs {expected}. Check generated code and source revision.")
    return result
