import argparse
import configparser
import hashlib
import json

import psycopg2
from psycopg2 import sql

MARKER = 'ab_crm_whatsapp_workspace.isolated_storage'
TABLES = (
    ('ab_whatsapp_contact', 'ab_crm_whatsapp_profile'),
    ('ab_whatsapp_template', 'ab_crm_whatsapp_template'),
    ('ab_whatsapp_message', 'ab_crm_whatsapp_history'),
)


def connect(config_path, database):
    config = configparser.RawConfigParser()
    if not config.read(config_path) or config['options'].get('db_name') != database:
        raise ValueError('Configuration must name the exact target database')
    options = config['options']
    parameters = {name[3:]: options[name] for name in ('db_host', 'db_port', 'db_user', 'db_password')
                  if options.get(name) and options[name].lower() != 'false'}
    return psycopg2.connect(dbname=database, connect_timeout=5, **parameters)


def digest(cursor, table):
    cursor.execute(sql.SQL('SELECT row_to_json(t)::text FROM {} t ORDER BY id').format(sql.Identifier(table)))
    result = hashlib.sha256()
    count = 0
    while rows := cursor.fetchmany(10000):
        for row, in rows:
            result.update(row.encode())
            result.update(b'\n')
            count += 1
    return {'count': count, 'sha256': result.hexdigest()}


def migrate(connection, apply=False):
    connection.set_session(readonly=not apply, isolation_level='SERIALIZABLE')
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout='5s'")
        cursor.execute("SET LOCAL statement_timeout='120s'")
        cursor.execute('SELECT value FROM ir_config_parameter WHERE key=%s', (MARKER,))
        marker = cursor.fetchone()
        for old, new in TABLES:
            cursor.execute('SELECT to_regclass(%s),to_regclass(%s)', (old, new))
            source, target = cursor.fetchone()
            if (not marker and not source) or bool(target) != bool(marker):
                raise ValueError('Conflicting WhatsApp storage migration state')
        if marker:
            if marker != ('1',):
                raise ValueError('Unsupported WhatsApp storage migration marker')
            connection.rollback()
            return {'status': 'already_migrated'}
        cursor.execute("SELECT latest_version FROM ir_module_module WHERE name='ab_crm_whatsapp_workspace' AND state IN ('installed','to upgrade')")
        version = cursor.fetchone()
        if not version or not version[0] or not version[0].startswith(('19.0.1.', '19.0.2.')):
            raise ValueError('Expected the installed legacy-dependent CRM WhatsApp workspace')
        if apply:
            cursor.execute('SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()')
            if cursor.fetchone()[0]:
                raise ValueError('Stop all application and database sessions before applying')
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext('crm_whatsapp_isolation'))")
            cursor.execute('LOCK TABLE ab_whatsapp_contact,ab_whatsapp_message,ab_whatsapp_template,ab_crm_message,ab_crm_whatsapp_account_template_rel IN ACCESS EXCLUSIVE MODE')
        before = {old: digest(cursor, old) for old, new in TABLES}
        if not apply:
            connection.rollback()
            return {'status': 'ready', 'legacy': before}
        for old, new in TABLES:
            cursor.execute(sql.SQL('CREATE TABLE {} (LIKE {} INCLUDING ALL)').format(sql.Identifier(new), sql.Identifier(old)))
            cursor.execute(sql.SQL('CREATE SEQUENCE {} OWNED BY {}.id').format(sql.Identifier(new + '_id_seq'), sql.Identifier(new)))
            cursor.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN id SET DEFAULT nextval({})").format(sql.Identifier(new), sql.Literal(new + '_id_seq')))
        cursor.execute('INSERT INTO ab_crm_whatsapp_history SELECT * FROM ab_whatsapp_message WHERE crm_account_id IS NOT NULL OR crm_message_id IS NOT NULL')
        cursor.execute('INSERT INTO ab_crm_whatsapp_profile SELECT * FROM ab_whatsapp_contact WHERE id IN (SELECT contact_id FROM ab_crm_whatsapp_history)')
        cursor.execute('INSERT INTO ab_crm_whatsapp_template SELECT * FROM ab_whatsapp_template WHERE id IN (SELECT template_id FROM ab_crm_whatsapp_account_template_rel UNION SELECT whatsapp_template_id FROM ab_crm_message WHERE whatsapp_template_id IS NOT NULL)')
        for old, new in TABLES:
            cursor.execute(sql.SQL('SELECT setval(%s, COALESCE(MAX(id),1), COUNT(*)>0) FROM {}').format(sql.Identifier(new)), (new + '_id_seq',))
        for table, column in (('ab_crm_message', 'whatsapp_template_id'), ('ab_crm_whatsapp_account_template_rel', 'template_id')):
            cursor.execute('SELECT c.conname,pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey) WHERE c.contype=%s AND c.conrelid=%s::regclass AND a.attname=%s', ('f', table, column))
            constraints = cursor.fetchall()
            if len(constraints) != 1 or 'REFERENCES ab_whatsapp_template(id)' not in constraints[0][1]:
                raise ValueError('Unexpected WhatsApp template foreign key')
            name, definition = constraints[0]
            cursor.execute(sql.SQL('ALTER TABLE {} DROP CONSTRAINT {}').format(sql.Identifier(table), sql.Identifier(name)))
            cursor.execute(sql.SQL('ALTER TABLE {} ADD CONSTRAINT {} ').format(sql.Identifier(table), sql.Identifier(name)) + sql.SQL(definition.replace('REFERENCES ab_whatsapp_template(id)', 'REFERENCES ab_crm_whatsapp_template(id)')))
        if any(digest(cursor, old) != before[old] for old, new in TABLES):
            raise ValueError('Legacy WhatsApp records changed during migration')
        result = {new: digest(cursor, new) for old, new in TABLES}
        cursor.execute('INSERT INTO ir_config_parameter (key,value) VALUES (%s,%s)', (MARKER, '1'))
    connection.commit()
    return {'status': 'migrated', 'crm': result, 'legacy_unchanged': True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--database', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    connection = connect(args.config, args.database)
    try:
        print(json.dumps(migrate(connection, args.apply)))
    finally:
        connection.rollback()
        connection.close()


if __name__ == '__main__':
    main()
