from odoo import _, api, models
from odoo.exceptions import UserError


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    def _kanaan_can_edit_holidays(self):
        if self.env.su:
            return True
        user = self.env.user
        return (
            user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer")
            or user.has_group("kanaan_leave_attendance.group_kanaan_management")
        )

    @api.model
    def _get_view_cache_key(self, view_id=None, view_type="form", **options):
        key = super()._get_view_cache_key(view_id, view_type, **options)
        return key + (self._kanaan_can_edit_holidays(),)

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type in ("list", "form", "kanban", "calendar") and not self._kanaan_can_edit_holidays():
            arch.set("create", "0")
            arch.set("edit", "0")
            arch.set("delete", "0")
        return arch, view

    def _kanaan_check_holiday_rights(self, is_public_holiday):
        if is_public_holiday and not self._kanaan_can_edit_holidays():
            raise UserError(_("Only HR and Management can create, change or delete public holidays."))

    @api.model_create_multi
    def create(self, vals_list):
        # Public holiday = no specific employee (resource_id empty)
        self._kanaan_check_holiday_rights(any(not v.get("resource_id") for v in vals_list))
        return super().create(vals_list)

    def write(self, vals):
        self._kanaan_check_holiday_rights(any(not r.resource_id for r in self))
        return super().write(vals)

    def unlink(self):
        self._kanaan_check_holiday_rights(any(not r.resource_id for r in self))
        return super().unlink()