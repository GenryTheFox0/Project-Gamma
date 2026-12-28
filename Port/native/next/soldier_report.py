"""Summarize the diagnostic build's handoff evidence by actor and life.

Run on the isolated run.err. A physics track reaching full weight is evidence
of a handoff, not proof of the pose in the rendered frame.
"""
import argparse
import json
from pathlib import Path
import re

EVENT = re.compile(r'^\[\s*([\d.]+)\] PC soldier n=(\d+) (\S+) (.*)$')
RETIRED = re.compile(r'^\[\s*([\d.]+)\] PC soldier retired actor=([0-9A-F]+) ms=(\d+)')
CAPTURE = re.compile(r'^\[\s*([\d.]+)\] capture: frame (\d+) ')


def parse(log):
    shots, rows, generations = [], {}, {}
    for line in log.splitlines():
        if m := CAPTURE.match(line):
            shots.append((float(m[1]), int(m[2])))
            continue
        if m := RETIRED.match(line):
            actor = m[2]
            if actor in generations:
                rows[actor, generations[actor]][-1]['retired_ms'] = int(m[3])
            continue
        m = EVENT.match(line)
        if not m:
            continue
        t, n, name, payload = m.groups()
        data = dict(re.findall(r'(\w+)=(\S+)', payload))
        if 'data' not in data:  # last line may still be in flight
            continue
        actor = data['actor']
        if name == 'lethal' or actor not in generations:
            generations[actor] = 1 + generations.get(actor, 0)
        data.update(time=float(t), n=int(n), event=name)
        rows.setdefault((actor, generations[actor]), []).append(data)
    return shots, rows


def summarize(shots, rows):
    def frame(t):
        if shots:
            time, number = min(shots, key=lambda pair: abs(t-pair[0]))
            if abs(time-t) <= 1.5:
                return number

    for (actor, life), events in rows.items():
        events.sort(key=lambda e: e['n'])
        lethal = next((e for e in events if e['event'] == 'lethal'), None)
        dead = next((e for e in events if e['event'] == 'enclave-dead'), None)
        ticks = [e for e in events if e['event'] in ('tick', 'delayed') and e['hp'] == '0']
        first = dead or lethal or events[0]
        retired = next((e['retired_ms'] for e in events if 'retired_ms' in e), None)
        result = dict(actor=actor, life=life, vtable=first['vt'], hp=int(first['hp']),
                      retired_ms=retired,
                      lethal=lethal and lethal['time'], entered_dead=dead and dead['time'],
                      frame=frame(first['time']), events=[e['event'] for e in events
                                                          if e['event'] not in ('tick', 'delayed')],
                      position=first['pos'], samples=[], observations=[])
        post_dead = []
        for e in ticks:
            flags = int(e['flags'][:2], 16)
            tick = int(e['t'])
            track, active, weight = e['rag'].split('/')
            issues = []
            # The first full tick can precede AIEnclaveDead even when the hit
            # reaction itself already lasted dozens of frames. A weight of
            # zero at handoff is normal. Require samples after the blend.
            if dead and e['n'] > dead['n'] and (e['event'] == 'delayed' or tick >= int(dead['t']) + 12):
                post_dead.append(tick)
                if flags & 0x40 and not flags & 0x20:
                    issues.append('full without begin')
                if flags & 0x40 and not int(e['on']):
                    issues.append('full with inactive component')
                if flags & 0x40 and (not int(track, 16) or not int(active) or not float(weight) > 0):
                    issues.append('full without weighted ragdoll')
                if not flags & 0x40:
                    issues.append('dead without full')
            for issue in issues:
                if issue not in result['observations']:
                    result['observations'].append(issue)
            age = int(e['data'].split(',')[0],16) if e['event'] == 'delayed' else None
            result['samples'].append(dict(tick=tick, event=e['event'], delayed_ms=age,
                                          frame=frame(e['time']), flags=e['flags'],
                                          on=int(e['on']), rag=e['rag'], head=e['head'],
                                          animation_frame=e.get('frame'), enabled=e.get('enabled'),
                                          mix=e.get('mix'), bodies=e.get('bodies'), span=e.get('span'),
                                          position=e['pos'], body=e['p'], issues=issues))
        if dead and not post_dead and 'dispose' not in result['events'] and retired is None:
            result['observations'].append('no late actor sample')
        yield result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    reports = list(summarize(*parse(args.log.read_text(encoding='utf-8', errors='replace'))))
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        print('Actors', len(reports), 'lethal', sum(r['lethal'] is not None for r in reports),
              'AIEnclaveDead', sum(r['entered_dead'] is not None for r in reports))
        for r in reports:
            print(r['actor'], r['life'], 'hp', r['hp'], 'frame', r['frame'],
                  'at', r['position'], 'retired_ms', r['retired_ms'], 'last', r['samples'][-1:] or '-',
                  'observations', r['observations'])
