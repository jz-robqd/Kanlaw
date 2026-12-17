from lxml import etree

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    kanaan_coverage_role = fields.Selection(
        [
            ("legal_consultant", "Legal Consultant"),
            ("corporate_legal_consultant", "Corporate Legal Consultant"),
            ("legal_researcher", "Legal Researcher"),
            ("accounts", "Accounts"),
            ("driver", "Driver"),
            ("pro", "PRO"),
            ("other", "Other / Support"),
        ],
        string="Office Coverage Role",
        help="Used to enforce minimum office coverage when employees apply for leave.",
    )
    kanaan_air_ticket_entitled = fields.Boolean(
        string="Air Ticket Entitled",
        default=True,
        help="Whether this employee is eligible to request an annual air ticket with annual leave.",
    )
    kanaan_biostar_user_id = fields.Char(
        string="BioStar User ID",
        copy=False,
        index=True,
        help="Employee identifier in BioStar 2 for attendance synchronization.",
    )
    kanaan_biostar_locked = fields.Boolean(compute="_compute_kanaan_biostar_locked")

    @api.depends("kanaan_biostar_user_id")
    def _compute_kanaan_biostar_locked(self):
        for emp in self:
            emp.kanaan_biostar_locked = bool(emp._origin.kanaan_biostar_user_id)

    @api.constrains("kanaan_biostar_user_id")
    def _check_kanaan_biostar_unique(self):
        for emp in self:
            if not emp.kanaan_biostar_user_id:
                continue
            dup = self.with_context(active_test=False).search([
                ("id", "!=", emp.id),
                ("kanaan_biostar_user_id", "=", emp.kanaan_biostar_user_id.strip()),
            ], limit=1)
            if dup:
                raise ValidationError(_(
                    "BioStar User ID %(code)s is already used by %(name)s.",
                    code=emp.kanaan_biostar_user_id, name=dup.name,
                ))

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        # Strip leftover/upgraded view field 'version_revision' if not present on hr.employee
        if "version_revision" not in self._fields:
            for node in arch.xpath("//field[@name='version_revision']"):
                parent = node.getparent()
                if parent is not None:
                    parent.remove(node)

        if view_type == "form" and not arch.xpath("//field[@name='kanaan_coverage_role']"):
            anchor = arch.xpath("//field[@name='leave_manager_id']")
            if anchor:
                nodes = [
                    etree.Element("field", name="kanaan_coverage_role", groups="hr_holidays.group_hr_holidays_user"),
                    etree.Element("field", name="kanaan_air_ticket_entitled", groups="hr_holidays.group_hr_holidays_user"),
                    etree.Element("field", name="kanaan_biostar_locked", invisible="1"),
                    etree.Element("field", name="kanaan_biostar_user_id", groups="hr.group_hr_user",
                                  readonly="kanaan_biostar_locked"),
                ]
                for node in reversed(nodes):
                    anchor[0].addnext(node)
        return arch, view

   ## bio start id map with same employee id
    @api.model_create_multi
    def create(self, vals_list):
        employees = super().create(vals_list)
        for emp in employees:
            if not emp.kanaan_biostar_user_id:
                emp.kanaan_biostar_user_id = emp.barcode or str(emp.id)
        return employees

    def write(self, vals):
        if "barcode" in vals and "kanaan_biostar_user_id" not in vals:
            for emp in self:
                if not emp.kanaan_biostar_user_id:
                    super(type(self), emp).write({"kanaan_biostar_user_id": vals["barcode"]})
        return super().write(vals)

    @api.onchange("barcode")
    def _onchange_kanaan_barcode_biostar(self):
        if self.barcode and not self.kanaan_biostar_user_id:
            self.kanaan_biostar_user_id = self.barcode