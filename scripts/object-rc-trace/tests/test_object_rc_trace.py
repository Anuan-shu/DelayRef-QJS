"""Usage: python scripts/object-rc-trace/tests/test_object_rc_trace.py PATH_TO_QJS [SCRIPT.js]"""
import argparse
from collections import defaultdict
from datetime import datetime
import os
from pathlib import Path
import subprocess

from analyze_trace import CONTEXT, analyze, trace_reader

PROBE = Path(__file__).resolve().with_name('rc-probe.mjs')
BUBBLE = PROBE.parents[1] / 'examples' / 'bubble-sort.js'
NESTED = BUBBLE.with_name('nested-getters.js')
RESULTS = PROBE.parents[3] / 'results'
DELTAS = {'inc': 1, 'dec': -1, 'gc_inc': 1, 'gc_dec': -1}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_trace(path, probe, bubble=False, nested=False):
    nested_rows = []
    live, targets = {}, {}
    previous_seq = -1
    bubble_frames = defaultdict(lambda: {'cases': set(), 'reads': set(), 'overwrites': set(),
                                         'transfers': set()})
    with path.open(newline='', encoding='utf-8-sig') as stream:
        rows = trace_reader(stream)
        enriched = set(CONTEXT) <= set(rows.fieldnames)
        for row in rows:
            require(None not in row and None not in row.values(), f'line {rows.line_num}: malformed row')
            seq, event, addr, before, after = (row[k] for k in ('seq', 'event', 'object', 'before', 'after'))
            seq, before, after = map(int, (seq, before, after))
            if enriched:
                frame, pc = int(row['frame_id']), int(row['pc'])
                require((frame >= 0 and pc == -1 and row['opcode'] == 'unknown') or
                        (frame > 0 and pc >= 0 and row['opcode'] not in ('', 'unknown')),
                        f'{seq}: inconsistent bytecode context')
                if bubble and row['function'] == 'bubbleSort' and frame > 0 and event in ('inc', 'dec'):
                    record_bubble_case(row, bubble_frames[frame])
                if nested and row['function'] in ('exercise', 'leaf') and event in ('inc', 'dec'):
                    nested_rows.append(row)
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
                if not probe:
                    continue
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
    if probe:
        require(set(targets) == {320, 640}, f'missing released probe(s); found {targets}')
    if bubble and enriched:
        require(any(valid_bubble_frame(f) for f in bubble_frames.values()),
                'no sort frame with matching reads, overwrites and receiver or transfer evidence')
        print('PASS: bubble-sort attribution (frame, opcode, owners and indexed array slots)')
    elif bubble:
        print('Legacy trace: no owner/opcode columns; skipping bubble-sort attribution checks')
    if nested and enriched:
        check_nested_calls(nested_rows)
        print('PASS: nested and throwing getter attribution (two leaf calls, restored exercise frame)')
    return targets


def check_nested_calls(rows):
    outer = {r['frame_id'] for r in rows if r['function'] == 'exercise'}
    leaf = {r['frame_id'] for r in rows if r['function'] == 'leaf'}
    require(len(outer) == 1 and len(leaf) == 2 and outer.isdisjoint(leaf),
            f'expected one caller and two independent leaf frames, got {outer}, {leaf}')
    relevant = []
    for r in rows:
        tag = (r['event'], r['opcode'], r['owner'], r['reason'])
        if r['function'] == 'leaf':
            if tag == ('inc', 'get_field', 'stack', 'copy_property') and r['source'] == 'property':
                relevant.append(('property', r))
        elif tag == ('inc', 'get_array_el', 'stack', 'copy_element') and r['source'] == 'array_element':
            relevant.append(('read', r))
        elif tag == ('dec', 'put_array_el', 'array_element', 'overwrite_element'):
            relevant.append(('overwrite', r))
    require([kind for kind, _ in relevant] == ['read', 'property', 'property', 'overwrite', 'read'],
            'expected exercise array read, two nested property reads, overwrite and final array read')
    first, call1, call2, write, last = (r for _, r in relevant)
    require(call1['frame_id'] != call2['frame_id'] and call1['pc'] == call2['pc'],
            'same leaf property read must run in two different dynamic frames')
    require(first['source_base'] not in ('', 'unknown') and first['source_base'] == write['owner_base'] == last['source_base']
            and first['source_index'] == write['owner_index'] == last['source_index'] == '0',
            'exercise did not resume on the same dense array slot')
    require(first['object'] == call1['object'] == call2['object'] == write['object'] != last['object'],
            'nested property reads or array overwrite attributed to the wrong target')


def valid_bubble_frame(frame):
    # 按容器、下标和对象匹配同一帧内的读取与覆盖，保留旧版本的校验。
    cases = frame['cases']
    matched = frame['reads'] & frame['overwrites']
    if 'frame_cleanup' not in cases or not matched:
        return False
    if {'get_field', 'put_array_el'} <= cases:
        if {'arg', 'local'} <= cases or {'borrow_arg', 'borrow_local'} <= cases:
            return True
    # 借用接收者读写结束时不会产生 dec。核对同一数组至少两个下标、
    # 两个不同对象的读取和覆盖记录，并检查这些对象都曾从局部槽转出。
    by_array = defaultdict(set)
    for base, index, obj in matched:
        if obj in frame['transfers']:
            by_array[base].add((index, obj))
    return any(len({i for i, _ in pairs}) >= 2 and len({o for _, o in pairs}) >= 2
               for pairs in by_array.values())


def record_bubble_case(row, frame):
    """Recognize observed RC writes, not implicit zero-delta ownership transfers."""
    op, event, owner, source, why = (row[k] for k in ('opcode', 'event', 'owner', 'source', 'reason'))
    if event == 'inc' and owner == 'stack' and why == 'load_slot':
        if source in ('arg', 'local') and int(row['source_index']) >= 0:
            prefix = 'get_arg' if source == 'arg' else 'get_loc'
            if op.startswith(prefix):
                frame['cases'].add(source)
    elif event == 'inc' and owner == 'stack' and why == 'borrow_fallback':
        # 追踪记录的是补计数时的指令。items 来自参数槽，left 和 right 来自局部槽。
        if int(row['owner_index']) >= 0 and int(row['source_index']) >= 0:
            if source == 'arg' and op in ('get_length', 'get_array_el'):
                frame['cases'].add('borrow_arg')
            elif source == 'local' and op == 'get_field':
                frame['cases'].add('borrow_local')
    elif (event, op, owner, source, why) == ('inc', 'put_array_el', 'stack', 'local', 'borrow_transfer'):
        if int(row['owner_index']) >= 0 and int(row['source_index']) >= 0:
            frame['transfers'].add(row['object'])
    elif (event, op, owner, why) == ('dec', 'unknown', 'local', 'frame_cleanup'):
        if int(row['pc']) == -1 and int(row['owner_index']) >= 0:
            frame['cases'].add('frame_cleanup')
    elif event == 'dec' and owner == 'stack' and why == 'consume_receiver':
        frame['cases'].add(op)
    elif (event, op, owner, source, why) == ('inc', 'get_array_el', 'stack', 'array_element', 'copy_element'):
        if row['source_base'] not in ('', 'unknown') and int(row['source_index']) >= 0:
            frame['reads'].add((row['source_base'], int(row['source_index']), row['object']))
    elif (event, op, owner, why) == ('dec', 'put_array_el', 'array_element', 'overwrite_element'):
        if row['owner_base'] not in ('', 'unknown') and int(row['owner_index']) >= 0:
            frame['overwrites'].add((row['owner_base'], int(row['owner_index']), row['object']))


def main():
    parser = argparse.ArgumentParser(description='Check QuickJS object RC trace lifetimes.')
    parser.add_argument('qjs', type=Path, help='trace-enabled qjs executable')
    parser.add_argument('script', type=Path, nargs='?', default=PROBE, help='JS file (default: built-in RC probe)')
    parser.add_argument('--work-dir', type=Path, default=RESULTS, help='parent output directory (default: project results)')
    args = parser.parse_args()
    qjs = args.qjs.resolve(strict=True)
    script = args.script.resolve(strict=True)
    output = args.work_dir.resolve() / script.stem
    output.mkdir(parents=True, exist_ok=True)
    trace = output / (datetime.now().strftime('trace-%Y%m%d-%H%M%S-%f') + '.csv')
    trace.touch(exist_ok=False)
    print(f'Raw trace: {trace}', flush=True)
    # Keep QuickJS-visible paths relative on the same drive (MinGW narrow paths).
    try:
        trace_arg = os.path.relpath(trace, script.parent)
    except ValueError:  # Windows paths on different drives
        trace_arg = str(trace)
    subprocess.run([str(qjs), './' + script.name], check=True, timeout=30, cwd=script.parent,
                   env={**os.environ, 'QJS_OBJECT_RC_TRACE': trace_arg})
    require(trace.stat().st_size, 'qjs produced no trace; use the trace-enabled build')
    targets = check_trace(trace, script == PROBE, bubble=script == BUBBLE, nested=script == NESTED)
    analyze(trace)
    if targets:
        print(f'PASS: released ordinary object (alloc #{targets[320]}) '
              f'and self-cycle (alloc #{targets[640]})')
    else:
        print('PASS: object lifetimes validated')


if __name__ == '__main__':
    main()
