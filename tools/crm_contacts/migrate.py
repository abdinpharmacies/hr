import argparse
import configparser
import hashlib
import json
from pathlib import Path

import psycopg2
from psycopg2 import sql


OLD = 'ab_crm_customer'
NEW = 'ab_crm_contacts'
MARKER = 'ab_crm_core.contacts_migration'
MODEL_COLUMNS = (
    ('ir_model', 'model'), ('ir_model_fields', 'model'),
    ('ir_model_fields', 'relation'), ('ir_model_data', 'model'),
    ('ir_ui_view', 'model'), ('ir_act_window', 'res_model'),
    ('ir_filters', 'model_id'), ('ir_exports', 'resource'),
    ('ir_attachment', 'res_model'), ('mail_message', 'model'),
    ('mail_followers', 'res_model'), ('mail_activity', 'res_model'),
    ('ir_model_fields_selection', 'value'),
)


def connect(config_path, database):
    config = configparser.RawConfigParser()
    if not config.read(config_path) or config['options'].get('db_name') != database:
        raise ValueError('Configuration must name the exact target database')
    options = config['options']
    parameters = {name[3:]: options[name] for name in ('db_host', 'db_port', 'db_user', 'db_password')
                  if options.get(name) and options[name].lower() != 'false'}
    return psycopg2.connect(dbname=database, connect_timeout=5, **parameters)


def row_digest(cursor, table):
    cursor.execute(sql.SQL('SELECT row_to_json(t)::text FROM {} t ORDER BY id').format(sql.Identifier(table)))
    digest = hashlib.sha256()
    count = 0
    while rows := cursor.fetchmany(10000):
        for row, in rows:
            digest.update(row.encode())
            digest.update(b'\n')
            count += 1
    return {'count': count, 'sha256': digest.hexdigest()}


def inspect(cursor):
    cursor.execute("SELECT to_regclass(%s), to_regclass(%s)", (OLD, NEW))
    old_table, new_table = cursor.fetchone()
    cursor.execute('SELECT value FROM ir_config_parameter WHERE key=%s', (MARKER,))
    marker = cursor.fetchone()
    cursor.execute('SELECT id,model FROM ir_model WHERE model IN (%s,%s)', (OLD, NEW))
    models = dict((model, record_id) for record_id, model in cursor.fetchall())
    if marker == ('1',) and not old_table and new_table and set(models) == {NEW}:
        return {'status': 'already_migrated', 'model_id': models[NEW]}
    if not old_table or new_table or set(models) != {OLD} or marker:
        raise ValueError('Conflicting or unsupported contact migration state')
    cursor.execute("SELECT count(*) FROM ir_act_server WHERE code LIKE %s", ('%' + OLD + '%',))
    if cursor.fetchone()[0]:
        raise ValueError('Review server actions referencing the old contact model first')
    cursor.execute("SELECT count(*) FROM ir_model_fields WHERE ttype='many2many' AND (model=%s OR relation=%s)", (OLD, OLD))
    if cursor.fetchone()[0]:
        raise ValueError('Review many-to-many relation tables before renaming the model')
    cursor.execute("SELECT module,name,model,res_id FROM ir_model_data WHERE name=%s OR left(name,%s)=%s ORDER BY id",
                   ('model_' + OLD, len('field_' + OLD + '__'), 'field_' + OLD + '__'))
    aliases = []
    for module, name, model, record_id in cursor.fetchall():
        target = name.replace(OLD, NEW, 1)
        cursor.execute('SELECT model,res_id FROM ir_model_data WHERE module=%s AND name=%s', (module, target))
        existing = cursor.fetchone()
        if existing and existing != (model, record_id):
            raise ValueError('Conflicting contact model/field XML identifier')
        aliases.append((module, name, target, model, record_id))
    cursor.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public' AND data_type IN ('character varying','text')")
    columns = set(cursor.fetchall())
    cursor.execute("SELECT f.model,f.name FROM ir_model_fields f WHERE f.ttype='reference' AND f.store")
    references = [(model.replace('.', '_'), name) for model, name in cursor.fetchall()
                  if (model.replace('.', '_'), name) in columns]
    return {'status': 'ready', 'model_id': models[OLD], 'contacts': row_digest(cursor, OLD),
            'identities': row_digest(cursor, 'ab_crm_identity'),
            'aliases': aliases, 'reference_columns': references,
            'model_columns': [(table, column) for table, column in MODEL_COLUMNS if (table, column) in columns]}


def migrate(connection, apply=False):
    connection.set_session(readonly=not apply, isolation_level='SERIALIZABLE' if apply else 'REPEATABLE READ')
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL lock_timeout='5s'")
        cursor.execute("SET LOCAL statement_timeout='120s'")
        if apply:
            cursor.execute('SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()')
            if cursor.fetchone()[0]:
                raise ValueError('Stop all application and database sessions before applying')
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext('ab_crm_contacts_migration'))")
        report = inspect(cursor)
        if report['status'] == 'already_migrated' or not apply:
            connection.rollback()
            return report
        cursor.execute(sql.SQL('LOCK TABLE {},ab_crm_identity,ir_model,ir_model_fields,ir_model_data IN ACCESS EXCLUSIVE MODE').format(sql.Identifier(OLD)))
        report = inspect(cursor)
        cursor.execute(sql.SQL('ALTER TABLE {} RENAME TO {}').format(sql.Identifier(OLD), sql.Identifier(NEW)))
        cursor.execute("SELECT conname FROM pg_constraint WHERE conrelid=%s::regclass AND left(conname,%s)=%s", (NEW, len(OLD + '_'), OLD + '_'))
        for name, in cursor.fetchall():
            cursor.execute(sql.SQL('ALTER TABLE {} RENAME CONSTRAINT {} TO {}').format(
                sql.Identifier(NEW), sql.Identifier(name), sql.Identifier(NEW + name[len(OLD):])))
        cursor.execute('SELECT indexname FROM pg_indexes WHERE schemaname=current_schema() AND tablename=%s', (NEW,))
        for name, in cursor.fetchall():
            if name.startswith(OLD + '_'):
                cursor.execute(sql.SQL('ALTER INDEX {} RENAME TO {}').format(sql.Identifier(name), sql.Identifier(NEW + name[len(OLD):])))
        cursor.execute('SELECT to_regclass(%s)', (OLD + '_id_seq',))
        if cursor.fetchone()[0]:
            cursor.execute(sql.SQL('ALTER SEQUENCE {} RENAME TO {}').format(sql.Identifier(OLD + '_id_seq'), sql.Identifier(NEW + '_id_seq')))
        for table, column in report['model_columns']:
            cursor.execute(sql.SQL('UPDATE {} SET {}=%s WHERE {}=%s').format(
                sql.Identifier(table), sql.Identifier(column), sql.Identifier(column)), (NEW, OLD))
        cursor.execute('UPDATE ir_model_constraint SET name=%s || substring(name FROM %s) WHERE model=%s AND left(name,%s)=%s',
                       (NEW, len(OLD) + 1, report['model_id'], len(OLD + '_'), OLD + '_'))
        for module, old_name, new_name, model, record_id in report['aliases']:
            cursor.execute('UPDATE ir_model_data SET noupdate=true WHERE module=%s AND name=%s', (module, old_name))
            cursor.execute('INSERT INTO ir_model_data (module,name,model,res_id,noupdate) VALUES (%s,%s,%s,%s,true) ON CONFLICT (module,name) DO NOTHING',
                           (module, new_name, model, record_id))
        for table, column in report['reference_columns']:
            table = NEW if table == OLD else table
            cursor.execute(sql.SQL('UPDATE {} SET {}=%s || substring({} FROM %s) WHERE left({},%s)=%s').format(
                sql.Identifier(table), sql.Identifier(column), sql.Identifier(column), sql.Identifier(column)),
                (NEW, len(OLD) + 1, len(OLD + ','), OLD + ','))
        if row_digest(cursor, NEW) != report['contacts'] or row_digest(cursor, 'ab_crm_identity') != report['identities']:
            raise ValueError('Contact or identity records changed during migration')
        cursor.execute('INSERT INTO ir_config_parameter (key,value) VALUES (%s,%s)', (MARKER, '1'))
    connection.commit()
    return {'status': 'migrated', 'model_id': report['model_id'],
            'contacts': report['contacts'], 'identities': report['identities'], 'requires_coordinated_upgrade': True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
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
