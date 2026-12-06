from .timing import trace
import json
import hashlib
import hmac
import shutil
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from .config import settings
from .observability import latency, logger
from .providers import ContactCardsError, normalize, verify_signature
from .storage import Conflict, Store


def create_app(config=None, store=None, lifespan=None, loop_health=None):
    config = config or settings(load_provider_tokens=False)
    store = store or Store(config.database_url.get_secret_value())
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware('http')
    async def measure_request(request, call_next):
        with latency('gateway_http'):
            return await call_next(request)

    def account_for(provider, code):
        account = config.accounts.get(code)
        if not account or account.provider != provider or not account.enabled:
            raise HTTPException(404, 'Account unavailable')
        return account

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    @app.get('/ready')
    def ready():
        try:
            with store.connect(transaction=False) if hasattr(store, 'path') else store.connect() as conn:
                if not conn.execute(
                    'SELECT version FROM messaging_schema WHERE version=1'
                ).fetchone():
                    raise RuntimeError('Queue schema unavailable')
        except Exception:
            raise HTTPException(503, 'Durable queue unavailable') from None
        if loop_health is not None:
            loops = loop_health()
            if not loops or not all(value['healthy'] for value in loops.values()):
                raise HTTPException(503, 'Required channel loop unavailable')
        return {'status': 'ok'}

    @app.get('/diagnostics')
    def diagnostics(request: Request):
        token = config.diagnostics_token
        if not token or not hmac.compare_digest(
            request.headers.get('authorization', '').encode(),
            ('Bearer ' + token.get_secret_value()).encode(),
        ):
            raise HTTPException(403, 'Diagnostics authentication required')
        ready()
        try:
            with store.connect(transaction=False) if hasattr(store, 'path') else store.connect() as conn:
                pending = conn.execute("SELECT count(*) AS count,MIN(created_at) AS oldest FROM incoming_event WHERE state NOT IN ('done','ignored')").fetchone()
                review = conn.execute("SELECT count(*) AS count FROM outgoing_operation WHERE outcome->>'status'='review'").fetchone()['count']
                from .health import age_seconds, channel_capabilities, reception_health
                polling = conn.execute('SELECT provider_account,updated_at FROM telegram_polling').fetchall()
                backlog = conn.execute("SELECT account,MIN(created_at) AS oldest FROM incoming_event WHERE state NOT IN ('done','ignored') GROUP BY account").fetchall()
            return {'service': config.service,
                    'accounts': {code: {'provider': account.provider, 'provider_account': account.provider_account}
                                 for code, account in config.accounts.items()}, 'loops': loop_health() if loop_health else {}, 'pending': pending['count'],
                    'oldest_pending_seconds': age_seconds(pending['oldest'], time.time()),
                    'outgoing_review': review,
                    'disk_free_bytes': shutil.disk_usage(store.path.parent).free if hasattr(store, 'path') else None,
                    'reception': reception_health(config, polling, backlog),
                    'capabilities': channel_capabilities(config)}
        except Exception:
            raise HTTPException(503, 'Diagnostics unavailable') from None

    @app.get('/webhooks/whatsapp/{code}', response_class=PlainTextResponse)
    async def verify(code: str, request: Request):
        import hmac

        account = account_for('whatsapp', code)
        if account.reception != 'webhook':
            raise HTTPException(409, 'Webhook reception is disabled')
        query = request.query_params
        if query.get('hub.mode') != 'subscribe' or not hmac.compare_digest(
            query.get('hub.verify_token', '').encode(),
            account.verify_token.get_secret_value().encode(),
        ):
            raise HTTPException(403, 'Verification failed')
        return query.get('hub.challenge', '')

    @app.post('/webhooks/{provider}/{code}')
    async def webhook(provider: str, code: str, request: Request):
        account = account_for(provider, code)
        if account.reception != 'webhook':
            raise HTTPException(409, 'Webhook reception is disabled')
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 1048576:
                raise HTTPException(413, 'Payload too large')
        if not verify_signature(account, raw, request.headers):
            raise HTTPException(403, 'Verification failed')
        try:
            events = normalize(account, json.loads(raw))
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            OverflowError,
        ) as error:
            category = 'invalid_contact_cards:' + error.category if isinstance(error, ContactCardsError) else 'invalid_payload'
            logger.warning('webhook_rejected provider=%s category=%s', provider, category)
            raise HTTPException(400, 'Invalid webhook') from None
        try:
            fresh = []
            for key, kind, payload in events:
                identity = hashlib.sha256((account.provider_account + ':' + key).encode()).hexdigest()
                previous = account.replay_receipts.get(identity)
                if previous is not None:
                    digest = hashlib.sha256(json.dumps([kind, payload], sort_keys=True).encode()).hexdigest()
                    if previous != digest:
                        raise Conflict('Conflicting historical event identity')
                else:
                    fresh.append((key, kind, payload))
            events = fresh
            for key, kind, payload in events:
                trace('reception', code, payload.get('id', key))
            await run_in_threadpool(store.ingest, code, events)
            for key, kind, payload in events:
                trace('durable_queue', code, payload.get('id', key))
        except Conflict:
            raise HTTPException(409, 'Conflicting event identity') from None
        except Exception:
            raise HTTPException(503, 'Durable queue unavailable') from None
        return {'received': True}

    return app
