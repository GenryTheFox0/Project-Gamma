"""Walk the generated title code: its units, its import table and its graphics functions."""
import re

UNITS = 128
RENDERERS = ('gpu/d3d12', 'gpu/d3d11', 'gpu/vulkan')
FUNCTION = re.compile(r'PPC_(?:UNOPTIMISED_)?FUNC\(__imp__sub_([0-9A-F]{8})\) \{')
GRAPHICS = range(0x82873000, 0x828A3C00)


def generated(root):
    return root/'source/xexrecomp_port/generated/game'


def title_units(jobs, root, needle=b''):
    """Yield the number, job key and raw bytes of each code unit that contains the needle."""
    for number in range(UNITS):
        key = f'ppc{number}'
        raw = jobs.get(key, generated(root)/f'ppc_recomp.{number}.cpp').read_bytes()
        if needle in raw:
            yield number, key, raw


def linked_units(jobs, source):
    """Yield the number, job key and text of each unit that still calls a linked service."""
    for number in range(UNITS):
        key = f'ppc{number}'
        if key in jobs:
            text = source(jobs[key])
            if 'GammaApi_' in text:
                yield number, key, text


def title_imports(root, source):
    """Return the library and ordinal of each import slot of the title."""
    table = source(generated(root)/'ppc_func_mapping.cpp').split('const PPCImport PPCImports[] = {', 1)[1]
    return [(library, int(ordinal)) for library, ordinal in re.findall(r'\{"([^"]+)",\s*(\d+)\}', table)]


def graphics_functions(text):
    """Yield the address, start and body of each function of the title's graphics library."""
    for match in FUNCTION.finditer(text):
        address = int(match[1], 16)
        if address in GRAPHICS:
            yield address, match.end(), text[match.end():text.index('#undef PPC_SPILL', match.end())]
