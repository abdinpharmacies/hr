/** @odoo-module **/

import relationalFields from 'web.relational_fields';

const FieldMany2One = relationalFields.FieldMany2One;
const FieldOne2Many = relationalFields.FieldOne2Many;


FieldMany2One.include({
    /**
     * Override keydown handler to use F1 for "Search More..."
     */
    _onKeydown: function (ev) {
        // F1
        if (ev.key === 'F6' || ev.which === 112 || ev.keyCode === 112) {
            ev.preventDefault();
            ev.stopPropagation();

            // في العادي Search More مش بيظهر لو مفيش records
            // لكن هنا بننده popup البحث مباشرة
            this._searchCreatePopup("search");
        } else {
            // باقي السلوك الافتراضي زي ما هو
            this._super.apply(this, arguments);
        }
    },
});
