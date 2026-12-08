"""Group a QuickJS RC event stream by allocation lifetime, not by address alone."""
import argparse
import csv
from pathlib import Path


def analyze(source):
    base = source.with_suffix('')
    summary = base.with_name(base.name + '-by-object.csv')
    detail = base.with_name(base.name + '-by-object-events.csv')
    live, objects = {}, []
    fields = ['object_id', 'address', 'alloc_seq', 'destroy_seq', 'release_seq',
              'destroy_event', 'peak_rc', 'inc', 'dec', 'gc_inc', 'gc_dec']
    with source.open(encoding='utf-8-sig', newline='') as inp, detail.open('w', encoding='utf-8-sig', newline='') as out:
        events = csv.DictReader(inp)
        writer = csv.writer(out)
        writer.writerow(['object_id', 'seq', 'event', 'address', 'before', 'after'])
        for row in events:
            addr, event, seq = row['object'], row['event'], int(row['seq'])
            if event == 'alloc':
                if addr in live:
                    raise ValueError(f'{seq}: address reused before release')
                obj = dict.fromkeys(fields, '')
                obj.update(object_id=f'OBJ-{len(objects)+1:04}', address=addr, alloc_seq=seq,
                           peak_rc=0, inc=0, dec=0, gc_inc=0, gc_dec=0)
                objects.append(obj)
                live[addr] = obj
            obj = live[addr]
            obj['peak_rc'] = max(obj['peak_rc'], int(row['after']), int(row['before']))
            if event in ('inc', 'dec', 'gc_inc', 'gc_dec'):
                obj[event] += 1
            elif event in ('free_rc', 'free_cycle'):
                obj.update(destroy_seq=seq, destroy_event=event)
            elif event == 'release':
                obj['release_seq'] = seq
                del live[addr]
            writer.writerow([obj['object_id'], seq, event, addr, row['before'], row['after']])
    with summary.open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.DictWriter(out, fields)
        writer.writeheader()
        writer.writerows(objects)
    print(f'{len(objects)} allocations, {len(live)} without release')
    print(summary, detail, sep='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    analyze(parser.parse_args().source)
