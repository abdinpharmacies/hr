from odoo import api, fields, models


class ReplicaUserAccessSubmit(models.TransientModel):
    _name = 'ab_user_replica_access_submit'
    _description = 'Submit Branch Password'

    issuance_id = fields.Many2one('ab_user_replica_access', required=True, ondelete='cascade')
    password = fields.Char(string='Initial Branch Password', compute='_compute_password', inverse='_inverse_password')
    password_ciphertext = fields.Char(readonly=True, groups='base.group_system')

    def _compute_password(self):
        self.password = False

    def _inverse_password(self):
        # The form's password lives only in memory; create/write handle encryption.
        pass

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        issuer = self.env['ab_user_replica_access']
        prepared = []
        for vals in vals_list:
            password = vals.get('password')
            prepared.append({
                'issuance_id': vals.get('issuance_id') or self.env.context.get('default_issuance_id'),
                'password_ciphertext': issuer._encrypt_password(password) if password else False,
            })
        return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        if vals.get('password'):
            return super().write({
                'password_ciphertext': self.env['ab_user_replica_access']._encrypt_password(vals['password']),
            })
        return True

    def action_submit(self):
        self.ensure_one()
        self.check_access('write')
        self.issuance_id._submit(self.password_ciphertext)
        self.unlink()
        return {'type': 'ir.actions.act_window_close'}
