Explicit operation progress
===========================

Use ``self.web_progress_iter(data, msg='', total=None, cancellable=True,
log_level='info')`` in a Python loop. Items are yielded unchanged. An unsized
source shows an item count; a supplied total never limits iteration.

Each iterator has its own ID, including nested iterators. Only the owner's
authenticated backend tabs receive counts. The caller's label is used in
server logs only. Updates are throttled to once per five seconds, in a separate
progress transaction. The widget expires after one minute without an event.

Cancellation is cooperative, checked between items and on exhaustion. It
cannot undo previously committed work or external calls. A reporting outage
disables tracking for that iterator. Closing the widget on exhaustion does
not indicate that the surrounding business transaction committed.
