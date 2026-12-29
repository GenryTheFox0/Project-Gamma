"""Build the player for one disc edition.

The adapters in this folder name USA addresses and pin the generated USA code. The Europe executable holds the same
functions at other addresses. For that edition the adapters read a view of the generated code with USA addresses, and
every compiled source goes back to Europe addresses. A pin that passes on the view proves that both editions have the
same function. A live address without a known counterpart stops the build.
"""
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json, os, re

# save_tag is the CRC32 of the build name in the executable. The game writes it into HULK.SAV and rejects other builds.
EDITIONS = {
    'usa': dict(
        label='USA GameStop', folder='out',
        xex='346a73690303f6633bfdaf9850e78793fe07cdbfb8f849b89fbee320630b11f0',
        pack='pcdata.sha256', code_words=3401238, jumps=32657, service_sites=968, service_units=20,
        save_tag=0x3e911208),
    'europe': dict(
        label='Europe', folder='out-eu',
        xex='ede8b62b5d4d0357ace2e08caf06a6bd702783d1a9b036bbf405124bd84f3351',
        pack='pcdata.europe.sha256', code_words=3401386, jumps=32661, service_sites=967, service_units=20,
        save_tag=0x2b32879f),
}
NAME = os.environ.get('GAMMA_EDITION', 'usa').lower()
if NAME not in EDITIONS:
    raise SystemExit('GAMMA_EDITION must be one of ' + ', '.join(EDITIONS))
PROFILE = EDITIONS[NAME]
EUROPE = NAME == 'europe'
HERE = Path(__file__).resolve().parent
RECORDS = 'edition_blocks.json'

# Full 32-bit guest addresses, also inside sub_, loc_ and sign-extended constants. A sign-extended constant with an
# empty low half is the first instruction of a split address and stays.
ADDRESS = re.compile(r'(?:(?<=0x[fF]{8})(?!8[23][0-9A-Fa-f]{2}0000)|(?<![0-9A-Fa-f]))(8[23][0-9A-Fa-f]{6})(?![0-9A-Fa-f])')
IMAGE = range(0x82000000, 0x83110000)
ONLY = re.compile(r'(?<=_)E([23][0-9A-F]{6})\b|(?<=// )E([23][0-9A-F]{6})\b|(?<=0x)E([23][0-9A-F]{6})(?=u|\b)')
MARK = re.compile(r'^\t// ([0-9A-F]{8}) ', re.M)


class AddressMap:
    def __init__(self, path):
        runs = json.loads(path.read_text(encoding='utf-8'))['runs']
        self.usa = sorted((int(a, 16), int(b, 16), d) for a, b, d in runs)
        self.europe = sorted((a + d, b + d, -d) for a, b, d in self.usa)

    @staticmethod
    def _find(runs, address):
        i = bisect_right(runs, (address, 1 << 33, 0)) - 1
        if i >= 0 and runs[i][0] <= address < runs[i][1]:
            return address + runs[i][2]
        return None

    def to_europe(self, address):
        return self._find(self.usa, address)

    def to_usa(self, address):
        return self._find(self.europe, address)


_map = None


def addresses():
    global _map
    if _map is None:
        _map = AddressMap(HERE.parent / 'tools/europe_addresses.json')
    return _map


def _same_case(value, sample):
    return f'{value:08x}' if sample != sample.upper() else f'{value:08X}'


def _in_comment(text, at):
    start = text.rfind('\n', 0, at) + 1
    line = text[start:at]
    return '//' in line or line.lstrip().startswith('#')


def localize(text, name='source'):
    """Rewrite USA addresses in a host source as Europe addresses."""
    table = addresses()

    def swap(match):
        address = int(match[1], 16)
        if address not in IMAGE:
            return match[1]
        new = table.to_europe(address)
        if new is None:
            if _in_comment(text, match.start()):
                return match[1]
            raise ValueError(f'{name}: no Europe address for {match[1]}')
        return _same_case(new, match[1])
    text = ADDRESS.sub(swap, text)
    return text.replace(str(EDITIONS['usa']['code_words']), str(PROFILE['code_words']))


# Generated code ------------------------------------------------------------------------------------------------------

LIS = re.compile(r'addis (r\d+), r0, (-?\d+)$')
LOW = re.compile(r'(addi|lwz|lbz|lhz|lha|lfs|lfd|ld|lwa|stw|stb|sth|stfs|stfd|std|lwzu|lfsu) ([rf]\d+), (.*)$')
SKIP = ('st', 'cmp', 'b ', 'bc', 'mt', 'tw', 'dcb', 'sync', 'f')


def _moved(block, register, old, new):
    """Replace the immediate in the comment and in the statement. Subtracted constants are printed without their sign."""
    comment, code = block.split('\n', 1)
    comment, seen = re.subn(rf'(?<![\w-]){old}(?=$|\({register}\))', str(new), comment)
    form = lambda value: f'= {register}' + (f' {"-" if value < 0 else "+"} {abs(value)}ull;' if value else ';')
    count = 0
    for before, after in ((form(old), form(new)), (f'PPC_DISP({register}, {old})', f'PPC_DISP({register}, {new})')):
        count += code.count(before)
        code = code.replace(before, after)
    if not seen or not count:
        raise ValueError('Unknown immediate layout: ' + block)
    return comment + '\n' + code


def to_view(text, records):
    """Return generated Europe code with USA addresses. Store both forms of blocks whose split addresses moved."""
    table = addresses()

    def swap(match):
        new = table.to_usa(int(match[1], 16))
        return _same_case(new, match[1]) if new is not None else 'E' + match[1][1:]
    marks = list(MARK.finditer(text))
    out, last, high = [], 0, {}
    for k, mark in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(text)
        line = text[mark.end():text.index('\n', mark.end())]
        # A block is the comment and the statements of one instruction, without labels or the function's end.
        stop = min([p for p in (text.find('\nloc_', mark.start(), end), text.find('\n}', mark.start(), end)) if p >= 0]
                   or [end - 1]) + 1
        if text.find('\n}', mark.start(), end) >= 0 or line.startswith(('bclr', 'bcctr')):
            high = {} if text.find('\n}', mark.start(), end) >= 0 else high
        lis = LIS.match(line)
        if lis:
            high[lis[1]] = int(lis[2]) << 16
            continue
        low = LOW.match(line)
        if low:
            args = low[3]
            m = re.fullmatch(r'(-?\d+)\((r\d+)\)', args) or None
            base, value = (m[2], int(m[1])) if m else (None, None)
            if low[1] == 'addi':
                p = args.split(', ')
                base, value = (p[0], int(p[1])) if len(p) == 2 and p[0] != 'r0' else (None, None)
            if base in high:
                address = (high[base] + value) & 0xffffffff
                usa = table.to_usa(address) if 0x82000400 <= address < 0x82E10000 else address
                if usa is not None and usa != address:
                    moved = value + usa - address
                    if -0x8000 <= moved < 0x8000:
                        block = text[mark.start():stop]
                        view = ADDRESS.sub(swap, _moved(block, base, value, moved))
                        records[view] = block
                        out += [ADDRESS.sub(swap, text[last:mark.start()]), view]
                        last = stop
            if not low[1].startswith(('st', 'lf')) and low[2] in high:
                del high[low[2]]
        else:
            dest = re.match(r'\S+ (r\d+)', line)
            if dest and dest[1] in high and not line.startswith(SKIP):
                del high[dest[1]]
        if line.startswith(('bl ', 'bcctrl')):
            for reg in [r for r in high if int(r[1:]) < 13]:
                del high[reg]
    out.append(ADDRESS.sub(swap, text[last:]))
    return ''.join(out).replace(str(PROFILE['code_words']), str(EDITIONS['usa']['code_words']))


def from_view(text, records, name='unit'):
    """Turn an adapted unit back into Europe code. An adapter must not edit a block whose split address moved."""
    def usual(part):
        return ONLY.sub(lambda m: '8' + next(g for g in m.groups() if g), localize(part, name))
    out, last = [], 0
    for mark in MARK.finditer(text):
        pairs = records.get(mark[1])
        if not pairs:
            continue
        for view, block in pairs:
            if text.startswith(view, mark.start()):
                out += [usual(text[last:mark.start()]), block]
                last = mark.start() + len(view)
                break
        else:
            raise ValueError(f'{name}: review the changed split address at {mark[1]}')
    out.append(usual(text[last:]))
    return ''.join(out)


def _view_unit(unit, target):
    found = {}
    target.write_text(to_view(unit.read_text(encoding='utf-8-sig'), found), encoding='utf-8', newline='\n')
    return found


def write_view(generated, view, workers=4):
    """Write the USA view of the generated folder. Return the number of units."""
    view.mkdir(parents=True, exist_ok=True)
    records = {}
    units = sorted(generated.glob('ppc_recomp.*.cpp'))
    files = units + [generated / name for name in ('ppc_func_mapping.cpp', 'image_symbols.h')]
    with ProcessPoolExecutor(workers) as pool:
        for found in pool.map(_view_unit, files, [view / file.name for file in files]):
            for new, old in found.items():
                rows = records.setdefault(MARK.match(new)[1], [])
                if [new, old] not in rows:
                    rows.append([new, old])
    (view / RECORDS).write_text(json.dumps(records), encoding='utf-8')
    return len(units)


# Build step ----------------------------------------------------------------------------------------------------------

SOURCES = {'.h', '.hpp', '.inc', '.inl', '.cpp'}


class Stage:
    """Give the compiler Europe versions of the host sources, in a folder with the same layout as this one."""

    def __init__(self, root, output):
        self.folder = root / 'host'
        self.output = output
        records = root / 'source/xexrecomp_port/generated/game' / RECORDS
        self.records = json.loads(records.read_text(encoding='utf-8'))
        for file in HERE.rglob('*'):
            part = file.relative_to(HERE)
            if file.suffix not in SOURCES or part.parts[0] in ('out', 'audit') or '_test' in file.stem:
                continue
            text = file.read_text(encoding='utf-8-sig', errors='surrogateescape')
            self.write(self.folder / part, localize(text, str(part)))

    @staticmethod
    def write(target, text):
        data = text.encode('utf-8', 'surrogateescape')
        if not target.exists() or target.read_bytes() != data:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return target

    def include(self, folder):
        folder = Path(folder)
        return self.folder / folder.relative_to(HERE) if folder == HERE or HERE in folder.parents else folder

    def source(self, file):
        file = Path(file)
        if self.output not in file.parents and HERE in file.parents:
            return self.folder / file.relative_to(HERE)
        if self.output not in file.parents:
            return file
        text = file.read_text(encoding='utf-8-sig', errors='surrogateescape')
        return self.write(self.folder / 'generated' / file.name, from_view(text, self.records, file.name))
