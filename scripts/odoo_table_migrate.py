#!/usr/bin/env python3
"""Interactive, offline Odoo 19 master-table migration. See odoo_table_migrate.md."""
import hashlib
import json
import os
import pwd
import re
import sys
import tempfile
from collections import Counter
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values


SCRIPT = Path(__file__).resolve()
CACHE = SCRIPT.with_name(".odoo_table_migrate.cache.json")
# Reviewed model -> (owning module, table, owned relation tables).
MODELS = {
    "ab_replica_db": ("ab_store", "ab_replica_db", {"ab_replica_db_store_rel"}),
    "ab_employee_access": ("ab_employee_access", "ab_employee_access", {"ab_sales_hr_profile_store_rel"}),
}
# A business key is usable only when unique on BOTH sides. Otherwise require a shared XML ID.
KEYS = {"res_users": "login", "ab_hr_employee": "accid", "ab_costcenter": "code", "ab_store": "code"}
MODEL_NAMES = {"res_users": "res.users", "res_company": "res.company"}
FORMAT = "odoo19-master-tables/1"
BATCH = 500
I = sql.Identifier
Q = sql.SQL


class Stop(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Stop(message)


def query(cur, statement, params=()):
    cur.execute(statement, params)
    return cur.fetchall()


def scalar(cur, statement, params=()):
    rows = query(cur, statement, params)
    require(len(rows) == 1, "Expected one database metadata or reference record.")
    return rows[0][0]


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@contextmanager
def atomic_file(path):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix="." + path.name + ".", delete=False) as out:
        try:
            yield out
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def ask(label, default=""):
    return input(f"{label}" + (f" [{default}]" if default else "") + ": ").strip() or default


def settings():
    mode = ask("Mode (pull/push)").lower()
    require(mode in ("pull", "push"), "Choose pull or push.")
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    old = cache.get(mode, {})
    user = ask("PostgreSQL peer user", old.get("user", "odoo19"))
    db = ask("Database", old.get("db", ""))
    names = ask("Models (space-separated)", old.get("models", " ".join(MODELS))).split()
    path = Path(ask("JSON file", old.get("json", "master_tables.json"))).expanduser().resolve()
    require(path not in (SCRIPT, CACHE) and path.suffix.lower() == ".json", "Choose a distinct .json file.")
    require(names and len(set(names)) == len(names) and set(names) <= MODELS.keys(),
            "Supported models: " + " ".join(MODELS))
    require(db and user, "Database and peer user are required.")
    cache[mode] = dict(user=user, db=db, models=" ".join(names), json=str(path))
    with atomic_file(CACHE) as out:
        json.dump(cache, out, indent=2)
    require(pwd.getpwuid(os.geteuid()).pw_name == user,
            f"Run this script as Linux user {user} for peer authentication.")
    return mode, user, db, sorted(names), path


def inspect(cur, models):
    version = scalar(cur, "SELECT latest_version FROM ir_module_module WHERE name='base' AND state='installed'")
    require(version.startswith("19.0."), "Expected an Odoo 19 database.")
    tables = {}
    for model in models:
        module, main, expected_links = MODELS[model]
        require(scalar(cur, """SELECT EXISTS(SELECT FROM ir_module_module WHERE name=%s AND state='installed')
                         AND EXISTS(SELECT FROM ir_model WHERE model=%s)""", (module, model)), f"Install {module} first.")
        fields = query(cur, """SELECT name,ttype,relation,relation_table,column1,column2,company_dependent
                               FROM ir_model_fields WHERE model=%s AND store ORDER BY name""", (model,))
        require(fields, f"No stored fields for {model}.")
        relations = {}
        foreign = {}
        for name, kind, target, link, left, right, dependent in fields:
            require(not dependent and kind not in ("reference", "many2one_reference", "one2many", "binary"),
                    f"Unsupported dependent or externally stored field: {model}.{name}")
            if kind == "many2many":
                require(link in expected_links and left != right, f"Unreviewed relation: {model}.{name}")
                relations[link] = {left: main, right: target.replace(".", "_")}
            elif kind == "many2one":
                foreign[name] = target.replace(".", "_")
        require(relations.keys() == expected_links, f"Relation metadata differs for {model}.")
        for table, refs in [(main, foreign), *relations.items()]:
            cols = query(cur, """SELECT attname,format_type(atttypid,atttypmod),attnotnull,attgenerated,attidentity
                                  FROM pg_attribute WHERE attrelid=to_regclass(%s) AND attnum>0 AND NOT attisdropped
                                  ORDER BY attname""", ("public." + table,))
            require(cols and all(not gen and not identity and re.fullmatch(
                r"integer|bigint|boolean|text|character varying(?:\(\d+\))?|date|timestamp without time zone|"
                r"double precision|real|numeric(?:\(\d+,\d+\))?|jsonb", typ)
                for _, typ, _, gen, identity in cols), f"Unsupported or missing columns in {table}.")
            fks = query(cur, """SELECT a.attname,p.relname,n.nspname,b.attname,cardinality(c.conkey)
                FROM pg_constraint c JOIN pg_class p ON p.oid=c.confrelid
                JOIN pg_namespace n ON n.oid=p.relnamespace
                JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
                JOIN pg_attribute b ON b.attrelid=p.oid AND b.attnum=c.confkey[1]
                WHERE c.conrelid=to_regclass(%s) AND c.contype='f'""", ("public." + table,))
            require(all(ns == "public" and key == "id" and width == 1 for _, _, ns, key, width in fks)
                    and {col: dest for col, dest, *_ in fks} == refs, f"Foreign keys differ from Odoo metadata: {table}")
            require(table == main or {r[0] for r in cols} == refs.keys(), f"Unsupported link columns: {table}")
            if table == main:
                require({r[0] for r in cols} == {f[0] for f in fields if f[1] != "many2many"},
                        f"Stored Odoo fields and database columns differ: {table}. Review the schema first.")
            require(not scalar(cur, "SELECT EXISTS(SELECT FROM pg_trigger WHERE tgrelid=to_regclass(%s) AND NOT tgisinternal)",
                               ("public." + table,)), f"Review custom triggers on {table} first.")
            tables[table] = dict(columns={name: [typ, nn] for name, typ, nn, _, _ in cols}, refs=refs, model=model)
    return version, tables


def model_name(table):
    return MODEL_NAMES.get(table, table)


def xml_ids(cur, model, pk):
    return query(cur, "SELECT module,name,noupdate FROM ir_model_data WHERE model=%s AND res_id=%s ORDER BY module,name",
                 (model, pk))


def identity(cur, table, pk):
    ids = xml_ids(cur, model_name(table), pk)
    if ids:
        return ["xmlid", list(ids[0][:2])]
    key = KEYS.get(table)
    if key:
        value = scalar(cur, Q("SELECT {} FROM {} WHERE id=%s").format(I(key), I(table)), (pk,))
        if value and scalar(cur, Q("SELECT count(*) FROM {} WHERE {}=%s").format(I(table), I(key)), (value,)) == 1:
            return [key, value]
    raise Stop(f"No unique business key or XML ID for {table} source ID {pk}. Assign a shared XML ID and rerun.")


def resolve(cur, table, key, value):
    if key == "xmlid":
        ids = query(cur, Q("""SELECT t.id FROM {} t JOIN ir_model_data d ON d.res_id=t.id
                               WHERE d.model=%s AND d.module=%s AND d.name=%s""").format(I(table)),
                    (model_name(table), *json.loads(value)))
    else:
        require(key == KEYS.get(table), f"Unexpected reference key for {table}.")
        ids = query(cur, Q("SELECT id FROM {} WHERE {}=%s LIMIT 2").format(I(table), I(key)), (json.loads(value),))
    require(len(ids) == 1, f"Missing or ambiguous {table}.{key} reference.")
    return ids[0][0]


def counts(cur, tables):
    return {t: scalar(cur, Q("SELECT count(*) FROM {}").format(I(t))) for t in tables}


def preview(tables, sizes):
    for table, spec in tables.items():
        print(f"  {table}: {sizes[table]} rows; references: {', '.join(sorted(set(spec['refs'].values()))) or 'none'}")


def pull(conn, cur, db, models, path):
    version, tables = inspect(cur, models)
    sizes = counts(cur, tables)
    preview(tables, sizes)
    require(not scalar(cur, "SELECT EXISTS(SELECT FROM ir_attachment WHERE res_model=ANY(%s))", (models,)),
            "Selected records have attachments; a separate attachment migration is required.")
    for model in models:
        children = query(cur, """SELECT name,relation,relation_field FROM ir_model_fields
                                 WHERE model=%s AND ttype='one2many'""", (model,))
        require(not children, f"Review dependent child fields before exporting {model}: {[r[0] for r in children]}")
    if path.exists():
        require(ask(f"Replace {path}? Type REPLACE") == "REPLACE", "Cancelled.")
    header = dict(format=FORMAT, database=db, version=version, models=models, tables=tables, counts=sizes)
    lookup = lru_cache(maxsize=8192)(lambda t, pk: identity(cur, t, pk))
    with atomic_file(path) as out:
        header_line = '{"manifest":' + encode(header) + ',"rows":[\n'
        out.write(header_line)
        digest = hashlib.sha256(header_line.encode())
        first = True
        for table, spec in tables.items():
            cols = list(spec["columns"])
            with conn.cursor(name="migration_rows") as rows:
                rows.itersize = BATCH
                identifiers = (Q("""(SELECT json_agg(json_build_array(d.module,d.name,d.noupdate)
                                   ORDER BY d.module,d.name) FROM ir_model_data d
                                   WHERE d.model=%s AND d.res_id=r.id)""") if "id" in cols else Q("NULL"))
                rows.execute(Q("SELECT {}, {} FROM {} r ORDER BY r.{}").format(
                    Q(",").join(Q("r.{}::text").format(I(c)) for c in cols), identifiers, I(table),
                    I("id" if "id" in cols else cols[0])), (spec["model"],) if "id" in cols else ())
                for values in rows:
                    row = dict(zip(cols, values[:-1]))
                    refs = {c: lookup(t, row[c]) for c, t in spec["refs"].items() if t not in tables and row[c] is not None}
                    ids = values[-1] or []
                    line = ("" if first else ",") + encode([table, row, refs, ids]) + "\n"
                    out.write(line)
                    digest.update(line.encode())
                    first = False
        out.write('],"sha256":' + encode(digest.hexdigest()) + '}\n')
    print(f"Exported {sum(sizes.values())} rows to {path}.")


def check_empty(cur, tables):
    occupied = [t for t in tables if scalar(cur, Q("SELECT EXISTS(SELECT FROM {} LIMIT 1)").format(I(t)))]
    require(not occupied, "Destination contains data: " + ", ".join(occupied) + ". Rerun against empty target tables.")


def seq_restart(cur, name, highest, apply):
    state = query(cur, Q("SELECT last_value,is_called FROM {}").format(I(name)))[0]
    if highest is not None and highest >= state[0] + int(state[1]):
        if apply:
            cur.execute(Q("ALTER SEQUENCE {} RESTART WITH %s").format(I(name)), (highest + 1,))


def sequences(cur, models, apply):
    for model in models:
        seq = scalar(cur, """SELECT c.relname FROM pg_class c WHERE c.oid=pg_get_serial_sequence(%s,'id')::regclass""",
                     ("public." + model,))
        highest = scalar(cur, Q("SELECT max(id) FROM {}").format(I("stage_" + model)))
        seq_restart(cur, seq, highest, apply)
    if "ab_replica_db" in models:
        configs = query(cur, """SELECT id,implementation,number_increment,coalesce(use_date_range,false) FROM ir_sequence
                                WHERE code='ab_replica_db.db_serial' AND active""")
        require(len(configs) == 1 and configs[0][1:] == ("standard", 1, False),
                "Expected one standard replica serial sequence without date ranges.")
        highest = scalar(cur, "SELECT max(db_serial) FROM stage_ab_replica_db")
        seq_restart(cur, f"ir_sequence_{configs[0][0]:03d}", highest, apply)


def stage(cur, stream, digest, tables, sizes):
    lookup = lru_cache(maxsize=8192)(lambda t, k, v: resolve(cur, t, k, v))
    seen = Counter()
    pending = {t: [] for t in tables}
    ids = []

    def flush(table):
        if pending[table]:
            execute_values(cur, Q("INSERT INTO {} ({}) VALUES %s").format(
                I("stage_" + table), Q(",").join(map(I, tables[table]["columns"]))), pending[table])
            pending[table].clear()
        if ids:
            execute_values(cur, "INSERT INTO stage_xmlids VALUES %s", ids)
            ids.clear()

    cur.execute("""CREATE TEMP TABLE stage_xmlids(module text NOT NULL,name text NOT NULL,model text,
                   res_id integer,noupdate boolean,PRIMARY KEY(module,name)) ON COMMIT DROP""")
    for table in tables:
        cur.execute(Q("CREATE TEMP TABLE {} (LIKE {} INCLUDING CONSTRAINTS INCLUDING INDEXES) ON COMMIT DROP")
                    .format(I("stage_" + table), I(table)))
    first = True
    for line in stream:
        if line.startswith('],"sha256":'):
            require(json.loads("{" + line[2:]) == {"sha256": digest.hexdigest()} and not stream.read(1),
                    "Invalid export checksum or trailing data.")
            break
        digest.update(line.encode())
        require(first or line.startswith(","), "Malformed JSON row separator.")
        table, row, refs, xmlids = json.loads(line if first else line[1:])
        first = False
        require(table in tables, "Unexpected table.")
        spec = tables[table]
        require(row.keys() == spec["columns"].keys() and all(v is None or isinstance(v, str) for v in row.values()),
                f"Invalid columns in {table}.")
        external = {c for c, t in spec["refs"].items() if t not in tables and row[c] is not None}
        require(external == refs.keys(), f"Missing or unexpected references in {table}.")
        for c in external:
            k, v = refs[c]
            try:
                row[c] = lookup(spec["refs"][c], k, encode(v))
            except Stop as exc:
                raise Stop(f"{table}.{c} (source reference ID {row[c]}): {exc}") from None
        for module, name, noupdate in xmlids:
            require(table in MODELS and isinstance(noupdate, bool), "Invalid record XML ID.")
            ids.append((module, name, spec["model"], int(row["id"]), noupdate))
        pending[table].append(tuple(row[c] for c in spec["columns"]))
        seen[table] += 1
        require(seen[table] <= sizes[table], f"Too many rows in {table}.")
        if len(pending[table]) >= BATCH:
            flush(table)
    else:
        raise Stop("Truncated export.")
    for table in tables:
        flush(table)
        require(seen[table] == sizes[table], f"Row count mismatch: {table}.")
    for table, spec in tables.items():
        for col, dest in spec["refs"].items():
            if dest in tables:
                require(not scalar(cur, Q("""SELECT EXISTS(SELECT FROM {} s LEFT JOIN {} d ON d.id=s.{}
                            WHERE s.{} IS NOT NULL AND d.id IS NULL)""").format(
                                I("stage_" + table), I("stage_" + dest), I(col), I(col))),
                        f"Broken internal reference: {table}.{col}")
    require(not scalar(cur, """SELECT EXISTS(SELECT FROM stage_xmlids s JOIN ir_model_data d USING(module,name))"""),
            "An exported XML ID already exists at the destination.")


def push(cur, db, models, path):
    with path.open(encoding="utf-8") as stream:
        line = stream.readline()
        require(line.endswith(',"rows":[\n'), "Not a supported migration JSON file.")
        header = json.loads(line + "]}")["manifest"]
        require(header["format"] == FORMAT and header["models"] == models,
                "Select the same models as the export, or pull a new subset.")
        version, tables = inspect(cur, models)
        require(header["version"] == version and header["tables"] == tables, "Odoo version or table schema mismatch.")
        sizes = header["counts"]
        require(sizes.keys() == tables.keys() and all(type(v) is int and v >= 0 for v in sizes.values()),
                "Invalid table counts.")
        print(f"Source: {header['database']} → destination: {db}")
        preview(tables, sizes)
        check_empty(cur, tables)
        action = ask("Action (validate/push)", "validate")
        require(action in ("validate", "push"), "Choose validate or push.")
        if action == "push":
            require(ask(f"With destination Odoo and workers stopped, type PUSH {db}") == f"PUSH {db}", "Cancelled.")
            cur.execute(Q("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE NOWAIT").format(Q(",").join(map(I, sorted(tables)))))
            check_empty(cur, tables)
        require(not scalar(cur, "SELECT EXISTS(SELECT FROM ir_model_data WHERE model=ANY(%s))", (models,)),
                "Destination contains existing XML IDs for the selected models.")
        require(not scalar(cur, "SELECT EXISTS(SELECT FROM ir_attachment WHERE res_model=ANY(%s))", (models,)),
                "Destination contains attachments for the selected models.")
        stage(cur, stream, hashlib.sha256(line.encode()), tables, sizes)
        sequences(cur, models, action == "push")
        if action == "push":
            for t in sorted(tables, key=lambda t: t not in MODELS):
                columns = Q(",").join(map(I, tables[t]["columns"]))
                cur.execute(Q("INSERT INTO {} ({}) SELECT {} FROM {}").format(I(t), columns, columns, I("stage_" + t)))
                require(cur.rowcount == sizes[t], f"Inserted count mismatch for {t}.")
            cur.execute("""INSERT INTO ir_model_data(module,name,model,res_id,noupdate)
                           SELECT module,name,model,res_id,noupdate FROM stage_xmlids""")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        return action


def main():
    mode, user, db, models, path = settings()
    host = os.environ.get("PGHOST") or "/var/run/postgresql"
    require(host.startswith("/") and "," not in host, "Use a local PostgreSQL socket directory.")
    require(not os.environ.get("PGHOSTADDR") and not os.environ.get("PGSERVICE"),
            "Unset PGHOSTADDR and PGSERVICE to connect directly to the local socket.")
    # make_dsn quotes the database name as a value, never an extra connection option.
    dsn = psycopg2.extensions.make_dsn(dbname=db, user=user, host=host, password="",
                                       application_name="odoo_table_migrate", connect_timeout=5)
    with closing(psycopg2.connect(dsn)) as conn:
        conn.set_session(isolation_level="REPEATABLE READ" if mode == "pull" else "READ COMMITTED",
                         readonly=mode == "pull")
        with conn, conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO pg_catalog, public")
            cur.execute("SET LOCAL DateStyle TO 'ISO, YMD'")
            cur.execute("SET LOCAL extra_float_digits TO 3")
            cur.execute("SET LOCAL row_security TO off")
            cur.execute("SET LOCAL lock_timeout TO '5s'")
            if mode == "pull":
                pull(conn, cur, db, models, path)
            else:
                action = push(cur, db, models, path)
        if mode == "push":
            print("Import committed." if action == "push" else "Validation passed; destination records unchanged.")


if __name__ == "__main__":
    try:
        main()
    except psycopg2.Error as exc:
        # PostgreSQL DETAIL or CONTEXT can contain complete records, including PINs.
        sys.exit(f"Database operation failed ({exc.pgcode or type(exc).__name__}; "
                 f"constraint: {exc.diag.constraint_name or 'n/a'}). Check connection, schema and access; rerun.")
    except (Stop, OSError, EOFError, KeyboardInterrupt) as exc:
        sys.exit(str(exc) or "Cancelled.")
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        sys.exit(f"Invalid file, metadata or input ({type(exc).__name__}); rerun.")
