"""Lightweight durable-boundary and lock tests / 輕量交易邊界與鎖測試.

All DB/lock fixtures live in TemporaryDirectory on the board. The small child
processes perform only SQLite commits and deliberate SIGKILL, never simulation
or numeric campaigns. These tests make no biological/scientific PASS claim.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

from world2 import codec
from world2.journal import Journal, JournalOwnershipError
from world2.lock import HeavyJobLock, LockHeldError, LockOwnershipError


def scientific_state(seq):
    rng = np.random.default_rng(42)
    rng.random(seq + 1)
    scientific = {
        'fields': {'N': np.arange(12, dtype=np.float64).reshape(3, 4) + seq},
        'rng': rng.bit_generator.state,
        'tick': seq * 10,
        'next_id': 100 + seq,
        'pending_commands': [{'key': 'later', 'apply_at_tick': 200}],
        'command_receipts': [{'key': 'already', 'status': 'applied'}],
        'lineage': [{'id': 1, 'parent_id': None}],
        'ledger': {'input_total': seq * 0.25},
    }
    return {'commit_seq': seq, 'last_event_seq': seq + 1,
            'state_hash': codec.state_hash(scientific), 'scientific': scientific,
            'snapshot': {'tick': scientific['tick'], 'wall_time': 'operational-only'}}


def event(seq):
    return {'event_seq': seq + 1, 'commit_seq': seq, 'type': 'test_boundary',
            'payload': {'logical_id': seq + 1}}


def metric(seq):
    return {'commit_seq': seq, 'tick': seq * 10, 'alive': seq + 1}


class TestJournal(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='world2-journal-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'journal.sqlite3'

    def open(self, **kwargs):
        journal = Journal(self.path, **kwargs)
        self.addCleanup(journal.close)
        return journal

    def test_empty_journal_and_verified_sqlite_settings(self):
        journal = self.open()
        self.assertIsNone(journal.head())
        self.assertEqual(journal.records('events'), [])
        self.assertEqual(journal.records('metrics'), [])
        self.assertEqual(journal._connection.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
        self.assertEqual(journal._connection.execute('PRAGMA synchronous').fetchone()[0], 2)
        self.assertEqual(journal._connection.execute('PRAGMA foreign_keys').fetchone()[0], 1)

    def test_full_head_roundtrip_includes_arrays_rng_and_commands_without_aliases(self):
        journal = self.open()
        state = scientific_state(0)
        encoded = codec.dumps(state)
        journal.commit(state, [event(0)], metric(0))
        # Changing the source/returned object must not mutate durable state.
        state['scientific']['fields']['N'][0, 0] = 12345
        restored = journal.head()
        self.assertEqual(codec.dumps(restored), encoded)
        restored['scientific']['pending_commands'].clear()
        restored['scientific']['fields']['N'][0, 1] = -999
        self.assertEqual(codec.dumps(journal.head()), encoded)
        saved_rng = journal.head()['scientific']['rng']
        expected, actual = np.random.default_rng(), np.random.default_rng()
        expected.bit_generator.state = copy.deepcopy(saved_rng)
        actual.bit_generator.state = journal.head()['scientific']['rng']
        np.testing.assert_array_equal(expected.random(8), actual.random(8))
        journal.close()
        reopened = self.open()
        self.assertEqual(codec.dumps(reopened.head()), encoded)

    def test_ordered_records_pin_watermark_and_keep_only_one_full_head(self):
        journal = self.open()
        for seq in range(3):
            journal.commit(scientific_state(seq), [event(seq)], metric(seq))
        self.assertEqual([r['commit_seq'] for r in journal.records('metrics')], [0, 1, 2])
        self.assertEqual([r['event_seq'] for r in journal.records('events')], [1, 2, 3])
        self.assertEqual(journal.records('metrics', through_commit_seq=0), [metric(0)])
        self.assertEqual(journal.records('events', through_commit_seq=1), [event(0), event(1)])
        self.assertEqual(journal._connection.execute('SELECT COUNT(*) FROM latest_state').fetchone()[0], 1)
        self.assertEqual(journal._connection.execute('SELECT COUNT(*) FROM commits').fetchone()[0], 3)
        self.assertEqual(journal.head()['commit_seq'], 2)
        with self.assertRaises(ValueError):
            journal.records('events; DROP TABLE events')

    def test_sequence_watermarks_reject_gaps_repeats_and_mismatched_rows_atomically(self):
        journal = self.open()
        journal.commit(scientific_state(0), [event(0)], metric(0))
        bad_cases = [
            (scientific_state(0), [event(0)], metric(0)),
            (scientific_state(2), [event(2)], metric(2)),
            (scientific_state(1), [dict(event(1), event_seq=1)], metric(1)),
            (scientific_state(1), [dict(event(1), event_seq=3)], metric(1)),
            (scientific_state(1), [dict(event(1), commit_seq=0)], metric(1)),
            (scientific_state(1), [event(1)], metric(0)),
            (dict(scientific_state(1), last_event_seq=3), [event(1)], metric(1)),
        ]
        for state, events, row in bad_cases:
            with self.subTest(state_seq=state['commit_seq'], events=events, metric_seq=row['commit_seq']):
                with self.assertRaises(ValueError):
                    journal.commit(state, events, row)
                self.assertEqual(journal.head()['commit_seq'], 0)
                self.assertEqual(journal.records('events'), [event(0)])
                self.assertEqual(journal.records('metrics'), [metric(0)])

    def test_first_event_is_one_and_empty_event_commits_keep_watermark(self):
        journal = self.open()
        initial = dict(scientific_state(0), last_event_seq=0)
        with self.assertRaises(ValueError):
            journal.commit(initial, [dict(event(0), event_seq=0)], metric(0))
        journal.commit(initial, [], metric(0))
        next_state = dict(scientific_state(1), last_event_seq=0)
        journal.commit(next_state, [], metric(1))
        final_state = dict(scientific_state(2), last_event_seq=1)
        final_event = dict(event(2), event_seq=1)
        journal.commit(final_state, [final_event], metric(2))
        self.assertEqual(journal.records('events'), [final_event])

    def test_nonfinite_or_unserializable_input_never_publishes_a_commit(self):
        journal = self.open()
        bad_state = scientific_state(0)
        bad_state['scientific']['fields']['N'][0, 0] = np.nan
        with self.assertRaises(ValueError):
            journal.commit(bad_state, [event(0)], metric(0))
        with self.assertRaises(ValueError):
            journal.commit(scientific_state(0), [event(0)], dict(metric(0), rate=float('inf')))
        with self.assertRaises(TypeError):
            journal.commit(scientific_state(0), [dict(event(0), unsupported=object())], metric(0))
        self.assertIsNone(journal.head())
        self.assertEqual(journal.records('events'), [])

    def test_fault_before_commit_rolls_back_all_state_events_and_metrics(self):
        fault = [False]
        def callback(stage):
            if fault[0] and stage == 'before_commit':
                raise OSError('explicit injected precommit failure')
        journal = self.open(fault_callback=callback)
        journal.commit(scientific_state(0), [event(0)], metric(0))
        fault[0] = True
        with self.assertRaises(OSError):
            journal.commit(scientific_state(1), [event(1)], metric(1))
        self.assertEqual(journal.head()['commit_seq'], 0)
        self.assertEqual(journal.records('metrics'), [metric(0)])
        self.assertEqual(journal.records('events'), [event(0)])
        fault[0] = False
        journal.commit(scientific_state(1), [event(1)], metric(1))
        self.assertEqual(journal.head()['commit_seq'], 1)

    def test_fault_after_commit_is_durable_and_retry_cannot_duplicate_effects(self):
        def callback(stage):
            if stage == 'after_commit':
                raise OSError('explicit injected lost-ACK failure')
        journal = self.open(fault_callback=callback)
        with self.assertRaises(OSError):
            journal.commit(scientific_state(0), [event(0)], metric(0))
        self.assertEqual(journal.head()['commit_seq'], 0)
        with self.assertRaises(ValueError):
            journal.commit(scientific_state(0), [event(0)], metric(0))
        self.assertEqual(journal.records('events'), [event(0)])
        self.assertEqual(journal.records('metrics'), [metric(0)])

    def test_actual_sigkill_before_and_after_commit_recovers_only_durable_head(self):
        # These tiny child processes do not load or step a world model.
        child = '''import json,os,signal,sys
from world2.journal import Journal
path,stage=sys.argv[1:]
def kill_at_stage(actual):
 if actual==stage:os.kill(os.getpid(),signal.SIGKILL)
state={'commit_seq':1,'last_event_seq':2,'state_hash':'child-hash','pending_commands':[{'id':'pending'}],'command_receipts':[{'id':'applied'}]}
with Journal(path,fault_callback=kill_at_stage) as journal:
 journal.commit(state,[{'commit_seq':1,'event_seq':2,'type':'applied'}],{'commit_seq':1})
raise SystemExit('fault callback did not fire')
'''
        for stage, expected in [('before_commit', 0), ('after_commit', 1)]:
            with self.subTest(stage=stage):
                path = self.root / (stage + '.sqlite3')
                with Journal(path) as journal:
                    journal.commit(scientific_state(0), [event(0)], metric(0))
                result = subprocess.run([sys.executable, '-c', child, str(path), stage],
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
                with Journal(path) as recovered:
                    head = recovered.head()
                    self.assertEqual(head['commit_seq'], expected)
                    self.assertEqual(len(recovered.records('events')), expected + 1)
                    self.assertEqual(len(recovered.records('metrics')), expected + 1)
                    if expected == 1:
                        self.assertEqual(head['pending_commands'], [{'id': 'pending'}])
                        self.assertEqual(head['command_receipts'], [{'id': 'applied'}])
                print('SIGKILL_RECOVERY ' + json.dumps({'phase': stage, 'child_exit': result.returncode,
                      'expected_commit_seq': expected, 'recovered_commit_seq': head['commit_seq'],
                      'duplicate_events': 0}), flush=True)

    def test_second_writer_refused_and_closed_writer_allows_recovery(self):
        first = self.open()
        first.commit(scientific_state(0), [event(0)], metric(0))
        with self.assertRaises(JournalOwnershipError):
            Journal(self.path)
        child = '''import sys
from world2.journal import Journal,JournalOwnershipError
try:Journal(sys.argv[1])
except JournalOwnershipError:print('WRITER_REFUSED');raise SystemExit(0)
raise SystemExit(3)
'''
        result = subprocess.run([sys.executable, '-c', child, str(self.path)], capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('WRITER_REFUSED', result.stdout)
        first.close()
        with Journal(self.path) as next_writer:
            self.assertEqual(next_writer.head()['commit_seq'], 0)

    def test_inherited_object_and_callback_reentry_refused(self):
        journal = self.open()
        with mock.patch('world2.journal.os.getpid', return_value=os.getpid() + 1):
            with self.assertRaises(JournalOwnershipError):
                journal.head()
            with self.assertRaises(JournalOwnershipError):
                journal.close()
        seen = []
        def callback(stage):
            if stage == 'before_commit':
                with self.assertRaises(JournalOwnershipError):
                    journal.head()
                seen.append(stage)
        journal._fault_callback = callback
        journal.commit(scientific_state(0), [event(0)], metric(0))
        self.assertEqual(seen, ['before_commit'])

    def test_backup_is_standalone_consistent_cutpoint_and_never_overwrites(self):
        journal = self.open()
        journal.commit(scientific_state(0), [event(0)], metric(0))
        target = self.root / 'sealed' / 'journal.sqlite3'
        journal.backup(target)
        original_bytes = target.read_bytes()
        journal.commit(scientific_state(1), [event(1)], metric(1))
        with sqlite3.connect(f'file:{target}?mode=ro', uri=True) as snapshot:
            self.assertEqual(snapshot.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(snapshot.execute('PRAGMA journal_mode').fetchone()[0], 'delete')
            blob = snapshot.execute('SELECT body FROM latest_state WHERE singleton=1').fetchone()[0]
            self.assertEqual(codec.loads(bytes(blob))['commit_seq'], 0)
            self.assertEqual(snapshot.execute('SELECT COUNT(*) FROM events').fetchone()[0], 1)
        self.assertFalse(Path(str(target) + '-wal').exists())
        self.assertFalse(Path(str(target) + '-shm').exists())
        with self.assertRaises(FileExistsError):
            journal.backup(target)
        self.assertEqual(target.read_bytes(), original_bytes)
        other = self.root / 'other.sqlite3'
        other.symlink_to(target)
        with self.assertRaises(FileExistsError):
            journal.backup(other)
        self.assertEqual(target.read_bytes(), original_bytes)

    def test_context_close_and_postclose_guard(self):
        with Journal(self.path) as journal:
            journal.commit(scientific_state(0), [event(0)], metric(0))
        with self.assertRaises(RuntimeError):
            journal.head()
        journal.close()
        with Journal(self.path) as recovered:
            self.assertEqual(recovered.head()['commit_seq'], 0)

    def test_iter_records_streams_bounded_pinned_history(self):
        journal = self.open()
        for seq in range(3):
            journal.commit(scientific_state(seq), [event(seq)], metric(seq))
        rows = journal.iter_records('metrics', batch_size=1)
        self.assertEqual(next(rows), metric(0))
        journal.commit(scientific_state(3), [event(3)], metric(3))
        self.assertEqual(list(rows), [metric(1), metric(2)])
        self.assertEqual(list(journal.iter_records('events', through_commit_seq=1, batch_size=1)),
                         [event(0), event(1)])
        for bad in [0, -1, True, 5000]:
            with self.subTest(batch_size=bad), self.assertRaises(ValueError):
                list(journal.iter_records('metrics', batch_size=bad))


class TestHeavyJobLock(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='world2-heavy-lock-test-')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'HEAVY_JOB.lock'

    def test_metadata_exclusive_acquisition_and_owner_release(self):
        lock = HeavyJobLock(self.path, 'unit-run').acquire()
        self.addCleanup(lock.release)
        owner = json.loads(self.path.read_text())
        self.assertEqual(owner['pid'], os.getpid())
        self.assertEqual(owner['run_id'], 'unit-run')
        self.assertGreater(owner['process_start_time_ticks'], 0)
        self.assertEqual(len(owner['token']), 64)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(LockHeldError):
            lock.acquire()
        with self.assertRaises(LockHeldError):
            HeavyJobLock(self.path, 'other-run').acquire()
        self.assertEqual(json.loads(self.path.read_text()), owner)
        self.assertTrue(lock.release())
        self.assertFalse(lock.release())
        self.assertFalse(self.path.exists())

    def test_stale_malformed_and_symlink_locks_never_auto_reclaimed(self):
        for old in [b'not JSON\n', b'{"pid":99999999,"token":"stale"}\n']:
            with self.subTest(old=old):
                self.path.write_bytes(old)
                with self.assertRaises(LockHeldError):
                    HeavyJobLock(self.path, 'new-run').acquire()
                self.assertEqual(self.path.read_bytes(), old)
                self.path.unlink()  # Test fixture only, not production stale cleanup.
        target = self.path.parent / 'other-owner'
        target.write_text('preserve')
        self.path.symlink_to(target)
        with self.assertRaises(LockHeldError):
            HeavyJobLock(self.path, 'new-run').acquire()
        self.assertEqual(target.read_text(), 'preserve')
        self.assertTrue(self.path.is_symlink())

    def test_replaced_inode_and_modified_token_are_never_unlinked(self):
        lock = HeavyJobLock(self.path, 'first').acquire()
        original = self.path.read_bytes()
        other = self.path.with_name('replacement')
        other.write_bytes(original)
        os.replace(other, self.path)
        with self.assertRaises(LockOwnershipError):
            lock.release()
        self.assertEqual(self.path.read_bytes(), original)
        self.path.unlink()
        lock = HeavyJobLock(self.path, 'second').acquire()
        changed = json.loads(self.path.read_text())
        changed['token'] = 'different-owner'
        self.path.write_text(json.dumps(changed))
        with self.assertRaises(LockOwnershipError):
            lock.release()
        self.assertEqual(json.loads(self.path.read_text())['token'], 'different-owner')

    def test_wrong_process_or_reused_pid_identity_cannot_release(self):
        lock = HeavyJobLock(self.path, 'first').acquire()
        self.addCleanup(lock.release)
        before = self.path.read_bytes()
        with mock.patch('world2.lock.os.getpid', return_value=os.getpid() + 1):
            with self.assertRaises(LockOwnershipError):
                lock.release()
        with mock.patch('world2.lock._process_start_time', return_value=-1):
            with self.assertRaises(LockOwnershipError):
                lock.release()
        self.assertEqual(self.path.read_bytes(), before)

    def test_context_releases_after_body_exception(self):
        with self.assertRaisesRegex(RuntimeError, 'body failure'):
            with HeavyJobLock(self.path, 'first'):
                raise RuntimeError('body failure')
        self.assertFalse(self.path.exists())

    def test_acquisition_failure_cleans_only_just_created_inode(self):
        with mock.patch('world2.lock.os.fsync', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                HeavyJobLock(self.path, 'first').acquire()
        self.assertFalse(self.path.exists())

    def test_process_exit_leaves_stale_heavy_lock_for_explicit_reconciliation(self):
        child = '''import os,sys
from world2.lock import HeavyJobLock
HeavyJobLock(sys.argv[1],'child').acquire()
os._exit(0)
'''
        result = subprocess.run([sys.executable, '-c', child, str(self.path)], capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = self.path.read_bytes()
        with self.assertRaises(LockHeldError):
            HeavyJobLock(self.path, 'next-run').acquire()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
