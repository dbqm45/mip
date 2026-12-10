"""Identity of this running process: which server a job belongs to.

New for every start, even in the same container: a job that was left by an earlier process of the same host is
somebody else's, and nobody is running it any more.
"""

from __future__ import annotations

import os
import socket
import uuid

INSTANCE_ID = f"{socket.gethostname()[:60]}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
