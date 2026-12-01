"""Unify purchase and stock UoMs without reposting stock. Run before the registry upgrade.

check is read-only. apply requires --write, the database UUID, and stopped Odoo workers.
verify compares every captured movement and document line against the pre-upgrade state.
The private, database-local evidence is retained across retries.
"""
import argparse
from contextlib import closing

from psycopg2 import sql
from psycopg2.extras import execute_values

from migrate19_purchase_inventory import connect


SCHEMA = 'm19_uom_evidence'
MAP = """
WITH pairs AS (SELECT DISTINCT product_id,uom_id FROM ab_product_source),
boxes AS (SELECT category_id, min(factor) AS factor FROM ab_product_uom
          WHERE active AND name='BOX' GROUP BY category_id HAVING count(*)=1)
SELECT pair.product_id,pair.uom_id AS old_id,box.factor AS box_factor,
       sm.unit_no AS physical_per_box,md.unit_no AS medium_per_box,old.unit_no,
       old.unit_size,typ.name AS old_name,
       CASE WHEN cardinality(matches.ids)=1 THEN matches.ids[1]
            WHEN cardinality(matches.named)=1 THEN matches.named[1] END AS unit_id
FROM pairs pair LEFT JOIN ab_product p ON p.id=pair.product_id
LEFT JOIN ab_uom old ON old.id=pair.uom_id LEFT JOIN ab_uom_type typ ON typ.id=old.type_id
LEFT JOIN ab_uom sm ON sm.id=p.unit_s_id LEFT JOIN ab_uom md ON md.id=p.unit_m_id
LEFT JOIN boxes box ON box.category_id=p.uom_category_id
LEFT JOIN LATERAL (
    SELECT array_agg(u.id) AS ids, array_agg(u.id) FILTER (WHERE lower(u.name)=lower(typ.name)) AS named
    FROM ab_product_uom u WHERE u.active AND u.category_id=p.uom_category_id AND
        u.factor*old.unit_no=box.factor AND (old.unit_no<>1 OR u.name='BOX')
) matches ON TRUE
"""

# Partition the evidence by primary key so that verify can identify a changed range.
TABLES = {
    'ab_inventory': 'id,store_id,source_id,qty,status,model_ref,res_id,header_ref,header_id,native_reference_qty,native_source_unit_id',
    'ab_product_source': 'id,product_id,qty,bonus,exp_date,price,purchase_price,extra_discount_percentage',
    'ab_product': 'id,code,uom_id,uom_pur_id,uom_category_id,default_price,default_cost',
    'ab_product_uom': 'id,name,category_id,active,factor,rounding,uom_type',
    'ab_purchase_header': 'id,store_id,supplier_id,doc_date,status,net_invoice,net_tax,je_header_id',
    'ab_purchase_line': 'id,header_id,source_id',
    'ab_purchase_notice_line': 'id,header_id,source_id,qty,bonus',
    'ab_store_native_package': 'id,store_id,product_id,large_unit_id,reference_id,large_factor,small_per_box',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def evidence(cur, table, columns):
    cur.execute(sql.SQL("""SELECT id/4096, count(*), md5(string_agg(row({})::text,chr(10) ORDER BY id))
                           FROM {} GROUP BY 1 ORDER BY 1""").format(
        sql.SQL(',').join(map(sql.Identifier, columns.split(','))), sql.Identifier(table)))
    return cur.fetchall()


def build_map(cur):
    cur.execute('CREATE TEMP TABLE unit_map ON COMMIT DROP AS ' + MAP)
    cur.execute('CREATE UNIQUE INDEX ON unit_map(product_id,old_id)')
    cur.execute("""SELECT product_id,old_id FROM unit_map WHERE unit_id IS NULL OR physical_per_box IS NULL
        OR physical_per_box<=0 OR medium_per_box IS NULL OR medium_per_box<=0 OR unit_no IS DISTINCT FROM
        CASE unit_size WHEN 'large' THEN 1 WHEN 'medium' THEN medium_per_box WHEN 'small' THEN physical_per_box END
        LIMIT 10""")
    bad = cur.fetchall()
    require(not bad, f'Unknown or conflicting historical unit for product/unit pairs {bad}.')
    cur.execute("""SELECT s.id FROM ab_product_source s JOIN unit_map m
        ON m.product_id=s.product_id AND m.old_id=s.uom_id
        WHERE s.purchase_uom_id IS NOT NULL AND s.purchase_uom_id<>m.unit_id LIMIT 10""")
    bad = cur.fetchall()
    require(not bad, f'Recorded purchase unit disagrees for sources {bad}.')
    cur.execute('SELECT count(*) FROM ab_product_source')
    print('Mapped sources:', cur.fetchone()[0], flush=True)


def apply(cur):
    cur.execute('CREATE SCHEMA m19_uom_evidence')
    cur.execute('CREATE TABLE m19_uom_evidence.unit_map AS TABLE unit_map')
    cur.execute('CREATE TABLE m19_uom_evidence.units AS TABLE ab_uom')
    cur.execute('CREATE TABLE m19_uom_evidence.types AS TABLE ab_uom_type')
    cur.execute('CREATE TABLE m19_uom_evidence.products AS SELECT id,unit_l_id,unit_m_id,unit_s_id FROM ab_product')
    cur.execute('CREATE TABLE m19_uom_evidence.sources AS SELECT id,product_id,uom_id,purchase_uom_id FROM ab_product_source')
    cur.execute('ALTER TABLE m19_uom_evidence.sources ADD PRIMARY KEY(id)')
    cur.execute('CREATE TABLE m19_uom_evidence.hashes(tbl text, bucket integer, records integer, digest text, PRIMARY KEY(tbl,bucket))')
    for table, columns in TABLES.items():
        rows = evidence(cur, table, columns)
        execute_values(cur, 'INSERT INTO m19_uom_evidence.hashes VALUES %s',
                       [(table, *row) for row in rows])
    cur.execute("""SELECT conrelid::regclass::text,conname FROM pg_constraint
                   WHERE confrelid='ab_uom'::regclass""")
    for table, constraint in cur.fetchall():
        require(table in ('ab_product', 'ab_product_source'), f'Unexpected legacy relation on {table}.')
        cur.execute(sql.SQL('ALTER TABLE {} DROP CONSTRAINT {}').format(sql.Identifier(table),sql.Identifier(constraint)))
    # Old model fields are becoming computed. Preserve original values in the archive above.
    for field in ('unit_l_id', 'unit_m_id', 'unit_s_id'):
        cur.execute(sql.SQL('ALTER TABLE ab_product ALTER COLUMN {} DROP NOT NULL').format(sql.Identifier(field)))
        cur.execute(sql.SQL('ALTER TABLE ab_product RENAME COLUMN {} TO {}').format(
            sql.Identifier(field),sql.Identifier('archived_' + field)))
    cur.execute("""ALTER TABLE ab_product_source ADD COLUMN basis_box_factor numeric,
        ADD COLUMN basis_unit_factor numeric, ADD COLUMN basis_physical_per_box numeric,
        ADD COLUMN basis_medium_per_box numeric, ADD COLUMN recorded_unit_name varchar""")
    cur.execute("""UPDATE ab_product_source s SET uom_id=m.unit_id, purchase_uom_id=m.unit_id,
        basis_box_factor=m.box_factor, basis_unit_factor=u.factor, basis_physical_per_box=m.physical_per_box,
        basis_medium_per_box=m.medium_per_box, recorded_unit_name=CASE WHEN s.purchase_uom_id IS NOT NULL
        THEN u.name ELSE concat(m.unit_no,' ',m.old_name) END
        FROM unit_map m JOIN ab_product_uom u ON u.id=m.unit_id
        WHERE s.product_id=m.product_id AND s.uom_id=m.old_id""")
    print('Captured conversion for', cur.rowcount, 'sources', flush=True)
    cur.execute("""ALTER TABLE ab_product_source ADD CONSTRAINT ab_product_source_uom_id_fkey
                   FOREIGN KEY (uom_id) REFERENCES ab_product_uom(id) ON DELETE RESTRICT""")


def verify(cur):
    for table, columns in TABLES.items():
        cur.execute('SELECT bucket,records,digest FROM m19_uom_evidence.hashes WHERE tbl=%s ORDER BY bucket',(table,))
        expected = dict((b,(n,h)) for b,n,h in cur.fetchall())
        actual = dict((b,(n,h)) for b,n,h in evidence(cur, table, columns))
        differences = [b for b in expected.keys() | actual.keys() if expected.get(b)!=actual.get(b)]
        require(not differences, f'{table}: changed record ranges (id / 4096) {sorted(differences)[:20]}')
        print(table, sum(n for n,_ in actual.values()), 'verified', flush=True)
    cur.execute("""SELECT s.id FROM m19_uom_evidence.sources old JOIN m19_uom_evidence.unit_map m
            ON m.product_id=old.product_id AND m.old_id=old.uom_id
        LEFT JOIN ab_product_source s ON s.id=old.id LEFT JOIN ab_product_uom u ON u.id=m.unit_id
        WHERE ROW(s.product_id,s.uom_id,s.purchase_uom_id,s.basis_box_factor,s.basis_unit_factor,
                  s.basis_physical_per_box,s.basis_medium_per_box) IS DISTINCT FROM
              ROW(old.product_id,m.unit_id,m.unit_id,m.box_factor,u.factor,m.physical_per_box,m.medium_per_box)
        OR s.basis_unit_factor*m.unit_no<>m.box_factor LIMIT 10""")
    bad = cur.fetchall()
    require(not bad, f'Conversion mismatch for source IDs {bad}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['check','apply','verify'])
    parser.add_argument('--config', required=True)
    parser.add_argument('--database', required=True)
    parser.add_argument('--uuid')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    with closing(connect(args)) as db:
        writing = args.phase == 'apply' and args.write
        # Even check needs temporary tables; no changes can commit unless --write is explicit.
        db.set_session(readonly=False, isolation_level='READ COMMITTED' if writing else 'REPEATABLE READ')
        with db.cursor() as cur:
            if writing:
                cur.execute("SET LOCAL lock_timeout='8s'")
                cur.execute("SELECT pg_advisory_xact_lock(hashtext('migrate19 product units'))")
            cur.execute("SELECT value FROM ir_config_parameter WHERE key='database.uuid'")
            uuid = cur.fetchone()[0]
            require(not writing or uuid == args.uuid, 'Database UUID mismatch.')
            cur.execute('SELECT to_regnamespace(%s)', (SCHEMA,))
            done = bool(cur.fetchone()[0])
            if done:
                # New business posted after reopening is valid. A replay never recaptures or rewrites it.
                cur.execute("SELECT to_regclass('m19_uom_evidence.hashes') IS NOT NULL AND EXISTS "
                            "(SELECT 1 FROM pg_constraint WHERE conrelid='ab_product_source'::regclass "
                            "AND confrelid='ab_product_uom'::regclass AND conname='ab_product_source_uom_id_fkey')")
                require(cur.fetchone()[0], 'Incomplete cutover evidence or missing product-unit relation.')
                if args.phase == 'verify':
                    verify(cur)
                print('Unit cutover already applied; no changes made.')
            else:
                require(args.phase != 'verify', 'No cutover evidence available.')
                if writing:
                    tables = [*TABLES, 'ab_uom', 'ab_uom_type']
                    cur.execute(sql.SQL('LOCK TABLE {} IN ACCESS EXCLUSIVE MODE').format(
                        sql.SQL(', ').join(map(sql.Identifier, sorted(tables)))))
                build_map(cur)
                if writing:
                    apply(cur)
                    verify(cur)
                    db.commit()
                else:
                    print('Preview only; database UUID:', uuid)


if __name__ == '__main__':
    main()
