from psycopg2.errors import UniqueViolation

from odoo import fields, models
from odoo.exceptions import ConcurrencyError


class SalesStockRevision(models.Model):
    _name = 'ab_sales_stock_revision'
    _description = 'Sales Stock Revision'
    _rec_name = 'store_id'

    store_id = fields.Many2one('ab_store', required=True, ondelete='cascade', readonly=True)
    revision = fields.Integer(required=True, readonly=True)

    _store_unique = models.Constraint('UNIQUE(store_id)')


class StoreStockRevision(models.Model):
    _inherit = 'ab_store'

    def _advance_sales_stock_revision(self):
        self.ensure_one()
        # Keep the shared store mutex for existing workflows, without blocking
        # foreign-key references to the store or changing the store's row version.
        self.lock_for_update(allow_referencing=True)
        revisions = self.env['ab_sales_stock_revision'].sudo()
        revision = revisions.search(fields.Domain('store_id', '=', self.id), limit=1)
        if revision:
            # Under REPEATABLE READ this rejects a stale snapshot before any
            # operation validates stock or settlement against it.
            revision.lock_for_update(allow_referencing=True)
            revision.revision += 1
            return
        try:
            with self.env.cr.savepoint():
                revisions.create({
                    'store_id': self.id,
                    'revision': self.sudo().sales_stock_revision + 1,
                })
        except UniqueViolation as error:
            if error.diag.constraint_name != 'ab_sales_stock_revision_store_unique':
                raise
            # This transaction's snapshot predates the winning insert. Retrying
            # a savepoint cannot see it; ask Odoo to retry the whole transaction.
            raise ConcurrencyError() from error
