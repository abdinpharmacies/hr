import os
import runpy
import sys

from .auth_config import auth_settings
from .channel_registry import register
from .config import settings
from .queue_owner import QueueOwner
from .storage import Store


def configuration(service):
    os.environ['CRM_CHANNEL_SERVICE'] = service
    os.environ.setdefault('CRM_MESSAGING_CONFIG', f'/etc/{service}/config.json')
    if service == 'fastwhatsapp':
        os.environ.setdefault('CRM_AUTH_CONFIG', '/etc/fastwhatsapp/auth.json')
    config = settings(load_provider_tokens=False)
    auth = auth_settings() if service == 'fastwhatsapp' else None
    return config, auth


def prepare(service, *, migrate=False):
    config, auth = configuration(service)
    if migrate:
        store = Store(config.database_url.get_secret_value())
        with QueueOwner(store.path):
            register(config, auth, migrate=True)
    else:
        register(config, auth)
    return config, auth


def create_app(service):
    from .channel_supervisor import ChannelSupervisor

    config, auth = configuration(service)
    store = Store(config.database_url.get_secret_value())
    supervisor = ChannelSupervisor(config, auth, store)
    options = {'config': config, 'store': store, 'lifespan': supervisor.lifespan,
               'loop_health': supervisor.health}
    if service == 'fastwhatsapp':
        from .auth_receiver import create_app as factory
        options['auth'] = auth
    else:
        from .main import create_app as factory
    app = factory(**options)
    app.state.channel_supervisor = supervisor
    return app


def run(service):
    if len(sys.argv) < 2:
        raise SystemExit('Choose api, ops COMMAND, backup or monitor')
    command = sys.argv.pop(1)
    if command == 'ops' and sys.argv[1:] == ['migrate']:
        prepare(service, migrate=True)
        return
    if command == 'api':
        import uvicorn

        ports = {'fastwhatsapp': 5088, 'fastelegram': 5089, 'fastecommerce': 5090}
        port = int(os.environ.get('CRM_CHANNEL_PORT', ports[service]))
        if not 1024 <= port <= 65535:
            raise ValueError('Invalid channel API port')
        app = create_app(service)
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port,
                                workers=1, access_log=False, proxy_headers=False))
        supervisor = app.state.channel_supervisor
        supervisor.shutdown = lambda: setattr(server, 'should_exit', True)
        server.run()
        if supervisor.failure or not server.started:
            raise SystemExit(1)
        return
    modules = {'ops': 'ops', 'backup': 'backup', 'monitor': 'channel_monitor'}
    if command not in modules:
        raise SystemExit('Separate worker and receiver processes are unsupported; run the single channel API owner')
    prepare(service)
    runpy.run_module(__package__ + '.' + modules[command], run_name='__main__')
