from odoo import fields, models


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    kanaan_leave_category = fields.Selection(
        [
            ("annual", "Annual Leave"),
            ("sick", "Sick Leave"),
            ("compensatory", "Compensatory Leave"),
            ("unpaid", "Unpaid Leave"),
        ],
        string="Kanaan Policy Category",
        help="Maps this time off type to Kanaan Legal's leave rules (air ticket, supporting document, annual frequency, etc.).",
    )

    def _kanaan_get_category(self):
        """Return explicit policy category, falling back to name matching if not yet set."""
        self.ensure_one()
        if self.kanaan_leave_category:
            return self.kanaan_leave_category
        name = (self.name or "").lower()
        if "annual" in name:
            return "annual"
        if "sick" in name:
            return "sick"
        if "compensat" in name:
            return "compensatory"
        if "unpaid" in name:
            return "unpaid"
        return False
