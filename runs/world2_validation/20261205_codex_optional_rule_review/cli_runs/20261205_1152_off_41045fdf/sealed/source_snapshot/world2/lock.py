"""Exclusive owner-identified heavy-job lock / 具擁有者識別的重工作鎖.

Existing locks, including stale or malformed locks, are never reclaimed
automatically. Only the creating process can unlink the matching inode/token.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import stat


class LockHeldError(FileExistsError):
    """A pre-existing lock requires owner/manual reconciliation."""


class LockOwnershipError(RuntimeError):
    """The release request does not identify the creating owner/inode."""


def _process_start_time(pid):
    # Linux /proc/PID/stat field 22; comm can contain spaces and parentheses.
    text = Path(f'/proc/{pid}/stat').read_text()
    return int(text[text.rfind(')') + 2:].split()[19])


def _fsync_parent(path):
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class HeavyJobLock:
    """Acquire with O_EXCL; release only one's own lock / 只釋放自己的鎖."""

    def __init__(self, path, run_id):
        if type(run_id) is not str or not run_id:
            raise ValueError('run_id must be a nonempty string')
        self.path = Path(path).absolute()
        self.run_id = run_id
        self._fd = None
        self._identity = None
        self._owner = None

    def acquire(self):
        if self._fd is not None:
            raise LockHeldError('this lock object already owns a lock')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        owner = {'pid': os.getpid(), 'run_id': self.run_id,
                 'token': secrets.token_hex(32),
                 'process_start_time_ticks': _process_start_time(os.getpid())}
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError as error:
            raise LockHeldError(f'heavy-job lock already exists; not reclaimed: {self.path}') from error
        identity = os.fstat(fd)
        try:
            payload = (json.dumps(owner, ensure_ascii=False, sort_keys=True) + '\n').encode()
            with os.fdopen(fd, 'wb', closefd=False) as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            _fsync_parent(self.path)
        except BaseException:
            # We just created this exact inode. Cleanup cannot touch a replaced
            # path and never reclaims an older process's lock.
            try:
                current = self.path.lstat()
                if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                    self.path.unlink()
                    _fsync_parent(self.path)
            finally:
                os.close(fd)
            raise
        self._fd = fd
        self._identity = (identity.st_dev, identity.st_ino)
        self._owner = owner
        return self

    def release(self):
        if self._fd is None:
            return False
        if os.getpid() != self._owner['pid'] or _process_start_time(os.getpid()) != self._owner['process_start_time_ticks']:
            raise LockOwnershipError('only the creating PID/process incarnation may release this lock')
        try:
            try:
                current = self.path.lstat()
                if not stat.S_ISREG(current.st_mode) or (current.st_dev, current.st_ino) != self._identity:
                    raise LockOwnershipError('lock path was replaced; refusing to unlink')
                read_fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    opened = os.fstat(read_fd)
                    if (opened.st_dev, opened.st_ino) != self._identity:
                        raise LockOwnershipError('lock changed during release verification')
                    with os.fdopen(read_fd, 'rb', closefd=False) as source:
                        data = source.read(65537)
                    if len(data) > 65536 or json.loads(data) != self._owner:
                        raise LockOwnershipError('lock token/owner payload changed; refusing to unlink')
                finally:
                    os.close(read_fd)
                final = self.path.lstat()
                if (final.st_dev, final.st_ino) != self._identity:
                    raise LockOwnershipError('lock changed immediately before release')
                self.path.unlink()
                _fsync_parent(self.path)
            except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError) as error:
                raise LockOwnershipError('owned lock is missing or malformed; no other lock removed') from error
        finally:
            os.close(self._fd)
            self._fd = None
            self._identity = None
            self._owner = None
        return True

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, traceback):
        self.release()
