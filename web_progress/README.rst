Explicit operation progress
===========================

Use ``self.web_progress_iter(data, msg='', total=None, cancellable=True,
log_level='info')`` in a Python loop. Items are yielded unchanged. An unsized
source shows an item count; a supplied total never limits iteration.

The Progress dropdown beside Activities lists active iterators for the
execution user. The owner is the operation's creator. Titles are translated
from a fixed vocabulary; arbitrary caller messages remain in server logs.
Each iterator has its own ID and count. A new tab picks up an operation on its
next event; there is no discovery poll. Entries expire after one minute of
silence and reappear on the next update. Disappearance is not proof of success.

The existing **Replicate External Data** menu is the supported automatic-window
entry point. Its launch token exists only in the initiating tab until the
server action settles. A short action does not flash a window. Minimize
applies to the entire launch; Open in the dropdown reopens a phase.
Replication currently switches to user 2: if another user launches it, only
the execution user receives progress, without an automatic window.

Other launch paths are dropdown-only: accounting record writes, payroll
wizard buttons, purchase wizards and maintenance operations, tax invoice
actions, individual replication methods, cron, shell and queued jobs.
Extending automatic opening requires an explicit launcher; no global RPC,
download, report, cron or loading-screen hooks are used.

Cancellation is cooperative, checked between items and on exhaustion. It
cannot undo previously committed work or external calls. A reporting outage
disables tracking for that iterator. Closing the widget on exhaustion does
not indicate that the surrounding business transaction committed.
