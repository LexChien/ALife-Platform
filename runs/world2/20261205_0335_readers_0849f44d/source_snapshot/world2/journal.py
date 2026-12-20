"""Single-writer durable world authority / 單一 writer 的世界交易權威.

Full latest state (including caller-owned RNG, arrays, queues and receipts) is
stored once, atomically with append-only event and metric history. Projections
must be published only after commit() returns. Hash calculation and scientific
head verification belong to the kernel, not this persistence layer.

Fault callbacks are explicit test dependencies; no environment failpoints or
implicit runtime fault switches exist. An after_commit callback failure means
the transaction is already durable and must be recovered from head().
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from collections.abc import Callable, Iterable

from . import codec


class JournalOwnershipError(RuntimeError):
    """An operation attempted to bypass the originating writer/process."""


def _sequence(value, name, minimum=0):
    if type(value) is not int or value < minimum or value > 2**63 - 1:
        raise ValueError(f"{name} must be an integer in [{minimum}, 2**63-1]")
    return value


def _json_row(value, name):
    if type(value) is not dict or any(type(k) is not str for k in value):
        raise TypeError(f"{name} must be a JSON dict with string keys")
    # Rows are plain observable JSON; complete scientific state uses codec.
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))


def _fsync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Journal:
    """Own one SQLite writer for this object lifetime / 物件存活期間獨占寫入.

    WAL and synchronous=FULL are required and read back. A persistent advisory
    lock file holds no scientific state and is never unlinked; the OS releases
    its flock after process termination, allowing committed-head recovery.
    """

    def __init__(self, path, *, fault_callback: Callable[[str], None] | None = None):
        self.path = Path(path).absolute()
        if self.path.is_symlink():
            raise JournalOwnershipError("journal path must not be a symlink")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._pid = os.getpid()
        self._thread = threading.get_ident()
        self._fault_callback = fault_callback
        self._connection = None
        self._lock_fd = None
        self._closed = False
        self._committing = False
        try:
            lock_path = self.path.with_name(self.path.name + '.writer.lock')
            self._lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise JournalOwnershipError(f"journal already has a writer: {self.path}") from error
            self._connection = sqlite3.connect(str(self.path), timeout=0,
                                               isolation_level=None)
            mode = self._connection.execute('PRAGMA journal_mode=WAL').fetchone()[0]
            self._connection.execute('PRAGMA synchronous=FULL')
            self._connection.execute('PRAGMA foreign_keys=ON')
            if mode.lower() != 'wal' or self._connection.execute('PRAGMA synchronous').fetchone()[0] != 2:
                raise RuntimeError('SQLite refused WAL / synchronous=FULL')
            self._connection.executescript('''
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS commits (
                    seq INTEGER PRIMARY KEY CHECK(seq >= 0),
                    state_hash TEXT NOT NULL,
                    metric_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS latest_state (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    commit_seq INTEGER NOT NULL REFERENCES commits(seq),
                    body BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    event_seq INTEGER PRIMARY KEY CHECK(event_seq >= 1),
                    commit_seq INTEGER NOT NULL REFERENCES commits(seq),
                    body_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS events_by_commit ON events(commit_seq, event_seq);
                COMMIT;
            ''')
            _fsync_directory(self.path.parent)
        except BaseException:
            self._dispose()
            raise

    def _assert_owner(self):
        if self._closed:
            raise RuntimeError('journal is closed')
        if os.getpid() != self._pid or threading.get_ident() != self._thread:
            raise JournalOwnershipError('only the original process/thread owns this journal')
        if self._committing:
            raise JournalOwnershipError('journal operations cannot reenter commit()')

    def _fault(self, stage):
        if self._fault_callback is not None:
            self._fault_callback(stage)

    def commit(self, state, events: Iterable[dict], metric: dict):
        """Atomically persist the complete head plus its rows / 原子提交完整 head.

        commit_seq starts at 0 and increases by exactly 1. event_seq starts at
        1 and is contiguous across commits. The caller supplies every row's
        commit_seq; mismatched watermarks are rejected rather than rewritten.
        """
        self._assert_owner()
        if type(state) is not dict:
            raise TypeError('state must be a dict')
        seq = _sequence(state.get('commit_seq'), 'state.commit_seq')
        state_hash = state.get('state_hash')
        if type(state_hash) is not str or not state_hash:
            raise ValueError('state.state_hash must be supplied by the kernel')
        if type(metric) is not dict or _sequence(metric.get('commit_seq'), 'metric.commit_seq') != seq:
            raise ValueError('metric.commit_seq must equal state.commit_seq')
        if 'state_hash' in metric and metric['state_hash'] != state_hash:
            raise ValueError('metric.state_hash must equal state.state_hash')
        metric_json = _json_row(metric, 'metric')
        body = codec.dumps(state)
        rows = []
        for event in events:
            if type(event) is not dict:
                raise TypeError('each event must be a dict')
            event_seq = _sequence(event.get('event_seq'), 'event.event_seq', minimum=1)
            if _sequence(event.get('commit_seq'), 'event.commit_seq') != seq:
                raise ValueError('event.commit_seq must equal state.commit_seq')
            rows.append((event_seq, seq, _json_row(event, 'event')))
        connection = self._connection
        self._committing = True
        try:
            connection.execute('BEGIN IMMEDIATE')
            last = connection.execute('SELECT MAX(seq) FROM commits').fetchone()[0]
            expected_seq = 0 if last is None else last + 1
            if seq != expected_seq:
                raise ValueError(f'commit_seq must be {expected_seq}, got {seq}')
            last_event = connection.execute('SELECT COALESCE(MAX(event_seq), 0) FROM events').fetchone()[0]
            for event_seq, _, _ in rows:
                if event_seq != last_event + 1:
                    raise ValueError(f'event_seq must be {last_event + 1}, got {event_seq}')
                last_event = event_seq
            if 'last_event_seq' in state and state['last_event_seq'] != last_event:
                raise ValueError('state.last_event_seq does not match committed events')
            connection.execute('INSERT INTO commits(seq, state_hash, metric_json) VALUES (?, ?, ?)',
                               (seq, state_hash, metric_json))
            connection.executemany('INSERT INTO events(event_seq, commit_seq, body_json) VALUES (?, ?, ?)', rows)
            connection.execute('''INSERT INTO latest_state(singleton, commit_seq, body) VALUES (1, ?, ?)
                                  ON CONFLICT(singleton) DO UPDATE SET
                                  commit_seq=excluded.commit_seq, body=excluded.body''',
                               (seq, sqlite3.Binary(body)))
            self._fault('before_commit')
            connection.execute('COMMIT')
            self._fault('after_commit')
        except BaseException:
            if connection.in_transaction:
                connection.execute('ROLLBACK')
            raise
        finally:
            self._committing = False

    def head(self):
        """Decode the last committed full state; no history replay is required."""
        self._assert_owner()
        row = self._connection.execute('''SELECT l.commit_seq, l.body, c.state_hash
                                         FROM latest_state l JOIN commits c
                                         ON c.seq=l.commit_seq WHERE l.singleton=1''').fetchone()
        if row is None:
            return None
        state = codec.loads(bytes(row[1]))
        if type(state) is not dict or state.get('commit_seq') != row[0] or state.get('state_hash') != row[2]:
            raise ValueError('journal head metadata does not match its committed state')
        return state

    def records(self, stream, through_commit_seq=None):
        """Read metric/event dict rows in stable sequence order / 依序讀取列."""
        return list(self.iter_records(stream, through_commit_seq))

    def iter_records(self, stream, through_commit_seq=None, batch_size=256):
        """Stream a pinned commit view using bounded fetchmany batches.

        The upper bound is captured when iteration starts, so later commits
        cannot leak into an in-progress projection recovery. No full-history
        list is allocated. This iterator remains owned by the writer thread.
        """
        self._assert_owner()
        if stream not in ('metrics', 'events'):
            raise ValueError('stream must be metrics or events')
        if type(batch_size) is not int or not 1 <= batch_size <= 4096:
            raise ValueError('batch_size must be an integer in [1, 4096]')
        bound = (self._connection.execute('SELECT MAX(seq) FROM commits').fetchone()[0]
                 if through_commit_seq is None else
                 _sequence(through_commit_seq, 'through_commit_seq'))
        if bound is None:
            return
        condition = ' WHERE ' + ('seq' if stream == 'metrics' else 'commit_seq') + ' <= ?'
        query = ('SELECT metric_json FROM commits' + condition + ' ORDER BY seq'
                 if stream == 'metrics' else
                 'SELECT body_json FROM events' + condition + ' ORDER BY event_seq')
        cursor = self._connection.execute(query, (bound,))
        try:
            while True:
                self._assert_owner()
                batch = cursor.fetchmany(batch_size)
                if not batch:
                    return
                for row in batch:
                    self._assert_owner()
                    yield json.loads(row[0])
        finally:
            cursor.close()

    def backup(self, destination):
        """Publish an exclusive consistent SQLite backup, without live WAL/SHM.

        The kernel provides a quiescent cut point. SQLite's backup API copies
        committed pages; a same-directory temporary file is fsynced and linked
        exclusively into place, so an existing sealed backup is never replaced.
        """
        self._assert_owner()
        destination = Path(destination).absolute()
        if os.path.lexists(destination):
            raise FileExistsError(f'backup already exists: {destination}')
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=destination.name + '.backup-', dir=destination.parent)
        os.close(fd)
        target = None
        try:
            target = sqlite3.connect(temporary, isolation_level=None)
            target.execute('PRAGMA synchronous=FULL')
            self._connection.backup(target)
            target.execute('PRAGMA journal_mode=DELETE')
            target.close()
            target = None
            fd = os.open(temporary, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            os.link(temporary, destination, follow_symlinks=False)
            _fsync_directory(destination.parent)
        finally:
            if target is not None:
                target.close()
            if os.path.lexists(temporary):
                os.unlink(temporary)
            _fsync_directory(destination.parent)
        return destination

    def _dispose(self):
        try:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
        finally:
            if self._lock_fd is not None:
                os.close(self._lock_fd)
                self._lock_fd = None
            self._closed = True

    def close(self):
        if self._closed:
            return
        self._assert_owner()
        self._dispose()

    def __enter__(self):
        self._assert_owner()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
