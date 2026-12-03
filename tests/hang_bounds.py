"""Wall-clock hang guards shared by the live-server tests.

These bound how long a test waits for a loopback reply, a handler event or a server thread
before it fails as hung. They are not the behavior under test: the server's own socket,
body and overload deadlines are asserted separately with their own values. A loaded host
(parallel test workers, memory pressure, other processes) can pause a test process for many
seconds, so the guard is generous; a genuine deadlock still fails, only later.
"""

from typing import Final

HANG_SECONDS: Final = 60.0
