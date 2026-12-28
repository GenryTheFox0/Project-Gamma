"""Read-only comparison of USA FeatTracker progress and a legacy award journal.

Run python -B award_progress.py for the archived City QA profile. Supply an
explicit HULK.SAV to inspect another copy. This module has no game hooks,
write path, notification queue or conversion to achievements.bin.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

try:
    import tomllib
except ImportError:
    import tomli as tomllib

HERE = Path(__file__).resolve().parent
QA = HERE.parent/'QA'
CITY = (HERE.parents[1]/'Beta1/AD010-20261214/checks/City/Saves/B13EBABEBABEBABE' /
        '534507F1/00000001/HULK.SAV/HULK.SAV')
PACK = QA/'FirstReward/GammaResources/Gamma-PC.gdat'
ASSETS = QA/'FactoryNative/assets/data/xenon'
PACK_SHA = '3257a751666202a38d3a0ddb98e6a2cc0e7c8478357e0463d33168e029df65d8'
SPA_SHA = 'd28aab618d444b6dcbc8dfe100145e710cf1b613d2b6cfd6597baf8aa3209b3a'
TRACKER_SHA = 'b47add2dacccbe87e5cac99ec2e49773a7ec2f5ea7a600c5bb2b0d408eafcdd7'
AWARDS_SHA = '26ae8f0b7f56150cfd5697123e35420602ce9592114d5544f1049de1152b0209'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path, limit):
    with path.open('rb') as f:
        data = f.read(limit + 1)
    require(len(data) <= limit, f'Oversized input {path}')
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def word(data, at):
    return struct.unpack_from('>I', data, at)[0]


def string(data, at):
    return data[at:data.index(0, at)]


def title(pack):
    """Read the exact title ID translation table used at 82276A88."""
    data = read(pack, 64 << 20)
    require(digest(data) == PACK_SHA, 'Unexpected PC data revision')
    offset = 80 + (0x8219F920 - 0x82110000)//4

    def take():
        nonlocal offset
        value, = struct.unpack_from('<I', data, offset)
        offset += 4
        return value

    for _ in range(take()):
        n = take()
        offset += n
        n = take()
        offset += n * 8
    for _ in range(take()):
        n = take()
        offset += n + 8
    ids, spa = (), b''
    for _ in range(take()):
        va, size = take(), take()
        if va <= 0x82E18BF0 and va + size >= 0x82E18BF0 + 50*4:
            ids = struct.unpack_from('>50I', data, offset + 0x82E18BF0-va)
        if va == 0x8340E180:
            spa = data[offset:offset+size]
        offset += size
    require(len(set(ids)) == 50 and digest(spa) == SPA_SHA, 'Unexpected achievement resources')
    base = 24 + word(spa, 8)*18 + word(spa, 16)*8
    text, awards = {}, {}
    for i in range(word(spa, 12)):
        ns, key, rel, size = struct.unpack_from('>HQII', spa, 24 + i*18)
        record = spa[base+rel:base+rel+size]
        if (ns, key) == (3, 1):
            pos = 14
            for _ in range(struct.unpack_from('>H', record, 12)[0]):
                label, n = struct.unpack_from('>HH', record, pos)
                text[label] = record[pos+4:pos+4+n].decode('utf-8')
                pos += 4+n
        if (ns, key) == (1, 0x58414348):
            for n in range(struct.unpack_from('>H', record, 12)[0]):
                aid, label, score = struct.unpack_from('>HH8xH', record, 14 + n*36)
                awards[aid] = (label, score)
    require(set(ids) == set(awards), 'XACH and title IDs differ')
    return ids, {aid: (text[label], score) for aid, (label, score) in awards.items()}


def quickdata(assets):
    data = read(assets/'QUICKDAT.ARC', 16 << 20)
    idx = read(assets/'index.ind', 4 << 20)
    offsets = struct.unpack_from('>53I', idx, 4)
    for i in range(0, 52, 2):
        name, first = offsets[i:i+2]
        if string(idx,name) != b'QuickDatas':
            continue
        count = abs(struct.unpack_from('>i', idx, first)[0])
        require(count <= (len(idx)-first-4)//16, 'Bad QuickData index extent')
        for n in range(count):
            key = word(idx, first+4+n*4)
            if key not in (0xE0B68D12, 0x441037EE):
                continue
            off, length = struct.unpack_from('>II', idx, first+4+4*count+12*n)
            raw = data[off:off+length]
            require(digest(raw) == (TRACKER_SHA if key == 0xE0B68D12 else AWARDS_SHA),
                    f'Unknown QuickData record {key:08X}')
            body = raw[72:]
            start, size = struct.unpack_from('>II', raw, 24)
            refs = {a: string(body, b) for a, b in struct.iter_unpack('>II', body[start:start+size])}
            yield key, (body, refs)


def catalogue(assets=ASSETS, pack=PACK):
    ids, names = title(pack)
    records = dict(quickdata(assets))
    require(len(records) == 2, 'Missing FeatTracker or Achievement table')
    tracker, refs = records[0xE0B68D12]
    definitions, classes = records[0x441037EE]
    keys, links = [], []
    start = word(tracker,4)
    require(word(tracker,start-4) == 257 and word(tracker,start+4) == 0, 'Unknown zero slot')
    # QDMetadatas Feat, FeatGoal, Achievement specify strides 16, 36, 44.
    # The game uses a signed threshold, a reference and an integer index at
    # 822775C4, 82277620 and 82276A68 respectively.
    for i in range(1,257):
        off = start + i*16
        ident, goals, name = struct.unpack_from('>III', tracker, off+4)
        keys.append(ident)
        for j in range(word(tracker,goals-4) if goals else 0):
            goal = goals + j*36
            link = refs.get(goal+28)
            if not link:
                continue
            match = re.fullmatch(rb'achievements\x95vAchievements\x95\[(\d+)\]', link)
            require(match and ident == word(tracker,goal+24), 'Unresolved or foreign goal')
            value = word(tracker,goal+4)
            feature = string(tracker,name)
            require(0 < value < 0x80000000 and zlib.crc32(feature.upper()) == ident, 'Bad feat key or threshold')
            row = word(definitions,4) + int(match[1])*44
            require(classes[row] == b'&sharedqdlib_Achievement', 'Unexpected achievement class')
            index = word(definitions,row+40)
            # The USA QuickData lists different score values for six early
            # goals. The actual submit path uses IntAchievementIndex only.
            # Display points exclusively from the title XACH record.
            require(index < len(ids) and index == int(match[1]), 'Achievement index mismatch')
            links.append((ident, feature.decode('ascii'), value, ids[index]))
    require(len(set(keys)) == 256 and len(links) == 52 and {a for _,_,_,a in links} == set(ids),
            'Incomplete title evidence')
    return keys, links, names


def counters(data, keys):
    # Same envelope and five ordered key tables as native_save_metadata.h
    # and native_pc_save_known_tables.h. No fixed absolute offset guess.
    require(64 <= len(data) <= 16 << 20, 'Save extent')
    checksum, end, tag = struct.unpack_from('>III', data)
    require(zlib.crc32(data[12:]) == checksum, 'Save CRC mismatch')
    require(tag == 0x3E911208 and (end+31) & ~31 == len(data), 'Save build or alignment mismatch')
    sizes = [242,280,50,256,25]
    first = 20
    second = first + sizes[0]*8 + 1
    third = second + sizes[1]*8 + 44
    offsets = [first, second, third, end-2524, end-200]
    require(offsets[3] >= third+sizes[2]*8+8 and not data[second-1], 'Save table boundary mismatch')
    fingerprints = [0xEAB7A153925A7D69, 0x3BB813ECF545956F, 0xA8CEE555EF61B22C,
                    0x5522F2AB1EC159F6, 0xD73BD4E351CA492A]
    result = {}
    for i, (start, count) in enumerate(zip(offsets, sizes)):
        items = list(struct.iter_unpack('>Ii', data[start:start+count*8]))
        ordered = [key for key, _ in items]
        require(ordered == sorted(set(ordered)) and ordered[0], 'Save key order mismatch')
        fingerprint = 0xCBF29CE484222325
        for key in ordered:
            for byte in struct.pack('<I', key):
                fingerprint = ((fingerprint ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        require(fingerprint == fingerprints[i], f'Unknown saved table {i+1}')
        if i == 3:
            require(ordered == keys and not any(data[start-8:start]), 'Saved FeatTracker layout mismatch')
            result = dict(items)
    return result


def pc_journal(source, names):
    """Read the PC journal in place. Never update it from a saved counter."""
    data = read(source, 16*len(names))
    require(len(data) % 16 == 0, 'Truncated PC achievement journal')
    records = {}
    for key, reserved, timestamp in struct.iter_unpack('<IIQ', data):
        require(key in names and key not in records and not reserved and 0 < timestamp <= 253402300799,
                'Unexpected PC achievement record')
        records[key] = datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return records


def journal(save, names):
    # Standalone QA maps its first profile to the hdd directory next to
    # UserData. Never pair an installed profile with another slot's journal.
    if (len(save.parents) >= 4 and save.parents[1].name == 'SavedGames' and
            save.parents[2].name == 'UserData' and save.parents[3].parent == QA):
        root = save.parents[3]
        source = root/'hdd/achievements.bin'
        if source.is_file():
            require(source.resolve().is_relative_to(root.resolve()), 'Foreign PC journal')
            return source, pc_journal(source, names)
        return None, {}
    # A legacy journal is local to the same single-account save root.
    # Do not search other games, accounts, profile folders or installations.
    if len(save.parents) < 5 or save.parents[1].name != '00000001' or save.parents[2].name != '534507F1':
        return None, {}
    root = save.parents[4]
    matches = list(root.glob('*/534507F1/00000001/HULK.SAV/HULK.SAV'))
    require(len(matches) == 1 and matches[0].samefile(save), 'Ambiguous legacy profile root')
    source = root/'achievements/534507F1.toml'
    if not source.is_file():
        return None, {}
    require(source.resolve().is_relative_to(root.resolve()), 'Foreign achievement journal')
    doc = tomllib.loads(read(source, 256 << 10).decode('utf-8-sig'))
    result = {}
    for label, item in doc.get('unlocked', {}).items():
        key, ticks = int(label), item['filetime']
        require(key in names and key not in result and type(ticks) is int and ticks >= 116444736000000000,
                'Unknown achievement or invalid FILETIME')
        seconds, fraction = divmod(ticks, 10_000_000)
        when = datetime(1601,1,1,tzinfo=timezone.utc) + timedelta(seconds=seconds)
        result[key] = when.strftime('%Y-%m-%dT%H:%M:%S') + f'.{fraction:07d}Z'
    return source, result


def inspect(save, data_sources):
    keys, links, names = data_sources
    raw = read(save, 16 << 20)
    values = counters(raw,keys)
    source, recorded = journal(save,names)
    evidence = {}
    for key, name, goal, aid in links:
        if values[key] >= goal:
            evidence.setdefault(aid, []).append(dict(feat=name, key=f'{key:08X}', value=values[key], goal=goal))
    # The journal can postdate the save. A met threshold alone carries no
    # timestamp and does not establish that the unlock request succeeded.
    return dict(save=str(save), sha256=digest(raw), crc32=f'{word(raw,0):08X}', table_count=5,
                matched_keys=len(values), nonzero=sum(v != 0 for v in values.values()),
                surprise=values[0x35D1E115], journal=str(source) if source else None,
                evidence=[dict(id=k, name=names[k][0], points=names[k][1],
                               recorded_utc=recorded.get(k), saved_thresholds=evidence.get(k, []))
                          for k in sorted(recorded.keys() | evidence.keys())])


def check(sources):
    reference = QA/'FirstReward/UserData/SavedGames/HULK.SAV/HULK.SAV'
    older = HERE.parents[1]/'Beta3/Test-054/Gamma/Saves/HULK.SAV/HULK.SAV'
    city = inspect(CITY, sources)
    require(city['crc32'] == '0978AF2E' and city['nonzero'] == 38 and city['surprise'] == 0, 'City fixture drift')
    require([(r['id'],len(r['saved_thresholds'])) for r in city['evidence']] == [(2,0),(51,1)],
            'City journal or feat table mismatch')
    require(not inspect(reference, sources)['evidence'], 'Unexpected fresh profile history')
    old = inspect(older, sources)
    require(old['nonzero'] == 9 and not old['evidence'], 'Ordinary counters must not imply a reward')
    data = read(CITY, 16 << 20)
    for offset in (0, 4, 8, 20, word(data,4)-2524):
        invalid = bytearray(data)
        invalid[offset] ^= 1
        if offset >= 12:
            struct.pack_into('>I', invalid, 0, zlib.crc32(invalid[12:]))
        try:
            counters(invalid, sources[0])
        except ValueError:
            continue
        raise AssertionError(f'Corrupt save accepted at {offset}')
    print('PASS: 3 original QA saves, 5 tables, 256 keys, 52 links to 50 IDs, 5 negative checks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', type=Path, default=CITY)
    parser.add_argument('--pack', type=Path, default=PACK)
    parser.add_argument('--assets', type=Path, default=ASSETS)
    parser.add_argument('--test', action='store_true')
    options = parser.parse_args()
    sources = catalogue(options.assets, options.pack)
    if options.test:
        check(sources)
    print(json.dumps(inspect(options.save.resolve(), sources), ensure_ascii=False, indent=2))
