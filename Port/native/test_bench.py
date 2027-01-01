"""Shared bench of the offline native tests: build paths, compiler commands, private folders, title code and data.

The tests read the prepared workspace (out or out-eu) and the overlays of the last player build. Nothing here starts
the game or writes outside the folder given to Scratch, except the USA header of a Europe workspace.
"""
from contextlib import contextmanager
from functools import cache
from pathlib import Path
import argparse
import ctypes
import json
import os
import re
import shutil
import struct
import subprocess as sp
import tempfile

from gamma_workspace import arguments, build_root
import gamma_edition as edition
from source_edit import digest, source

NATIVE = Path(__file__).resolve().parent
PORT = NATIVE.parent
ROOT = build_root()
BUILD = ROOT / 'build'
RUNTIME = BUILD / '_deps/hulk_xex_sdk-src/runtime'
GENERATED = ROOT / 'source/xexrecomp_port/generated/game'
PLAYER = PORT / ('Candidate-Europe' if edition.EUROPE else 'Candidate')
# Private game files: the folder in GAMMA_TEST_DATA, or Port/QA.
QA = Path(os.environ.get('GAMMA_TEST_DATA', PORT / 'QA'))
BANK = QA / 'StaticCity/assets/data/xenon'
TITLE_PACK = QA / 'Awards/Gamma-PC.gdat'
CATALOGUE = QA / 'Awards/catalogue.xdbf'
INCLUDES = tuple(NATIVE / name for name in ('base', '.', 'ui', 'base/ui', 'base/mods'))
QUIET = sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW
LINK = ('-fuse-ld=lld', '-Xlinker', '/threads:1')
GUEST_FLAGS = ('-O2', '-march=x86-64-v2', '-fno-strict-aliasing', '-ffp-contract=off', '-fno-math-errno',
               '-D_CRT_SECURE_NO_WARNINGS', '-std=gnu++20', '-DHULK_XEX_STATIC_BUILTIN')
WINDOWS_1803 = ('-D_WIN32_WINNT=0x0A00', '-DNTDDI_VERSION=0x0A000005')


# Workspace -----------------------------------------------------------------------------------------------------------

def overlay(name):
    """Find a generated source or object, in the stock output first and then in the last player build."""
    for folder in (NATIVE / 'out', PLAYER):
        if (folder / name).is_file():
            return folder / name
    raise FileNotFoundError(f'No {name} in native/out or {PLAYER.name}. Run BuildPlayer.ps1 first.')


def private_input(path):
    """Return a local game file that is never part of the repository."""
    if not path.is_file():
        raise FileNotFoundError(f'This test needs the private file {path}. See "Native tests" in Port/README.md.')
    return path


def find_unit(folder, number, *prefixes):
    """Return the first existing overlay of a code unit, in the given order of prefixes."""
    return next(path for path in (folder / f'{prefix}_{number}.cpp' for prefix in prefixes) if path.exists())


# Compiler ------------------------------------------------------------------------------------------------------------

def include(*folders):
    return [item for folder in folders for item in ('-I', str(folder))]


def compiler():
    return shutil.which('clang++.exe') or str(Path(os.environ['ProgramFiles']) / 'LLVM/bin/clang++.exe')


@cache
def compile_plan():
    """Read the existing Ninja plan. No target is built."""
    return json.loads(sp.check_output(['ninja', '-C', BUILD, '-t', 'compdb', '-x'], creationflags=QUIET))


def usa_header():
    """Europe overlays are written in USA addresses, so give them a USA version of the shared header."""
    target = GENERATED / 'ppc_recomp_shared.h'
    if not target.exists():
        original = ROOT / 'disc' / target.relative_to(ROOT / 'source')
        with tempfile.NamedTemporaryFile('w', dir=GENERATED, suffix='.h', delete=False, encoding='utf-8') as file:
            file.write(edition.to_view(source(original), {}))
        os.replace(file.name, target)


def unit_flags(key):
    """Return the real compile command of a unit, without its input and output."""
    label = ('app/main' if key == '+settings' else 'cpu/dispatch' if key.startswith('+') else
             'ppc_recomp.' + key[3:] if re.fullmatch(r'ppc\d+', key) else key)
    job, = (job for job in compile_plan() if 'HulkXexNative.dir/' in job['output']
            and job['output'].endswith('/' + label + '.cpp.obj'))
    flags = arguments(job['command'].split(' -MD -MT ')[0])
    if edition.EUROPE:
        usa_header()
        real = (ROOT / 'disc' / GENERATED.relative_to(ROOT / 'source')).as_posix()
        flags = [flag.replace(real, GENERATED.as_posix()) for flag in flags]
    return flags


def adapter_flags(key):
    """Return the compile command of an overlay, with the include folders of the player build."""
    return unit_flags(key) + include(*INCLUDES, (RUNTIME / key).parent) + ['-DNOMINMAX']


# Private folders and processes ---------------------------------------------------------------------------------------

def low_priority():
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()


class Scratch:
    """A private folder for the files and processes of one test."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.env = {name: value for name, value in os.environ.items()
                    if not name.startswith(('GAMMA_QA_', 'GAMMA_COMPARE_'))}
        self.env.update(TEMP=str(self.folder), TMP=str(self.folder))

    def __truediv__(self, name):
        return self.folder / name

    def put(self, name, text):
        path = self.folder / name
        path.write_bytes(text.encode('utf-8'))
        return path

    def run(self, command, *, input=None, timeout=180, quiet=False, env=None):
        """Run a command at low priority, show its output and return what it printed."""
        result = sp.run(command, cwd=self.folder, env={**self.env, **(env or {})}, capture_output=True, timeout=timeout,
                        input=input.encode('utf-8') if isinstance(input, str) else input, creationflags=QUIET)
        output, errors = (data.decode('utf-8', 'replace').replace('\r\n', '\n')
                          for data in (result.stdout, result.stderr))
        for text in (errors[:8000], '' if quiet and not result.returncode else output):
            if text.strip():
                print(text.rstrip('\n'), flush=True)
        result.check_returncode()
        return output

    def check_syntax(self, key, file):
        self.run(adapter_flags(key) + ['-fsyntax-only', file])
        print('PASS syntax', key, flush=True)

    def check_changed(self, before, jobs):
        """Check the syntax of every overlay that an adapter replaced or added."""
        for key, file in jobs.items():
            if before.get(key) != file:
                self.check_syntax(key, file)

    def build(self, name, flags, *inputs, code=None):
        """Compile and link a test program. Code is passed on standard input."""
        exe = self.folder / (name + '.exe')
        self.run([*flags, '-UNDEBUG', *include(NATIVE), *inputs, *(('-x', 'c++', '-') if code is not None else ()), *LINK, '-o', exe],
                 input=code)
        return exe

    def trace(self, command, **options):
        """Run a program that calls writeTrace. Return the trace and the JSON report it printed."""
        report = json.loads(self.run(command, quiet=True, **options))
        values = (self / 'memory_values.bin').read_bytes()
        if len(values) != report['samples'] * 4:
            raise RuntimeError(f'Incomplete trace of {command[0]}')
        return values, report


@contextmanager
def scratch(prefix, folder=None):
    with tempfile.TemporaryDirectory(prefix=prefix, dir=folder) as name:
        yield Scratch(name)


def run_with_dispatch(code):
    """Build and run a test against the title's function table."""
    with scratch('gamma-dispatch-') as work:
        work.run([work.build('test', unit_flags('cpu/dispatch'), code=code)], timeout=30)


def syntax_requested(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--syntax', action='store_true', help='also check the syntax of the changed overlays')
    return parser.parse_args().syntax


def candidate_arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--temp', type=Path, help='parent of the temporary test folder')
    parser.add_argument('--candidate', type=Path, help='folder with the overlays of a player build')
    return parser


def overlay_arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--baseline', required=True, type=Path, help='folder with the overlays of a player build')
    parser.add_argument('--work', required=True, type=Path, help='private folder for the results')
    parser.add_argument('--syntax', action='store_true', help='also check the syntax of every changed overlay')
    return parser


def private_work(baseline, work):
    """Create the work folder, unless it overlaps the overlays or holds a game."""
    baseline, work = baseline.resolve(strict=True), work.resolve()
    if (baseline == work or baseline in work.parents or work in baseline.parents or
            any((work / name).exists() for name in ('GAMMA.exe', 'GammaBeta4.exe', 'HULK.SAV', 'Gamma', 'Gamma.version'))):
        raise ValueError('Use a separate private folder for --work')
    work.mkdir(parents=True, exist_ok=True)
    return baseline, Scratch(work)


def overlay_session(parser):
    """Read the arguments of an overlay test. Return them, the overlay folder and the private work folder."""
    args = parser.parse_args()
    return args, *private_work(args.baseline, args.work)


# Title code ----------------------------------------------------------------------------------------------------------

def title_unit(number):
    return source(GENERATED / f'ppc_recomp.{number}.cpp')


def title_function(unit, address, name=None):
    """Return one complete public title function, optionally with a new name."""
    at = unit.index(f'PPC_FUNC(__imp__sub_{address})')
    body = unit[unit.rindex('#define PPC_SPILL', 0, at):unit.index(f'PPC_WEAK_FUNC(sub_{address},', at)]
    if body.count('PPC_FUNC(') != 1:
        raise ValueError(f'Changed function layout at {address}')
    return body.replace('__imp__sub_' + address, name) if name else body


def title_body(unit, address, local=False):
    """Return a public or file-local title function without the declarations after it."""
    at = unit.index(f'static void local_sub_{address}(PPCContext& __restrict ctx, uint8_t* base) {{' if local else
                    f'PPC_FUNC(__imp__sub_{address}) {{')
    end = unit.index('\n}', at) + 2
    while unit.startswith('\n#undef ', end):
        end = unit.index('\n', end + 1)
    return unit[unit.rindex('#define PPC_SPILL', 0, at):end] + '\n'


def refused(*names):
    """Return stubs of title functions that the tested code must not reach."""
    return ''.join(f'PPC_FUNC({name}) {{ std::fprintf(stderr, "Unexpected {name}\\n"); std::abort(); }}\n'
                   for name in names)


def routine_table(addresses, prefix='sub_'):
    """Return the C++ rows that pair each title address with its compiled routine."""
    return ','.join(f'{{0x{address}u,{prefix}{address}}}' for address in addresses.split())


def reference_functions(selection, prefix):
    """Rename title functions, so they can be linked beside their replacements."""
    from vmx128 import correct
    declarations, bodies = [], []
    for number, addresses in selection.items():
        unit = title_unit(number)
        if number == 66:
            unit = correct(unit, 13)
        for address in addresses.split():
            declarations.append(f'PPC_EXTERN_FUNC({prefix}_{address});')
            bodies.append(re.sub(r'\b(?:__imp__|local_)?sub_([0-9A-F]{8})\b', prefix + r'_\1',
                                 title_function(unit, address)))
    return '\n'.join(declarations + bodies)


# Title data ----------------------------------------------------------------------------------------------------------

def asset_index(bank):
    """Yield the group, key, offset, size and kind of every record in a disc's archives."""
    index = private_input(bank / 'index.ind').read_bytes()
    groups = struct.unpack_from('>53I', index, 4)
    for i in range(0, 52, 2):
        name_at, start, end = groups[i:i+3]
        name = index[name_at:start].split(b'\0')[0].decode('ascii')
        count = abs(struct.unpack_from('>i', index, start)[0])
        records = start + 4 + 4*count
        if records + 12*count > end:
            raise ValueError('Bad asset index')
        for j in range(count):
            key, = struct.unpack_from('>I', index, start + 4 + 4*j)
            yield name, key, *struct.unpack_from('>III', index, records + 12*j)


class TitleData:
    """The data package of the USA title: jump targets and memory ranges. Nothing is extracted to disk."""
    FIRST, END = 0x82110000, 0x8219F920
    HEADER = 80

    def __init__(self, path=TITLE_PACK, expected=None):
        self.pack = private_input(Path(path)).read_bytes()
        if digest(path) != (expected or source(NATIVE / 'pcdata.sha256').strip()):
            raise ValueError(f'{path} is not the verified USA data package')
        size = (self.END - self.FIRST) // 4
        self.jumps = self.pack[self.HEADER:self.HEADER + size]
        self.targets = struct.unpack(f'<{size // 4}I', self.jumps)
        self._at = self.HEADER + size
        for imports in (True, False):
            for _ in range(self._next()):
                self._skip(self._next())
                self._skip((self._next() if imports else 1) * 8)
        self.ranges = []
        for _ in range(self._next()):
            address, length = self._next(), self._next()
            self.ranges.append((address, address + length, self._at))
            self._skip(length)

    def _skip(self, size):
        self._at += size

    def _next(self):
        value, = struct.unpack_from('<I', self.pack, self._at)
        self._at += 4
        return value

    def target(self, address):
        """Follow a jump table entry to the compiled function."""
        if self.FIRST <= address < self.END and address % 16 == 0:
            return self.targets[(address - self.FIRST) // 16]
        return address

    def offset(self, address):
        for start, end, offset in self.ranges:
            if start <= address < end:
                return offset + address - start
        raise KeyError(hex(address))

    def read(self, address, size=4):
        at = self.offset(address)
        return self.pack[at:at + size]

    def block(self, address):
        """Return the whole range that starts at an address."""
        for start, end, offset in self.ranges:
            if start == address:
                return self.pack[offset:offset + end - start]
        raise KeyError(hex(address))
