"""Offline regressions: python -B -m unittest discover -s scripts/object-rc-trace/tests"""
import csv
from pathlib import Path
import unittest
from uuid import uuid4

from analyze_trace import BASE, CONTEXT, analyze
from test_object_rc_trace import check_trace, record_bubble_case, valid_bubble_frame


class TraceFormatTest(unittest.TestCase):
    def setUp(self):
        work = Path.cwd() / ('.rc-test-' + uuid4().hex)
        work.mkdir()
        self.addCleanup(work.rmdir)
        for name in ('trace.csv', 'trace-by-object.csv', 'trace-by-object-events.csv'):
            self.addCleanup((work / name).unlink, missing_ok=True)
        self.path = work / 'trace.csv'

    def make_trace(self, enriched):
        # Reuse address A for the second allocation; make references to self
        # so both owner and source bases must follow the current lifetime ID.
        columns = [*BASE, *(CONTEXT + ('extra',) if enriched else ())]
        rows = []
        with self.path.open('w', newline='', encoding='utf-8') as out:
            writer = csv.DictWriter(out, columns)
            writer.writeheader()
            for lifetime in range(2):
                for event, before, after in [('alloc', 0, 1), ('inc', 1, 2), ('dec', 2, 1),
                                             ('dec', 1, 0), ('free_rc', 0, 0), ('release', 0, 0)]:
                    row = dict(seq=str(len(rows) + 1), event=event, object='A',
                               before=str(before), after=str(after))
                    if enriched:
                        row.update(frame_id='1', pc='10', opcode='get_loc0', owner='unknown',
                                   owner_index='-1', reason='unknown', owner_base='unknown',
                                   source='unknown', source_index='-1', source_base='unknown',
                                   function='fn', extra='opaque,metadata')
                        if event == 'inc':
                            row.update(owner='stack', owner_index='0', reason='copy_element',
                                       opcode='get_array_el', source='array_element', source_base='A', source_index='2')
                        if event == 'dec' and before == 2:
                            row.update(owner='array_element', owner_base='A', owner_index='2',
                                       opcode='put_array_el', reason='overwrite_element')
                    writer.writerow(row)
                    rows.append(row)
        return rows

    def check_format(self, enriched):
        rows = self.make_trace(enriched)
        check_trace(self.path, probe=False)
        analyze(self.path)
        with self.path.with_name('trace-by-object-events.csv').open(newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            actual = list(reader)
        self.assertEqual(len(actual), len(rows))
        for i, (raw, detail) in enumerate(zip(rows, actual)):
            ident = f'OBJ-{i // 6 + 1:04}'
            expected = {('address' if k == 'object' else k): v for k, v in raw.items()}
            expected['object_id'] = ident
            if enriched:
                for role in ('source', 'owner'):
                    expected[role + '_object_id'] = ident if raw[role + '_base'] == 'A' else ''
            self.assertEqual(detail, expected)
        with self.path.with_name('trace-by-object.csv').open(newline='', encoding='utf-8-sig') as f:
            self.assertEqual([(r['object_id'], r['peak_rc'], r['inc'], r['dec']) for r in csv.DictReader(f)],
                             [('OBJ-0001', '2', '1', '2'), ('OBJ-0002', '2', '1', '2')])

    def test_v1(self):
        self.check_format(False)

    def test_v2_preserves_metadata_and_resolves_reused_bases(self):
        self.check_format(True)

    def test_valid_counts_not_sufficient_for_bubble_attribution(self):
        self.make_trace(True)
        with self.assertRaisesRegex(ValueError, 'no sort frame'):
            check_trace(self.path, probe=False, bubble=True)

    def test_borrow_source_attribution(self):
        frame = {'cases': set()}
        row = dict(event='inc', owner='stack', owner_index='0', reason='borrow_fallback',
                   source='arg', source_index='0', opcode='get_array_el')
        record_bubble_case(row, frame)
        # 指令或来源编号不匹配时，不能算作读取局部变量的证据。
        record_bubble_case(dict(row, source='local'), frame)
        record_bubble_case(dict(row, source='local', opcode='get_field', source_index='-1'), frame)
        self.assertEqual(frame['cases'], {'borrow_arg'})
        record_bubble_case(dict(row, source='local', opcode='get_field', source_index='3'), frame)
        self.assertEqual(frame['cases'], {'borrow_arg', 'borrow_local'})

    def test_borrowed_receivers_need_matching_transfers(self):
        frame = dict(cases={'frame_cleanup'}, reads={('A', '0', 'x'), ('A', '1', 'y')},
                     overwrites={('A', '0', 'x'), ('B', '1', 'y')}, transfers=set())
        for obj in ('x', 'y'):
            record_bubble_case(dict(event='inc', opcode='put_array_el', owner='stack',
                                    source='local', reason='borrow_transfer', object=obj,
                                    owner_index='2', source_index='3'), frame)
        self.assertFalse(valid_bubble_frame(frame))
        frame['overwrites'].add(('A', '1', 'y'))
        self.assertTrue(valid_bubble_frame(frame))
        frame['transfers'].remove('x')
        self.assertFalse(valid_bubble_frame(frame))


if __name__ == '__main__':
    unittest.main()
