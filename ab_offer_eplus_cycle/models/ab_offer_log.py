from odoo import api, fields, models


class OfferLog(models.Model):
    _name = 'ab_offer_log'
    _description = 'ab_offer_log'

    store_id = fields.Many2one('ab_store')
    msg = fields.Char()

# select li.product_id,re.branch_id , max(li.start_date)
# from ab_offer_line li join ab_offer_replication re on re.header_id = li.header_id
# group by li.product_id,re.branch_id
# order by product_id
