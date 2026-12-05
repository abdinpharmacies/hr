#!/usr/bin/env python3
"""Interactive physical PostgreSQL table transfer over a local Unix socket."""
import hashlib
import json
import os
import pwd
import sys
import tempfile
from contextlib import closing, contextmanager
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values


SCRIPT = Path(__file__).resolve()
CACHE = SCRIPT.with_name(".odoo_table_migrate.cache.json")
FORMAT = "postgres-table-transfer/1"
I, Q = sql.Identifier, sql.SQL


def need(ok, message):
    if not ok:
        raise ValueError(message)


def ask(label, default=""):
    return input(label + (f" [{default}]" if default else "") + ": ").strip() or default


@contextmanager
def atomic(path):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent, delete=False) as f:
        try:
            yield f
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def settings():
    mode = ask("Mode (pull/push)")
    need(mode in ("pull", "push"), "Choose pull or push.")
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    old = cache.get(mode, {})
    user = ask("PostgreSQL peer user", old.get("user", "odoo19"))
    db = ask("Database", old.get("db", ""))
    names = ask("PostgreSQL tables (space-separated)", old.get("tables", old.get("models", ""))).split()
    path = Path(ask("JSON file", old.get("json", "master_tables.json"))).expanduser().resolve()
    need(path.suffix.lower() == ".json" and path != CACHE, "Choose a distinct JSON export file.")
    need(names and len(set(names)) == len(names) and db, "Enter a database and distinct table names.")
    need(pwd.getpwuid(os.geteuid()).pw_name == user, f"Run as Linux user {user} for peer authentication.")
    cache[mode] = dict(user=user, db=db, tables=" ".join(names), json=str(path))
    with atomic(CACHE) as f:
        json.dump(cache, f, indent=2)
    return mode, user, db, names, path


def table(name):
    return I("public", name)


def columns(c, name):
    c.execute("""SELECT a.attname,a.attgenerated,a.attnotnull AND NOT a.atthasdef AND a.attidentity=''
                 FROM pg_catalog.pg_class t JOIN pg_catalog.pg_namespace n ON n.oid=t.relnamespace
                 JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid
                 WHERE n.nspname='public' AND t.relname=%s AND t.relkind IN ('r','p')
                   AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum""", (name,))
    rows = c.fetchall()
    need(rows, f"No physical table public.{name} with columns.")
    return {col: (generated, required) for col, generated, required in rows}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def pull(conn, c, db, names, path):
    fields = {n: list(columns(c, n)) for n in names}
    if path.exists():
        need(ask(f"Replace {path}? Type REPLACE") == "REPLACE", "Cancelled.")
    with atomic(path) as f:
        first = True
        line = '{"manifest":' + encode(dict(format=FORMAT, database=db, tables=fields)) + ',"rows":[\n'
        digest = hashlib.sha256(line.encode())
        f.write(line)
        for name, cols in fields.items():
            count = 0
            with conn.cursor(name="transfer_rows") as rows:
                rows.execute(Q("SELECT {} FROM {}").format(
                    Q(",").join(Q("{}::text").format(I(col)) for col in cols), table(name)))
                for values in rows:
                    line = ("" if first else ",") + encode([name, dict(zip(cols, values))]) + "\n"
                    f.write(line)
                    digest.update(line.encode())
                    first = False
                    count += 1
            print(f"{name}: {count} rows")
        f.write('],"sha256":' + encode(digest.hexdigest()) + '}\n')
    print(f"Exported to {path}")


def empty(c, names):
    occupied = []
    for name in names:
        c.execute(Q("SELECT EXISTS(SELECT FROM {} LIMIT 1)").format(table(name)))
        if c.fetchone()[0]:
            occupied.append(name)
    need(not occupied, "Destination contains data: " + ", ".join(occupied) + ". Rerun against empty tables.")


def import_order(c, names):
    deps = {n: set() for n in names}
    c.execute("""SELECT src.relname,dst.relname,f.condeferrable FROM pg_constraint f
                 JOIN pg_class src ON src.oid=f.conrelid JOIN pg_class dst ON dst.oid=f.confrelid
                 WHERE f.contype='f' AND src.relnamespace='public'::regnamespace
                   AND dst.relnamespace='public'::regnamespace AND src.relname=ANY(%s) AND dst.relname=ANY(%s)""",
              (names, names))
    for src, dst, deferrable in c.fetchall():
        if src != dst and not deferrable:
            deps[src].add(dst)
    try:
        return list(TopologicalSorter(deps).static_order())
    except CycleError as exc:
        raise ValueError("Non-deferrable foreign-key cycle: " + " → ".join(exc.args[1])) from None


def stage(c, f, digest, fields, shared, stages):
    for name, cols in shared.items():
        c.execute(Q("CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT {} FROM {} WITH NO DATA").format(
            I(stages[name]), Q(",").join(map(I, cols)), table(name)))
    current, batch, first = None, [], True

    def flush():
        if batch:
            execute_values(c, Q("INSERT INTO {} VALUES %s").format(I(stages[current])), batch)
            batch.clear()

    for line in f:
        if line.startswith('],"sha256":'):
            need(json.loads("{" + line[2:]) == {"sha256": digest.hexdigest()} and not f.read(1),
                 "Export checksum mismatch or trailing data.")
            flush()
            return
        digest.update(line.encode())
        need(first or line.startswith(","), "Malformed row separator.")
        name, row = json.loads(line if first else line[1:])
        first = False
        need(name in fields and row.keys() == set(fields[name]), "Unexpected table or columns in export.")
        if current != name or len(batch) == 500:
            flush()
            current = name
        batch.append(tuple(row[col] for col in shared[name]))
    raise ValueError("Incomplete export.")


def advance_sequences(c, name, cols):
    for col in cols:
        c.execute("""SELECT n.nspname,s.relname,p.seqincrement FROM pg_class s
                     JOIN pg_namespace n ON n.oid=s.relnamespace JOIN pg_sequence p ON p.seqrelid=s.oid
                     WHERE s.oid=pg_get_serial_sequence(%s,%s)::regclass""",
                  (table(name).as_string(c), col))
        seq = c.fetchone()
        if not seq:
            continue
        schema, seqname, step = seq
        sequence = I(schema, seqname)
        c.execute(Q("SELECT last_value,is_called FROM {}").format(sequence))
        last, called = c.fetchone()
        c.execute(Q("SELECT {}({}) FROM {}").format(Q("max" if step > 0 else "min"), I(col), table(name)))
        bound = c.fetchone()[0]
        upcoming = last + (step if called else 0)
        if bound is not None and (bound - upcoming) * step >= 0:
            c.execute(Q("ALTER SEQUENCE {} RESTART WITH %s").format(sequence), (bound + step,))


def push(c, db, names, path):
    with path.open(encoding="utf8") as f:
        line = f.readline()
        need(line.endswith(',"rows":[\n'), "Expected a PostgreSQL transfer export; run pull again.")
        header = json.loads(line + "]}")["manifest"]
        need(header["format"] == FORMAT, "Old export format. Run pull with this version first.")
        fields = header["tables"]
        need(set(names) == fields.keys(), "Select the same physical tables as the export.")
        dest = {n: columns(c, n) for n in names}
        empty(c, names)
        shared = {}
        for n, cols in fields.items():
            skipped = [col for col in cols if col not in dest[n]]
            if skipped:
                print(f"{n}: skipping source-only columns: {', '.join(skipped)}")
            missing = [col for col, (generated, required) in dest[n].items()
                       if col not in cols and required and not generated]
            need(not missing, f"{n}: required destination columns without defaults: {', '.join(missing)}.")
            shared[n] = [col for col in cols if col in dest[n] and not dest[n][col][0]]
            need(shared[n], f"{n}: no shared writable columns.")
        print(f"{header['database']} → {db}: " + ", ".join(names))
        action = ask("Action (validate/push)", "validate")
        need(action in ("validate", "push"), "Choose validate or push.")
        if action == "push":
            need(ask(f"With destination workers stopped, type PUSH {db}") == f"PUSH {db}", "Cancelled.")
            c.execute(Q("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE NOWAIT").format(Q(",").join(map(table, sorted(names)))))
            empty(c, names)
        stages = {n: f"transfer_stage_{i}" for i, n in enumerate(names)}
        stage(c, f, hashlib.sha256(line.encode()), fields, shared, stages)
        order = import_order(c, names)
        if action == "validate":
            return "File, column conversions, import order and emptiness validated; destination unchanged."
        c.execute("SET CONSTRAINTS ALL DEFERRED")
        for name in order:
            writable = shared[name]
            cols = Q(",").join(map(I, writable))
            c.execute(Q("INSERT INTO {} ({}) OVERRIDING SYSTEM VALUE SELECT {} FROM {}").format(
                table(name), cols, cols, I(stages[name])))
            advance_sequences(c, name, writable)
        c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        return "Import committed."


def main():
    mode, user, db, names, path = settings()
    host = os.environ.get("PGHOST") or "/var/run/postgresql"
    need(host.startswith("/") and "," not in host and not os.getenv("PGHOSTADDR") and not os.getenv("PGSERVICE"),
         "Use a local Unix socket for peer authentication.")
    with closing(psycopg2.connect(dbname=db, user=user, host=host, connect_timeout=5)) as conn:
        conn.set_client_encoding("UTF8")
        conn.set_session(isolation_level="REPEATABLE READ" if mode == "pull" else "READ COMMITTED", readonly=mode == "pull")
        with conn, conn.cursor() as c:
            c.execute("SET LOCAL search_path TO pg_catalog, public")
            c.execute("SET LOCAL DateStyle TO 'ISO, YMD'")
            c.execute("SET LOCAL IntervalStyle TO 'iso_8601'")
            c.execute("SET LOCAL extra_float_digits TO 3")
            c.execute("SET LOCAL row_security TO off")
            c.execute("SET LOCAL lock_timeout TO '5s'")
            if mode == "pull":
                pull(conn, c, db, names, path)
            else:
                result = push(c, db, names, path)
        if mode == "push":
            print(result)


if __name__ == "__main__":
    try:
        main()
    except psycopg2.Error as exc:
        sys.exit(f"PostgreSQL error {exc.pgcode or type(exc).__name__}: {exc.diag.message_primary or 'connection failed'}")
    except (ValueError, OSError, EOFError, KeyError, TypeError, KeyboardInterrupt) as exc:
        sys.exit(str(exc) or "Cancelled.")
