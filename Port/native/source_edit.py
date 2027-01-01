"""Read and edit source text by exact markers. Shared by the build adapters and their tests."""
from pathlib import Path
import hashlib


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def one(text, old, new):
    """Replace a marker that must occur exactly once."""
    if text.count(old) != 1:
        raise RuntimeError(f'Expected exactly one instance of {old!r}, found {text.count(old)}')
    return text.replace(old, new)


def part(text, start, end):
    """Return the text from one marker up to the next one."""
    at = text.index(start)
    return text[at:text.index(end, at + len(start))]


def replace_section(text, start, end, new):
    """Replace the text from one marker up to the next one and leave a blank line after it."""
    return one(text, part(text, start, end), new.rstrip()+'\n\n')
