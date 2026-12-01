import fcntl
import os
from pathlib import Path
import stat

from .storage import Conflict


class QueueOwner:
    def __init__(self, path):
        self.path = Path(str(path) + '.owner.lock')
        self.descriptor = None

    def __enter__(self):
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077:
                raise RuntimeError('Queue owner lock must be a private regular file')
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Conflict('Stop the channel owner before starting another owner or management writer') from None
            os.ftruncate(descriptor, 0)
            os.write(descriptor, str(os.getpid()).encode())
            self.descriptor = descriptor
            return self
        except BaseException:
            os.close(descriptor)
            raise

    def __exit__(self, kind, value, traceback):
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
