from odoo.tools.sql import constraint_definition, drop_constraint


def migrate(cr, version):
    # 19.0.5.0.1 declared this constraint. Authorize by replica, not by a
    # globally unique disk or database identity; keep existing bindings.
    table = 'ab_replica_db'
    name = 'ab_replica_db_sales_origin_unique'
    if constraint_definition(cr, table, name):
        drop_constraint(cr, table, name)
