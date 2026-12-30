from uuid import UUID

from .allocation import digest, number


READ_ACTIONS = {'workspace', 'catalog', 'browser_snapshot'}
WRITE_ACTIONS = {'start_session', 'new_document', 'save_draft', 'add_group', 'preload',
                 'recount_group', 'mark_ready', 'reopen_for_recount', 'save_to_store',
                 'save_all_to_store', 'retry_delivery', 'commit_browser'}
ACTIONS = READ_ACTIONS | WRITE_ACTIONS


def positive(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise ValueError('Invalid identifier')
    return value


def identity(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError('Invalid identity')
    return value


def validate(action, payload):
    shapes = {
        'browser_snapshot': set(), 'commit_browser': {'owner_uuid', 'store_code', 'company_id', 'post', 'sessions'},
        'workspace': {'session_id'}, 'catalog': {'document_id', 'query', 'offset', 'limit'},
        'start_session': set(), 'new_document': {'session_id', 'correction_id'},
        'save_draft': {'document_id', 'revision', 'counts'},
        'add_group': {'document_id', 'revision', 'product_id', 'group_key'},
        'recount_group': {'document_id', 'revision', 'line_id'},
        'save_all_to_store': {'document_id', 'revision', 'session_revision'},
    }
    expected = shapes.get(action, {'document_id', 'revision'})
    if action not in ACTIONS or not isinstance(payload, dict) or set(payload) != expected:
        raise ValueError('Invalid action')
    if action == 'commit_browser':
        validate_browser(payload)
    for key in ('document_id', 'session_id', 'correction_id', 'line_id', 'product_id'):
        if key in payload and not (key in ('session_id', 'correction_id') and payload[key] is False):
            positive(payload[key])
    for key in ('revision', 'session_revision', 'group_key'):
        if key in payload and (not isinstance(payload[key], str) or len(payload[key]) != 64):
            raise ValueError('Invalid revision')
    if action == 'catalog' and (not isinstance(payload['query'], str) or len(payload['query']) > 256
            or type(payload['offset']) is not int or not 0 <= payload['offset'] <= 20000
            or type(payload['limit']) is not int or not 1 <= payload['limit'] <= 100):
        raise ValueError('Invalid catalog query')
    if action == 'save_draft' and (not isinstance(payload['counts'], list) or len(payload['counts']) > 20000):
        raise ValueError('Invalid counts')
    if action == 'save_draft':
        for row in payload['counts']:
            if not isinstance(row, dict) or set(row) != {'id', 'counted'}:
                raise ValueError('Invalid count line')
            positive(row['id'])
            if row['counted'] is not None:
                number(row['counted'], nonnegative=True)
    if len(str(payload)) > 4000000:
        raise ValueError('Request is too large')
    return digest([action, payload])


def validate_browser(payload):
    identity(payload['owner_uuid'])
    positive(payload['company_id'])
    if (type(payload['post']) is not bool or not isinstance(payload['store_code'], str)
            or not 0 < len(payload['store_code']) <= 256 or not isinstance(payload['sessions'], list)
            or not 0 < len(payload['sessions']) <= 100):
        raise ValueError('Invalid browser submission')
    documents, lines = set(), 0
    sessions = set()
    for session in payload['sessions']:
        if (not isinstance(session, dict) or set(session) != {'key', 'server_id', 'revision', 'documents'}
                or not isinstance(session['key'], str) or not 0 < len(session['key']) <= 100
                or session['key'] in sessions or not isinstance(session['documents'], list)
                or not 0 < len(session['documents']) <= 1000):
            raise ValueError('Invalid browser session')
        sessions.add(session['key'])
        if session['server_id'] is not False:
            positive(session['server_id'])
            if not isinstance(session['revision'], str) or len(session['revision']) != 64:
                raise ValueError('Invalid browser revision')
        elif session['revision'] is not False:
            raise ValueError('Invalid browser revision')
        for document in session['documents']:
            if (not isinstance(document, dict) or set(document) != {
                    'identity', 'server_id', 'revision', 'correction_id', 'state', 'lines'}
                    or document['state'] not in ('draft', 'ready') or document['identity'] in documents
                    or not isinstance(document['lines'], list) or len(document['lines']) > 20000):
                raise ValueError('Invalid browser document')
            identity(document['identity'])
            documents.add(document['identity'])
            if document['server_id'] is not False:
                positive(document['server_id'])
                if not isinstance(document['revision'], str) or len(document['revision']) != 64:
                    raise ValueError('Invalid browser revision')
            elif document['revision'] is not False:
                raise ValueError('Invalid browser revision')
            if document['correction_id'] is not False:
                positive(document['correction_id'])
            if payload['post'] and document['state'] != 'ready':
                raise ValueError('Prepare the document locally first')
            groups = set()
            for line in document['lines']:
                if (not isinstance(line, dict) or set(line) != {
                        'key', 'product_id', 'counted', 'expected', 'stock_revision', 'recount'}
                        or not isinstance(line['key'], str) or len(line['key']) != 64
                        or line['key'] in groups or not isinstance(line['stock_revision'], str)
                        or len(line['stock_revision']) != 64 or type(line['recount']) is not bool):
                    raise ValueError('Invalid browser count')
                groups.add(line['key'])
                positive(line['product_id'])
                number(line['expected'], nonnegative=True)
                if line['counted'] is not None:
                    number(line['counted'], nonnegative=True)
                elif document['state'] == 'ready':
                    raise ValueError('Incomplete browser count')
            if document['state'] == 'ready' and not groups:
                raise ValueError('Empty browser count')
            lines += len(document['lines'])
            if lines > 20000:
                raise ValueError('Too many browser count lines')


def validate_request(request):
    if not isinstance(request, dict) or set(request) != {
            'schema', 'identity', 'source_uuid', 'source_serial', 'source_origin',
            'actor', 'actor_name', 'store', 'gateway', 'company', 'store_code', 'target_serial', 'route', 'action', 'payload', 'lang'}:
        raise ValueError('Invalid request')
    if request['schema'] != 'stocktaking-remote-1':
        raise ValueError('Invalid schema')
    identity(request['identity'])
    identity(request['source_uuid'])
    for key in ('source_serial', 'target_serial', 'actor', 'store', 'company'):
        positive(request[key])
    if (not isinstance(request['source_origin'], str) or not 1 <= len(request['source_origin']) <= 256
            or not isinstance(request['actor_name'], str) or not 1 <= len(request['actor_name']) <= 256
            or not isinstance(request['store_code'], str) or not 1 <= len(request['store_code']) <= 256
            or not isinstance(request['lang'], str) or len(request['lang']) > 16
            or not isinstance(request['route'], str) or len(request['route']) != 64
            or not isinstance(request['gateway'], str) or len(request['gateway']) != 64):
        raise ValueError('Invalid request metadata')
    validate(request['action'], request['payload'])
    return digest(request)


def validate_result(action, result):
    if not isinstance(result, dict) or set(result) != {'value', 'session_id', 'session_revision'}:
        raise ValueError('Invalid result')
    if result['session_id'] is not False:
        positive(result['session_id'])
        if not isinstance(result['session_revision'], str) or len(result['session_revision']) != 64:
            raise ValueError('Invalid session revision')
    elif result['session_revision'] is not False:
        raise ValueError('Invalid session revision')
    if action == 'start_session':
        positive(result['value'])
        if result['session_id'] != result['value']:
            raise ValueError('Invalid session identity')
    elif not isinstance(result['value'], dict):
        raise ValueError('Invalid action result')
    return result
