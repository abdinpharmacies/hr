import json


def import_events(env, company, path):
    if not env.su:
        raise PermissionError('Run the one-time historical import in an authorized Odoo administration shell.')
    events = json.loads(path.read_text())
    event_model = env['ab_ecommerce_monitoring_event'].with_company(company)
    active_languages = set(env['res.lang'].search([]).mapped('code'))
    created = 0
    for item in events:
        if event_model.search_count([('company_id', '=', company.id), ('reference', '=', item['reference'])]):
            continue
        values = {key: value for key, value in item.items() if key not in ('title', 'summary', 'details')}
        values.update({key: item[key]['en_US'] for key in ('title', 'summary', 'details')})
        values['hostname'] = 'abdinpharmacies.com'
        values['company_id'] = company.id
        event = event_model.with_context(lang='en_US').create(values)
        for language in ('ar', 'ar_001'):
            if language in active_languages:
                event.with_context(lang=language).write({
                    key: item[key]['ar_001'] for key in ('title', 'summary', 'details')
                })
        created += 1
    return {'created': created, 'existing': len(events) - created, 'total_source_events': len(events)}
