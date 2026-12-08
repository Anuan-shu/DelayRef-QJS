"""Usage: python scripts/object-rc-trace/tests/test_object_rc_trace.py PATH_TO_QJS"""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import tempfile


# Distinct reference-count peaks identify our objects, not VM startup garbage.
PROBE = """\
import * as std from 'std';
function probe(n, cyclic) {
    const value = {}, aliases = [];
    if (cyclic) value.self = value;
    for (let i = 0; i < n; ++i) aliases[i] = value;
    aliases.length = 0;
}
probe(320, false);
probe(640, true);
std.gc();
"""
DELTAS = {'inc': 1, 'dec': -1, 'gc_inc': 1, 'gc_dec': -1}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_trace(path):
    live, targets = {}, {}
    previous_seq = -1
    with path.open(newline='', encoding='utf-8') as stream:
        rows = csv.reader(stream)
        require(next(rows, None) == ['seq', 'event', 'object', 'before', 'after'],
                'unexpected trace header')
        for seq, event, addr, before, after in rows:
            seq, before, after = map(int, (seq, before, after))
            require(seq > previous_seq, f'non-increasing sequence at {seq}')
            previous_seq = seq
            if event == 'alloc':
                require(addr not in live, f'{seq}: address reused before release')
                live[addr] = {'seq': seq, 'last': before, 'peak': after, 'events': set(), 'free': None}
            require(addr in live, f'{seq}: {event} outside allocated lifetime: {addr}')
            obj = live[addr]
            require(obj['last'] == before, f'{seq}: {addr} count jumped from {obj["last"]} to {before}')
            obj['last'] = after
            obj['events'].add((event, before, after))
            obj['peak'] = max(obj['peak'], before, after)
            if event in DELTAS:
                require(after - before == DELTAS[event], f'{seq}: invalid {event} delta')
            elif event in ('free_rc', 'free_cycle'):
                require(obj['free'] is None, f'{seq}: duplicate destructor')
                obj['free'] = event
            elif event == 'release':
                require(obj['free'] is not None, f'{seq}: release before destructor')
                del live[addr]
                for n, cause in ((320, 'free_rc'), (640, 'free_cycle')):
                    if n <= obj['peak'] <= n + 8:
                        require(n not in targets, f'ambiguous probe with peak near {n}')
                        require(obj['free'] == cause, f'expected {cause} for {addr}')
                        if n == 320:
                            require(('dec', 1, 0) in obj['events'], 'missing final ordinary decrement')
                        else:
                            require({('gc_dec', 1, 0), ('gc_inc', 0, 1)} <= obj['events'],
                                    'missing temporary cycle-count adjustments')
                        targets[n] = obj['seq']
            else:
                require(event == 'alloc', f'{seq}: unknown event: {event}')
    require(not live, f'{len(live)} allocated object(s) missing release')
    require(set(targets) == {320, 640}, f'missing released probe(s); found {targets}')
    return targets


def main():
    parser = argparse.ArgumentParser(description='Check QuickJS object RC trace lifetimes.')
    parser.add_argument('qjs', type=Path, help='trace-enabled qjs executable')
    parser.add_argument('--work-dir', type=Path, help='existing writable directory for temporary CSV')
    args = parser.parse_args()
    qjs = args.qjs.resolve(strict=True)
    with tempfile.NamedTemporaryFile(dir=args.work_dir, suffix='.csv', delete=False) as out:
        trace = Path(out.name).resolve()
    try:
        subprocess.run([str(qjs), '-m', '-e', PROBE], check=True, timeout=30, cwd=trace.parent,
                       env={**os.environ, 'QJS_OBJECT_RC_TRACE': trace.name})
        require(trace.stat().st_size, 'qjs produced no trace; use the trace-enabled build')
        targets = check_trace(trace)
    finally:
        trace.unlink()
    print(f'PASS: released ordinary object (alloc #{targets[320]}) '
          f'and self-cycle (alloc #{targets[640]})')


if __name__ == '__main__':
    main()
