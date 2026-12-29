#!/usr/bin/env python3
"""Build a one-way PostgreSQL 16+ reporting replica of an Odoo database.

Run from a workstation with Python 3.10+, OpenSSH, and non-interactive
administrative SSH to both hosts. The script runs psql as the postgres OS user
over each host's local socket (directly, via runuser, or via sudo -n).

  python3 scripts/odoo_logical_replication.py --profile demo
  python3 scripts/odoo_logical_replication.py --profile production
  python3 scripts/odoo_logical_replication.py --profile demo --apply <plan-id>
  python3 scripts/odoo_logical_replication.py --profile demo --status

Both profiles use vps-report-server: demo writes to demo-erp19, production
writes to erp19. Override hosts, database names, ports, and service or role
names using command-line options.

Review the preview's tables and omitted columns before applying. Use
--extra-table for verified public tables not discoverable through Odoo's
registry or PostgreSQL dependencies. In particular, check polymorphic
references and business links implemented only in code.

Before applying, set wal_level=logical and a bounded max_slot_wal_keep_size
on the publisher and allow enough WAL senders, slots, and subscriber workers
for the subscription and its initial copy. Provision a dedicated non-superuser
LOGIN REPLICATION role that can connect to the source database. Set up a
protected network route and a publisher pg_hba.conf entry scoped to that role
and database. Apply outside of Odoo schema upgrades. On
the subscriber, configure the matching libpq service and password file for
the postgres OS user. Use verified TLS or a trusted encrypted tunnel. Both
the setup command and PostgreSQL workers must be able to use that service.
Credentials are not arguments to this script.

Apply creates a fresh reporting database with tables for the published
columns and keys for logical apply. It does not restore Odoo, filestore
payloads, defaults, sequences, application triggers, or reporting indexes.
It grants only the publisher privileges needed for the copy. Grant reporter
access separately after initial sync and data checks. Rerun with the same
plan ID to resume an interrupted setup whose objects carry that plan ID.
The script does not adopt existing databases or change live publication
scope; review schema changes separately.
"""

import argparse
import csv
import hashlib
import json
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass


PROFILES = {
    "demo": ("vps-demo-erp19", "demo-erp19", "odoo_demo_reporting"),
    "production": ("vps-erp19", "erp19", "odoo_prod_reporting"),
}
SHARED_MODELS = (
    "res.users", "res.partner",
    "ab_costcenter", "ab_store", "ab_hr_employee", "ab_hr_department",
    "ab_hr_job", "ab_customer", "ab_customer_contact", "ab_customer_contact_way",
    "ab_doctor", "ab_contract", "ab_promo_program", "ab_employee_access",
    "ab_employee_access_sales_role", "ab_employee_access_sales_job_role_mapping",
    "ab_product", "ab_product_card", "ab_product_barcode", "ab_product_uom",
    "ab_product_uom_category", "ab_product_company", "ab_product_group",
    "ab_product_origin", "ab_product_tag", "ab_scientific_group",
    "ab_usage_causes", "ab_usage_manner", "ab_taxes", "ab_sales_cashier_account",
    "ab_replica_db", "ab_store_ip",
)
BUSINESS_MODULES = (
    r"^(ab_(accounting|inventory|stock|product|sales|purchase|transfer|supplier|archive|fixed_asset|custody)"
    r"|account|stock|sale|purchase|product|l10n|point_of_sale|analytic)(_|$)"
)
CREDENTIAL_TABLES = {"res_users_apikeys", "res_users_identitycheck", "auth_totp_device", "ir_config_parameter"}
SECRET_COLUMN = re.compile(
    r"(^|_)(password|passwd|pass|secret|token|api_?key|credential|private_key|pin|authorization)(_|$)"
)
OMIT_COLUMNS = {
    "res_users": {"totp_last_counter"},
    "ir_attachment": {"db_datas", "index_content", "url"},
    "ir_mail_server": {"smtp_user", "smtp_ssl_certificate"},
    "mail_message": {"body", "email_from", "reply_to"},
    "discuss_channel": {"uuid", "sfu_channel_uuid", "sfu_server_url"},
    "ab_sales_sync_request": {"payload_hash", "snapshot", "result"},
    "ab_transfer_report_event": {"payload_hash", "event", "result"},
}


def ident(value):
    return '"' + value.replace('"', '""') + '"'


def literal(value):
    return "E'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def table_name(name):
    return f"public.{ident(name)}"


def sql_list(values, quote=ident):
    return ", ".join(map(quote, values))


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Server:
    host: str
    port: int
    database: str

    def psql(self, sql, *, maintenance=False, connection=None, csv_output=False):
        database = "postgres" if maintenance else self.database
        args = ["psql", "-Xwqt", "-v", "ON_ERROR_STOP=1",
                "--csv" if csv_output else "-A",
                "-d", connection or f"host=/var/run/postgresql port={self.port} dbname={database}"]
        command = shlex.join(args)
        remote = (
            f'if [ "$(id -un)" = postgres ]; then exec {command}; '
            f'elif [ "$(id -u)" = 0 ]; then exec runuser -u postgres -- {command}; '
            f'else exec sudo -n -u postgres -- {command}; fi'
        )
        result = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", self.host, remote],
            input=sql, capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise ValueError(f"{self.host}:{database}: {result.stderr.strip() or 'psql failed'}")
        return result.stdout.strip()

    def query(self, sql, *, maintenance=False):
        return json.loads(self.psql(f"BEGIN READ ONLY;\n{sql}\nROLLBACK;\n", maintenance=maintenance))

    def settings(self):
        return self.query("""
            SELECT json_build_object(
                'id', (SELECT system_identifier::text FROM pg_control_system()),
                'major', current_setting('server_version_num')::int / 10000,
                'wal', current_setting('wal_level'),
                'wal_limit_mb', (SELECT setting::int FROM pg_settings WHERE name = 'max_slot_wal_keep_size'),
                'slots', current_setting('max_replication_slots')::int,
                'senders', current_setting('max_wal_senders')::int,
                'workers', current_setting('max_logical_replication_workers')::int,
                'copy_workers', current_setting('max_sync_workers_per_subscription')::int
            );
        """, maintenance=True)

    def database_state(self):
        return self.query(f"""
            SELECT COALESCE((
                SELECT json_build_object('marker', shobj_description(oid, 'pg_database'))
                FROM pg_database WHERE datname = {literal(self.database)}
            ), 'null'::json);
        """, maintenance=True)

    def locale(self):
        return self.query("""
            SELECT json_build_object(
                'encoding', pg_encoding_to_char(encoding), 'provider', datlocprovider,
                'collate', datcollate, 'ctype', datctype,
                'icu_locale', COALESCE(to_jsonb(d)->>'datlocale', to_jsonb(d)->>'daticulocale'),
                'icu_rules', to_jsonb(d)->>'daticurules'
            )
            FROM pg_database d WHERE datname = current_database();
        """)


def discover(source, extras):
    return source.query(f"""
        WITH RECURSIVE
        modules AS (
            SELECT name FROM ir_module_module
            WHERE state = 'installed' AND name ~ {literal(BUSINESS_MODULES)}
        ),
        models AS (
            SELECT DISTINCT m.id, m.model
            FROM ir_model m
            LEFT JOIN ir_model_data d ON d.model = 'ir.model' AND d.res_id = m.id
            WHERE NOT m.transient AND (
                m.model IN ({sql_list(SHARED_MODELS, literal)})
                OR d.module IN (SELECT name FROM modules)
            )
        ),
        relations AS (
            SELECT c.*, n.nspname
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p', 'v', 'm') AND n.nspname = 'public'
        ),
        extra(name) AS (
            SELECT unnest(ARRAY[{sql_list(extras, literal)}]::text[])
        ),
        model_relations AS (
            SELECT m.id, r.oid FROM models m JOIN relations r ON r.relname = replace(m.model, '.', '_')
        ),
        seeds AS (
            SELECT oid FROM model_relations
            UNION
            SELECT r.oid FROM relations r
            WHERE r.relname IN (SELECT name FROM extra)
            UNION
            SELECT r.oid FROM relations r
            JOIN ir_model_fields f ON f.ttype = 'many2many' AND f.relation_table = r.relname
            JOIN model_relations m ON m.id = f.model_id
            UNION
            SELECT r.oid FROM relations r
            JOIN ir_model_relation j ON j.name = r.relname
            JOIN model_relations m ON m.id = j.model
        ),
        edges AS (
            SELECT conrelid AS src, confrelid AS dst FROM pg_constraint WHERE contype = 'f'
            UNION
            SELECT r.oid, t.oid FROM ir_model_fields f
            JOIN relations r ON r.relname = replace(f.model, '.', '_')
            JOIN relations t ON t.relname = replace(f.relation, '.', '_')
            JOIN pg_attribute a ON a.attrelid = r.oid AND a.attname = f.name AND NOT a.attisdropped
            WHERE f.ttype = 'many2one' AND f.store
            UNION
            SELECT r.ev_class, d.refobjid
            FROM pg_rewrite r JOIN pg_depend d
                ON d.classid = 'pg_rewrite'::regclass AND d.objid = r.oid
            JOIN relations v ON v.oid = r.ev_class AND v.relkind IN ('v', 'm')
            WHERE d.refclassid = 'pg_class'::regclass
        ),
        scope(oid) AS (
            SELECT oid FROM seeds
            UNION
            SELECT e.dst FROM scope s JOIN edges e ON e.src = s.oid
        ),
        tables AS (
            SELECT c.*, EXISTS (SELECT FROM seeds s WHERE s.oid = c.oid) AS seed
            FROM scope s JOIN pg_class c ON c.oid = s.oid
            WHERE c.relkind IN ('r', 'p', 'f')
        ),
        definitions AS (
            SELECT t.relname AS name, n.nspname AS schema, t.relkind AS kind,
                t.relpersistence AS persistence, t.relispartition AS partition,
                t.relrowsecurity AS rls, t.relreplident AS identity, t.seed,
                pg_total_relation_size(t.oid) AS bytes,
                (
                    SELECT json_agg(json_build_object(
                        'name', a.attname, 'type', format_type(a.atttypid, a.atttypmod),
                        'builtin', p.typnamespace = 'pg_catalog'::regnamespace,
                        'default_collation', a.attcollation = p.typcollation,
                        'required', a.attnotnull, 'generated', a.attgenerated <> ''
                    ) ORDER BY a.attnum)
                    FROM pg_attribute a JOIN pg_type p ON p.oid = a.atttypid
                    WHERE a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped
                ) AS columns,
                (
                    SELECT array_agg(a.attname ORDER BY k.pos)
                    FROM pg_index i CROSS JOIN LATERAL unnest(i.indkey) WITH ORDINALITY k(num, pos)
                    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.num
                    WHERE i.indrelid = t.oid AND i.indisvalid AND k.pos <= i.indnkeyatts
                    AND ((t.relreplident = 'i' AND i.indisreplident)
                        OR (t.relreplident = 'd' AND i.indisprimary))
                ) AS key
            FROM tables t JOIN pg_namespace n ON n.oid = t.relnamespace
        )
        SELECT json_build_object(
            'tables', (SELECT json_agg(d ORDER BY d.schema, d.name) FROM definitions d),
            'missing_extras', ARRAY(SELECT name FROM extra EXCEPT SELECT relname FROM relations),
            'views', ARRAY(SELECT r.relname FROM scope s JOIN relations r ON r.oid = s.oid
                           WHERE r.relkind IN ('v', 'm') ORDER BY r.relname)
        );
    """)


def project(catalog):
    require(not catalog["missing_extras"], "Missing --extra-table entries: " + ", ".join(catalog["missing_extras"]))
    tables = []
    for table in catalog["tables"] or []:
        name = table["name"]
        require(table["schema"] == "public" and table["kind"] == "r" and not table["partition"]
                and table["persistence"] == "p", f"Unsupported dependency: {table['schema']}.{name}; "
                "expected an ordinary logged public table.")
        require(name not in CREDENTIAL_TABLES, f"Scope depends on credential table {name}; review the scope.")
        require(not table["rls"], f"{name} has row-level security; review publisher privileges and policy.")
        columns, omitted = [], []
        for column in table["columns"]:
            field = column["name"]
            if column["generated"] or SECRET_COLUMN.search(field) or field in OMIT_COLUMNS.get(name, ()):
                omitted.append(field)
                continue
            require(column["builtin"] and column["default_collation"],
                    f"{name}.{field} needs a custom type or collation on the subscriber.")
            columns.append(column)
        fields = {column["name"] for column in columns}
        key = table["key"] or []
        full = table["identity"] == "f"
        require(columns and ((key and set(key) <= fields) or (full and not omitted)),
                f"{name} has no usable replica identity in the published columns.")
        tables.append({"name": name, "columns": columns, "key": key, "full": full,
                       "omitted": omitted, "seed": table["seed"]})
    require({"res_users", "res_partner"} <= {table["name"] for table in tables}, "Missing Odoo user or partner tables.")
    return tables


def source_objects(source, name, role):
    return source.query(f"""
        SELECT json_build_object(
            'publication', (
                SELECT json_build_object('marker', obj_description(oid, 'pg_publication'))
                FROM pg_publication WHERE pubname = {literal(name)}
            ),
            'role_ready', EXISTS (
                SELECT FROM pg_roles WHERE rolname = {literal(role)}
                AND rolreplication AND rolcanlogin AND NOT rolsuper AND NOT rolbypassrls
                AND NOT rolcreaterole AND NOT rolcreatedb
                AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid)
            ),
            'used_slots', (SELECT count(*) FROM pg_replication_slots),
            'slot', (
                SELECT json_build_object('database', database, 'plugin', plugin,
                    'active', active, 'wal_status', wal_status,
                    'retained_wal', pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)))
                FROM pg_replication_slots WHERE slot_name = {literal(name)}
            )
        );
    """)


def subscription(target, name):
    return target.query(f"""
        SELECT COALESCE((
            SELECT json_build_object('marker', obj_description(s.oid, 'pg_subscription'),
                'enabled', s.subenabled,
                'tables', (SELECT json_object_agg(state, total) FROM (
                    SELECT srsubstate AS state, count(*) AS total
                    FROM pg_subscription_rel WHERE srsubid = s.oid GROUP BY 1
                ) counts),
                'latest_end_lsn', (SELECT latest_end_lsn FROM pg_stat_subscription
                                  WHERE subid = s.oid AND relid IS NULL AND leader_pid IS NULL),
                'apply_errors', stats.apply_error_count, 'copy_errors', stats.sync_error_count)
            FROM pg_subscription s LEFT JOIN pg_stat_subscription_stats stats ON stats.subid = s.oid
            WHERE s.subdbid = (SELECT oid FROM pg_database WHERE datname = current_database())
                AND s.subname = {literal(name)}
        ), 'null'::json);
    """)


def execute_transaction(server, sql, *, maintenance=False):
    server.psql(f"BEGIN;\nSET LOCAL lock_timeout = '5s';\n{sql}\nCOMMIT;\n", maintenance=maintenance)


def create_target(target, marker, locale):
    db = ident(target.database)
    options = [
        f"ENCODING {literal(locale['encoding'])}",
        f"LC_COLLATE {literal(locale['collate'])}",
        f"LC_CTYPE {literal(locale['ctype'])}",
    ]
    if locale["provider"] == "i":
        options.extend(["LOCALE_PROVIDER icu", f"ICU_LOCALE {literal(locale['icu_locale'])}"])
        if locale["icu_rules"]:
            options.append(f"ICU_RULES {literal(locale['icu_rules'])}")
    else:
        require(locale["provider"] == "c", "Publisher locale provider must be libc or ICU.")
        options.append("LOCALE_PROVIDER libc")
    target.psql(f"""
        CREATE DATABASE {db} WITH TEMPLATE template0 ALLOW_CONNECTIONS false {' '.join(options)};
        BEGIN;
        REVOKE ALL ON DATABASE {db} FROM PUBLIC;
        COMMENT ON DATABASE {db} IS {literal(marker)};
        ALTER DATABASE {db} ALLOW_CONNECTIONS true;
        COMMIT;
    """, maintenance=True)


def schema_marker(target):
    return target.query("""
        SELECT COALESCE(to_json(obj_description('public'::regnamespace, 'pg_namespace')), 'null'::json);
    """)


def create_tables(target, marker, tables):
    commands = ["REVOKE ALL ON SCHEMA public FROM PUBLIC;"]
    for table in tables:
        name = table_name(table["name"])
        columns = [
            f"{ident(c['name'])} {c['type']}" + (" NOT NULL" if c["required"] else "")
            for c in table["columns"]
        ]
        if table["key"]:
            columns.append(f"PRIMARY KEY ({sql_list(table['key'])})")
        commands.append(f"CREATE TABLE {name} ({', '.join(columns)});")
        if table["full"]:
            commands.append(f"ALTER TABLE {name} REPLICA IDENTITY FULL;")
    commands.append(f"COMMENT ON SCHEMA public IS {literal(marker)};")
    execute_transaction(target, "\n".join(commands))


def create_publication(source, name, role, marker, tables):
    publisher = ident(name)
    reader = ident(role)
    projections = [
        f"ONLY {table_name(table['name'])} ({sql_list(c['name'] for c in table['columns'])})"
        for table in tables
    ]
    grants = [
        f"GRANT SELECT ({sql_list(c['name'] for c in table['columns'])}) "
        f"ON TABLE {table_name(table['name'])} TO {reader};"
        for table in tables
    ]
    execute_transaction(source, "\n".join([
        f"GRANT CONNECT ON DATABASE {ident(source.database)} TO {reader};",
        f"GRANT USAGE ON SCHEMA public TO {reader};",
        *grants,
        f"CREATE PUBLICATION {publisher} FOR TABLE {', '.join(projections)};",
        f"COMMENT ON PUBLICATION {publisher} IS {literal(marker)};",
    ]))


def apply(source, target, args, tables, plan_id, publisher, subscriber, locale):
    require(args.apply == plan_id, "Plan ID does not match. Run the preview again and review the current scope.")
    name, role = args.name, args.replication_role
    marker = f"odoo_logical_replication.py plan {plan_id}"
    existing = target.database_state()
    require(existing is None or existing["marker"] == marker,
            f"{target.host}:{target.database} already exists without this plan's marker; choose a fresh database.")
    state = source_objects(source, name, role)
    publication, slot = state["publication"], state["slot"]
    require(publication is None or publication["marker"] == marker,
            f"Publication {name} already exists without this plan's marker.")
    sub = subscription(target, name) if existing else None
    require(sub is None or sub["marker"] == marker, f"Subscription {name} belongs to a different plan.")
    if slot:
        require(publication and sub and slot["database"] == source.database and slot["plugin"] == "pgoutput",
                f"Replication slot {name} already exists outside this setup.")
        require(slot["wal_status"] not in ("lost", "unreserved"),
                f"Replication slot {name} no longer safely retains WAL; inspect it before resuming.")
    if sub and sub["enabled"]:
        require(slot is not None, f"Enabled subscription {name} has no publisher slot.")
        print(f"Subscription {name} is already enabled. Use --status to check the initial copy.")
        return

    require(publisher["wal"] == "logical", "Publisher needs wal_level=logical and a PostgreSQL restart.")
    require(publisher["wal_limit_mb"] > 0, "Set a finite, positive publisher max_slot_wal_keep_size.")
    copy_processes = min(subscriber["copy_workers"], subscriber["workers"] - 1)
    require(copy_processes > 0 and publisher["senders"] > copy_processes,
            "Configure an apply worker, at least one copy worker, and enough publisher WAL senders.")
    require(publisher["slots"] - state["used_slots"] >= copy_processes + (0 if slot else 1),
            "Publisher has insufficient free replication slots for the initial copy.")
    require(state["role_ready"], f"Provision a dedicated LOGIN REPLICATION role named {role} on the publisher.")

    conninfo = f"service={args.service} dbname={source.database} user={role} connect_timeout=10"
    identity = target.psql("IDENTIFY_SYSTEM;\n", connection=conninfo + " replication=database", csv_output=True)
    rows = list(csv.reader(identity.splitlines()))
    require(len(rows) == 1 and len(rows[0]) == 4 and (rows[0][0], rows[0][3]) == (publisher["id"], source.database),
            f"Service {args.service} does not connect to the selected publisher cluster and database.")

    if existing is None:
        create_target(target, marker, locale)
    if existing is None or schema_marker(target) != marker:
        create_tables(target, marker, tables)
    if publication is None:
        create_publication(source, name, role, marker, tables)
    if sub is None:
        execute_transaction(target, f"""
            CREATE SUBSCRIPTION {ident(name)} CONNECTION {literal(conninfo)} PUBLICATION {ident(name)}
                WITH (enabled = false, create_slot = false, copy_data = true, slot_name = {literal(name)});
            COMMENT ON SUBSCRIPTION {ident(name)} IS {literal(marker)};
        """)
    if slot is None:
        source.psql(f"SELECT * FROM pg_create_logical_replication_slot({literal(name)}, 'pgoutput');\n")
    target.psql(f"ALTER SUBSCRIPTION {ident(name)} ENABLE;\n")
    print(f"Subscription {name} is enabled. Use --status to follow the initial copy.")


def prompt(label, default):
    return input(f"{label}, Enter to use default [{default}]: ").strip() or str(default)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=PROFILES, default="demo")
    parser.add_argument("--source-host")
    parser.add_argument("--source-db")
    parser.add_argument("--source-port", type=int)
    parser.add_argument("--target-host")
    parser.add_argument("--target-db")
    parser.add_argument("--target-port", type=int)
    parser.add_argument("--name", help="Publication, subscription, and slot name")
    parser.add_argument("--service", help="libpq service name on the target")
    parser.add_argument("--replication-role", help="Existing dedicated replication login on the source")
    parser.add_argument("--extra-table", action="append", default=[], metavar="PUBLIC_TABLE")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", metavar="PLAN_ID")
    action.add_argument("--status", action="store_true")
    args = parser.parse_args()
    interactive = len(sys.argv) == 1 and sys.stdin.isatty()
    if interactive:
        args.profile = prompt("Profile (demo or production)", args.profile)
        require(args.profile in PROFILES, "Choose demo or production.")
    host, database, name = PROFILES[args.profile]
    defaults = {
        "source_host": host, "source_db": "erp19", "source_port": 5432,
        "target_host": "vps-report-server", "target_db": database, "target_port": 5432,
        "name": name, "service": name, "replication_role": name,
    }
    for field, default in defaults.items():
        value = getattr(args, field)
        if value is None:
            value = prompt(field.replace("_", " ").capitalize(), default) if interactive else default
        if field.endswith("_port"):
            value = int(value)
            require(1 <= value <= 65535, f"Invalid {field}: {value}")
        else:
            pattern = r"[a-z_][a-z0-9_]{0,62}" if field == "name" else r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,254}"
            require(re.fullmatch(pattern, value) is not None, f"Invalid {field}: {value}")
            if field.endswith("_db") or field == "replication_role":
                require(len(value) <= 63, f"Invalid {field}: {value} exceeds 63 characters.")
        setattr(args, field, value)
    if interactive:
        args.extra_table = prompt("Extra public tables, space separated", "").split()
    return args


def main():
    args = arguments()
    source = Server(args.source_host, args.source_port, args.source_db)
    target = Server(args.target_host, args.target_port, args.target_db)
    print(f"Publisher {source.host}:{source.port}/{source.database} → "
          f"subscriber {target.host}:{target.port}/{target.database}", flush=True)
    if args.status:
        state = source_objects(source, args.name, args.replication_role)
        sub = subscription(target, args.name) if target.database_state() else None
        print(json.dumps({"subscription": sub, "slot": state["slot"]}, indent=2))
        if sub:
            print("Table states: i = initialize, d = copying, f = copy finished, s = synchronized, r = ready")
        return

    publisher, subscriber = source.settings(), target.settings()
    require(publisher["major"] >= 16 and publisher["major"] == subscriber["major"],
            "Use matching PostgreSQL major versions, 16 or newer.")
    require((publisher["id"], source.database) != (subscriber["id"], target.database),
            "The subscriber cannot be the same database as the publisher.")
    catalog = discover(source, args.extra_table)
    tables = project(catalog)
    locale = source.locale()
    definition = {
        "source": [publisher["id"], source.database], "target": [subscriber["id"], target.database],
        "name": args.name, "role": args.replication_role, "service": args.service, "tables": tables, "locale": locale,
    }
    plan_id = hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()
    if args.apply:
        apply(source, target, args, tables, plan_id, publisher, subscriber, locale)
        return

    for table in tables:
        category = "selected" if table["seed"] else "dependency"
        omitted = f"; omits {', '.join(table['omitted'])}" if table["omitted"] else ""
        print(f"public.{table['name']} ({category}{omitted})")
    if catalog["views"]:
        print("Views examined for dependencies; their definitions are not copied: " + ", ".join(catalog["views"]))
    size_gib = sum(table["bytes"] for table in catalog["tables"]) / 1024**3
    print(f"{len(tables)} table(s), {size_gib:.2f} GiB on the publisher including source indexes.")
    print(f"Publisher wal_level={publisher['wal']}; target exists: {'yes' if target.database_state() else 'no'}.")
    print(f"Publication, subscription, and slot: {args.name}; libpq service: {args.service}")
    print(f"Plan ID: {plan_id}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError) as error:
        sys.exit(str(error))
