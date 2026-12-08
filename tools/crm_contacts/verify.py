import json

from lxml import etree


def verify(env):
    assert 'ab_crm_customer' not in env.registry
    contacts = env['ab_crm_contacts'].with_context(active_test=False)
    assert contacts._table == 'ab_crm_contacts'
    assert contacts._fields['identity_ids'].comodel_name == 'ab_crm_identity'
    assert env['ab_crm_identity']._fields['customer_id'].comodel_name == contacts._name
    assert env['ab_crm_conversation']._fields['customer_id'].comodel_name == contacts._name
    configuration = env.ref('ab_crm_core.menu_configuration')
    children = (
        'ab_crm_core.menu_ab_crm_channel', 'ab_crm_messaging.menu_accounts',
        'ab_crm_sales_workspace.menu_saved_replies', 'ab_crm_sales_workspace.menu_branch_locations',
    )
    for xmlid in children:
        assert env.ref(xmlid).parent_id == configuration, xmlid
    assert not env.ref('ab_crm_core.menu_ab_crm_identity').active
    assert not env.ref('ab_crm_messaging.menu_channel_list').active
    action = env.ref('ab_crm_core.action_ab_crm_customer')
    assert action.res_model == contacts._name
    view_id = env.ref('ab_crm_core.view_ab_crm_customer_form').id
    for lang, label, title in (('en_US', 'Configurations', 'Contacts'), ('ar_001', 'الإعدادات', 'جهات الاتصال')):
        assert configuration.with_context(lang=lang).name == label
        assert action.with_context(lang=lang).name == title
        arch = etree.fromstring(contacts.with_context(lang=lang).get_view(view_id, 'form')['arch'])
        pages = arch.xpath('//page[@name="channel_identities"]')
        assert len(pages) == 1
        assert pages[0].get('string') == ('Channel Identities' if lang == 'en_US' else 'هويات القنوات')
        assert pages[0].xpath('.//field[@name="identity_ids"]')
    env.cr.execute("SELECT count(*) FROM ir_model_fields WHERE model='ab_crm_customer' OR relation='ab_crm_customer'")
    assert env.cr.fetchone()[0] == 0
    env.cr.execute("SELECT count(*) FROM ab_crm_identity i LEFT JOIN ab_crm_contacts c ON c.id=i.customer_id WHERE i.customer_id IS NOT NULL AND c.id IS NULL")
    assert env.cr.fetchone()[0] == 0
    print(json.dumps({'status': 'passed', 'menus': 4, 'languages': ['en_US', 'ar_001'],
                      'contacts': contacts.search_count([]),
                      'identities': env['ab_crm_identity'].with_context(active_test=False).search_count([])}))


verify(env)
env.cr.rollback()
