# Sales Chatter 19.0.1.44.11

Loaded diagnostics still showed repeated inbox reads competing with incoming and
reply requests after conversation filtering. Scoped background inbox refreshes now
coalesce for one second after the previous successful response, using a monotonic
clock. Active-thread refresh remains immediate. Initial and full reconciliation
do not start a quiet period; full recovery arriving during an existing bounded
wait supersedes its scoped work.

All pending conversation IDs are retained. A full invalidation supersedes scoped
work, and a consumed batch cannot trigger an unnecessary full reload. Employee,
company, navigation, search, pagination and destruction checks remain authoritative
before delayed work starts and before its result is applied. No source UI strings
changed. Full-source correctness and performance comparison remain required.
