import asyncio
from contextlib import asynccontextmanager
import logging
import threading
import time

import httpx

from .channel_registry import register
from .odoo import Odoo
from .queue_owner import QueueOwner


class ChannelSupervisor:
    def __init__(self, config, auth, store, client_factory=httpx.Client):
        self.config, self.auth, self.store = config, auth, store
        self.client_factory = client_factory
        self.stop = threading.Event()
        self.threads = {}
        self.states = {}
        self.guard = threading.Lock()
        self.failure = None
        self.shutdown = None
        self.owner = QueueOwner(store.path)

    def health(self):
        with self.guard:
            states = {name: dict(value) for name, value in self.states.items()}
        now = time.monotonic()
        return {name: {'healthy': self.threads[name].is_alive() and not self.failure
                      and now - state['heartbeat'] < 180,
                      'heartbeat_age_seconds': max(0, now - state['heartbeat']),
                      'failures': state['failures']} for name, state in states.items()}

    def heartbeat(self, name, failures=0):
        with self.guard:
            self.states[name] = {'heartbeat': time.monotonic(), 'failures': failures}

    def spawn(self, name, target):
        self.heartbeat(name)

        def supervise():
            try:
                target(name)
                if not self.stop.is_set():
                    raise RuntimeError('Required channel loop exited')
            except BaseException as error:
                if not self.stop.is_set():
                    with self.guard:
                        self.failure = type(error).__name__
                    logging.error('Required channel loop failed: %s', name)
                    self.stop.set()

        thread = threading.Thread(target=supervise, name=name, daemon=True)
        self.threads[name] = thread
        thread.start()

    def cycles(self, name, worker, idle):
        failures = 0
        while not self.stop.is_set():
            try:
                if name == 'delivery' and self.config.service == 'fastelegram':
                    worker.accounts = list(self.config.accounts)
                progress = worker.tick()
                failures = 0
                self.heartbeat(name)
            except Exception:
                failures += 1
                self.heartbeat(name, failures)
                if failures >= 3:
                    raise
                logging.warning('Channel loop cycle deferred: %s', name)
                progress = False
            if not progress:
                self.stop.wait(idle)

    def delivery(self, name):
        from .worker import Worker
        from .website import WebsiteWorker, select_accounts

        website = self.config.service == 'fastecommerce'
        accounts = select_accounts(self.config) if website else list(self.config.accounts)
        with self.client_factory(timeout=20, follow_redirects=False) as client:
            worker = (WebsiteWorker if website else Worker)(
                self.config, self.store, Odoo(self.config, client), client, accounts=accounts)
            idle = self.config.website_idle_seconds if website else self.config.worker_idle_seconds
            self.cycles(name, worker, idle)

    def authentication(self, name):
        from .durable_auth_worker import DurableAuthWorker

        with self.client_factory(timeout=10, follow_redirects=False) as client:
            self.cycles(name, DurableAuthWorker(self.config, self.auth, self.store, client), 1)

    def polling(self, name, code):
        from .receiver import Receiver

        with self.client_factory(timeout=40, follow_redirects=False) as client:
            Receiver(code, self.config.accounts[code], self.store, client).run(
                stop=self.stop, heartbeat=lambda: self.heartbeat(name))

    def start_polling(self, code):
        name = 'polling:' + code
        with self.guard:
            if name in self.threads:
                return
        self.spawn(name, lambda loop_name: self.polling(loop_name, code))

    async def watch(self):
        while not self.stop.is_set():
            await asyncio.sleep(.25)
        if self.failure and self.shutdown:
            self.shutdown()

    @asynccontextmanager
    async def lifespan(self, app):
        if self.store.busy_timeout != 5000:
            raise RuntimeError('Independent channel queues require a 5000 ms busy timeout')
        self.owner.__enter__()
        watcher = None
        try:
            await asyncio.to_thread(self.store.initialize_wal)
            await asyncio.to_thread(register, self.config, self.auth)
            self.spawn('delivery', self.delivery)
            if self.auth and self.auth.sources:
                self.spawn('authentication', self.authentication)
            for code, account in self.config.accounts.items():
                if account.provider == 'telegram' and account.enabled and account.reception == 'polling':
                    self.start_polling(code)
            watcher = asyncio.create_task(self.watch())
            yield
        finally:
            self.stop.set()
            if watcher:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
            deadline = time.monotonic() + 50
            for thread in self.threads.values():
                await asyncio.to_thread(thread.join, max(0, deadline - time.monotonic()))
            if any(thread.is_alive() for thread in self.threads.values()):
                self.failure = 'ShutdownTimeout'
                raise RuntimeError('Channel loops did not stop; ownership remains held until process exit')
            self.owner.__exit__(None, None, None)
