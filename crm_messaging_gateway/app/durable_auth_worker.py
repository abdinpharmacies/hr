import hashlib
import logging

from .auth_worker import AuthSendClient, AuthWorker, exchange
from .providers import send


class DurableAuthWorker(AuthWorker):
    def send_authorized(self, source_id, source, lease, account, operation):
        token = hashlib.sha256((lease['delivery'] + ':' + lease['lease']).encode()).hexdigest()
        row = self.store.persist_outgoing('auth:' + source_id, {
            'token': token, 'attempt': 1, 'provider': 'authentication',
            'delivery': lease['delivery'], 'auth_lease': lease['lease'],
            'destination': lease['delivery'],
        })
        with self.store.connect() as conn:
            row = conn.execute(
                "UPDATE outgoing_operation SET state='sending',sends=1,lease_until=now()+120 "
                "WHERE id=? AND state='stored' RETURNING *", (row['id'],)).fetchone()
        if not row:
            return
        outcome = send(AuthSendClient(self.client, f"ab-auth:{source_id}:{lease['delivery']}"), account, operation)
        if outcome['status'] == 'failed':
            outcome = dict(outcome, error='auth_transient' if outcome.get('error') in ('unavailable', 'rate_limit') else 'auth_rejected')
        self.store.outcome(row, outcome)
        self.report_pending()

    def report_pending(self):
        accounts = ['auth:' + source for source in self.auth.sources]
        self.store.recover_sending(accounts)
        for row in self.store.stored(accounts):
            with self.store.connect() as conn:
                conn.execute("UPDATE outgoing_operation SET state='sending',sends=1,lease_until=0 WHERE id=? AND state='stored'", (row['id'],))
        self.store.recover_sending(accounts)
        for row in self.store.reports(accounts):
            source_id = row['account'].removeprefix('auth:')
            source = self.auth.sources[source_id]
            outcome = row['outcome']
            status = ('accepted' if outcome['status'] == 'accepted' else
                      'unknown' if outcome['status'] == 'review' else
                      'transient' if outcome.get('error') == 'auth_transient' else 'rejected')
            try:
                result = exchange(self.client, source, source_id, 'report',
                                  delivery=row['payload']['delivery'], lease=row['payload']['auth_lease'],
                                  status=status, reference=outcome.get('reference', ''))
                if result is not True:
                    continue
                if status == 'accepted':
                    result = exchange(self.client, source, source_id, 'status',
                                      delivery=row['payload']['delivery'], status='accepted',
                                      reference=outcome['reference'])
                    if result is not True:
                        continue
                self.store.reported(row)
            except Exception:
                logging.warning('Authentication outcome retained for later reporting')

    def tick(self):
        self.report_pending()
        super().tick()
