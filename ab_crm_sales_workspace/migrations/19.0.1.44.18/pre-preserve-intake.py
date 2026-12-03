def migrate(cr, version):
    cr.execute(
        "UPDATE ir_model_fields SET store = false "
        "WHERE model = %s AND name = %s AND state = %s",
        ('ab_crm_branch', 'replica_id', 'base'),
    )
