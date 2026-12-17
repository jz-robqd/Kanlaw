from datetime import timedelta, time, datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class HrLeave(models.Model):
    _inherit = "hr.leave"

    # Section 4: Leave Form Fields
    kanaan_away_address = fields.Char(
        string="Address While Absent",
        tracking=True,
        help="Residential/travel address where the employee can be reached during leave.",
    )
    kanaan_away_phone = fields.Char(
        string="Phone While Absent",
        tracking=True,
        help="Contact phone number where the employee can be reached during leave.",
    )
    kanaan_handover_employee_id = fields.Many2one(
        "hr.employee",
        string="Who Takes Over the Work",
        tracking=True,
        domain="[('id', '!=', employee_id)]",
        help="Colleague nominated to handle matters during the employee's absence.",
    )

    kanaan_handover_state = fields.Selection(
        [
            ("pending", "Pending Acceptance"),
            ("accepted", "Accepted"),
            ("rejected", "Rejected"),
            ("reassigned", "Reassigned by HR"),
        ],
        string="Handover Status",
        default="pending",
        tracking=True,
        copy=False,
    )
    kanaan_reassign_employee_id = fields.Many2one(
        "hr.employee",
        string="Reassign To",
        copy=False,
        help="HR picks the new person who will take over the matters.",
    )
    kanaan_can_reassign = fields.Boolean(compute="_compute_kanaan_permissions")

    kanaan_handover_note = fields.Text(
        string="Handover Notes",
        tracking=True,
    )
    kanaan_air_ticket_required = fields.Boolean(
        string="Air Ticket Required",
        default=False,
        tracking=True,
        help="Available only for Annual Leave, selectable once per calendar year.",
    )
    kanaan_air_ticket_confirmed = fields.Boolean(
        string="Air Ticket Confirmed (Accounts)",
        default=False,
        tracking=True,
        copy=False,
    )
    kanaan_actual_return_date = fields.Date(
        string="Actual Return Date",
        tracking=True,
        copy=False,
        help="Recorded by HR to reflect the employee's true return date to the office.",
    )
    kanaan_hr_verified = fields.Boolean(
        string="Medical Certificate Verified (HR)",
        default=False,
        tracking=True,
        copy=False,
    )
    kanaan_withdraw_requested = fields.Boolean(
        string="Withdrawal Requested",
        default=False,
        tracking=True,
        copy=False,
    )
    kanaan_withdraw_reason = fields.Char(
        string="Withdrawal Reason",
        tracking=True,
        copy=False,
    )

    # Multi-level Approval Stage (HR -> Accounts [if air ticket] -> Management/Halim)
    kanaan_approval_stage = fields.Selection(
        [
            ("hr_pending", "Pending HR Approval"),
            ("accounts_pending", "Pending Accounts (Air Ticket)"),
            ("management_pending", "Pending Management Approval"),
            ("approved", "Approved"),
            ("refused", "Refused"),
            ("cancelled", "Withdrawn / Cancelled"),
        ],
        string="Approval Stage",
        default="hr_pending",
        tracking=True,
        copy=False,
    )

    # Conditional UI & Permission Flags
    kanaan_leave_category = fields.Selection(
        [
            ("annual", "Annual Leave"),
            ("sick", "Sick Leave"),
            ("compensatory", "Compensatory Leave"),
            ("unpaid", "Unpaid Leave"),
        ],
        compute="_compute_kanaan_flags",
    )
    kanaan_is_annual = fields.Boolean(compute="_compute_kanaan_flags")
    kanaan_is_sick_over_two = fields.Boolean(compute="_compute_kanaan_flags")
    kanaan_handover_required = fields.Boolean(compute="_compute_kanaan_flags")

    kanaan_can_hr_approve = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_can_accounts_approve = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_can_management_approve = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_can_request_withdraw = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_can_approve_withdraw = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_can_act_handover = fields.Boolean(compute="_compute_kanaan_permissions")
    kanaan_is_hr_user = fields.Boolean(compute="_compute_kanaan_permissions")

    kanaan_overlap_warning = fields.Text(
        string="Coverage & Overlap Status",
        compute="_compute_kanaan_overlap_warning",
    )

    @api.depends("holiday_status_id", "request_date_from", "request_date_to", "number_of_days")
    def _compute_kanaan_flags(self):
        for leave in self:
            category = leave.holiday_status_id._kanaan_get_category() if leave.holiday_status_id else False
            leave.kanaan_leave_category = category
            leave.kanaan_is_annual = category == "annual"
            consecutive_days = 0
            if leave.request_date_from and leave.request_date_to:
                consecutive_days = (leave.request_date_to - leave.request_date_from).days + 1
            else:
                consecutive_days = leave.number_of_days or 0
            is_sick_over_two = category == "sick" and consecutive_days > 2
            leave.kanaan_is_sick_over_two = is_sick_over_two
            leave.kanaan_handover_required = bool(category == "annual" or is_sick_over_two)

    @api.depends_context("uid")
    @api.depends("kanaan_approval_stage", "kanaan_withdraw_requested", "employee_id", "kanaan_handover_employee_id", "kanaan_handover_state", "state")
    def _compute_kanaan_permissions(self):
        user = self.env.user
        is_hr = user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer")
        is_accounts = user.has_group("kanaan_leave_attendance.group_kanaan_accounts")
        is_mgmt = user.has_group("kanaan_leave_attendance.group_kanaan_management")
        for leave in self:
            is_owner = leave.employee_id.user_id == user
            is_nominee = leave.kanaan_handover_employee_id.user_id == user
            leave.kanaan_is_hr_user = is_hr
            leave.kanaan_can_hr_approve = is_hr and leave.kanaan_approval_stage == "hr_pending" and leave.state == "confirm"
            leave.kanaan_can_accounts_approve = is_accounts and leave.kanaan_approval_stage == "accounts_pending" and leave.state == "validate1"
            leave.kanaan_can_management_approve = is_mgmt and leave.kanaan_approval_stage == "management_pending" and leave.state in ("confirm", "validate1")
            leave.kanaan_can_request_withdraw = (
                is_owner
                and leave.state in ("confirm", "validate1", "validate")
                and not leave.kanaan_withdraw_requested
            )
            leave.kanaan_can_approve_withdraw = (
                is_hr
                and leave.kanaan_withdraw_requested
                and leave.state not in ("refuse", "cancel")
            )
            leave.kanaan_can_act_handover = (
                is_nominee
                and leave.kanaan_handover_state == "pending"
                and leave.state in ("confirm", "validate1")
            )
            # NEW: show the Reassign button to HR / Management after a rejection
            leave.kanaan_can_reassign = (
                (is_hr or is_mgmt)
                and leave.kanaan_handover_state == "rejected"
                and leave.state not in ("refuse", "cancel")
            )

    def _kanaan_get_overlap_and_coverage_issues(self, include_general_overlap=True, approved_only=False):
        """Return overlap warnings and/or minimum-coverage violations.
        approved_only=True: count only leaves already approved by HR or fully approved."""
        self.ensure_one()
        if not self.request_date_from or not self.request_date_to or not self.employee_id:
            return []

        issues = []
        domain = [
            ("id", "!=", self.id),
            ("request_date_from", "<=", self.request_date_to),
            ("request_date_to", ">=", self.request_date_from),
        ]
        if approved_only:
            domain.append(("state", "in", ["validate1", "validate"]))
        else:
            domain.append(("state", "not in", ["refuse", "cancel"]))
        overlapping_leaves = self.env["hr.leave"].sudo().search(domain)
        if include_general_overlap and overlapping_leaves:
            names = ", ".join(overlapping_leaves.mapped("employee_id.name"))
            issues.append(_("Leave overlap detected with: %s.", names))

        # Minimum office coverage check by role
        Employee = self.env["hr.employee"].sudo()
        role = self.employee_id.kanaan_coverage_role
        if role:
            absent_emp_ids = set(overlapping_leaves.mapped("employee_id.id")) | {self.employee_id.id}
            if role == "legal_consultant":
                total = Employee.search_count([("kanaan_coverage_role", "=", "legal_consultant"), ("active", "=", True)])
                absent = Employee.search_count([("kanaan_coverage_role", "=", "legal_consultant"), ("id", "in", list(absent_emp_ids))])
                if total - absent < 2:
                    issues.append(_("Minimum coverage breach: at least 2 Legal Consultants must remain in the office."))
            elif role == "corporate_legal_consultant":
                total = Employee.search_count([("kanaan_coverage_role", "=", "corporate_legal_consultant"), ("active", "=", True)])
                absent = Employee.search_count([("kanaan_coverage_role", "=", "corporate_legal_consultant"), ("id", "in", list(absent_emp_ids))])
                if total - absent < 1:
                    issues.append(_("Minimum coverage breach: at least 1 Corporate Legal Consultant must remain in the office."))
            elif role == "accounts":
                total = Employee.search_count([("kanaan_coverage_role", "=", "accounts"), ("active", "=", True)])
                absent = Employee.search_count([("kanaan_coverage_role", "=", "accounts"), ("id", "in", list(absent_emp_ids))])
                if total - absent < 1:
                    issues.append(_("Minimum coverage breach: at least 1 person in Accounts must remain in the office."))
            elif role in ("driver", "pro"):
                total = Employee.search_count([("kanaan_coverage_role", "in", ["driver", "pro"]), ("active", "=", True)])
                absent = Employee.search_count([("kanaan_coverage_role", "in", ["driver", "pro"]), ("id", "in", list(absent_emp_ids))])
                if total - absent < 1:
                    issues.append(_("Minimum coverage breach: either the Driver or the PRO must remain in the office."))

        return issues

    @api.depends("employee_id", "request_date_from", "request_date_to", "state")
    def _compute_kanaan_overlap_warning(self):
        for leave in self:
            if leave.state in ("refuse", "cancel"):
                leave.kanaan_overlap_warning = False
                continue
            issues = leave._kanaan_get_overlap_and_coverage_issues()
            leave.kanaan_overlap_warning = "\n".join(issues) if issues else False

    @api.onchange("holiday_status_id")
    def _onchange_kanaan_holiday_status_id(self):
        if self.holiday_status_id and self.holiday_status_id._kanaan_get_category() != "annual":
            self.kanaan_air_ticket_required = False

    # Section 5 & 9 Constraints
    @api.constrains("employee_id", "holiday_status_id", "request_date_from", "state")
    def _check_kanaan_annual_once_per_year(self):
        for leave in self:
            if leave.state in ("refuse", "cancel") or not leave.request_date_from or not leave.employee_id:
                continue
            if leave.holiday_status_id._kanaan_get_category() != "annual":
                continue
            year_start = leave.request_date_from.replace(month=1, day=1)
            year_end = leave.request_date_from.replace(month=12, day=31)
            existing = self.env["hr.leave"].sudo().search([
                ("id", "!=", leave.id),
                ("employee_id", "=", leave.employee_id.id),
                ("state", "not in", ["refuse", "cancel"]),
                ("request_date_from", ">=", year_start),
                ("request_date_from", "<=", year_end),
            ]).filtered(lambda l: l.holiday_status_id._kanaan_get_category() == "annual")
            if existing:
                raise ValidationError(
                    _("Annual leave can be applied for only once per calendar year. %s already has an annual leave in %s.")
                    % (leave.employee_id.name, leave.request_date_from.year)
                )

    @api.constrains("employee_id", "kanaan_air_ticket_required", "request_date_from", "state")
    def _check_kanaan_air_ticket_rules(self):
        for leave in self:
            if not leave.kanaan_air_ticket_required or leave.state in ("refuse", "cancel"):
                continue
            if leave.holiday_status_id._kanaan_get_category() != "annual":
                raise ValidationError(_("Air ticket can only be requested with Annual Leave."))
            if not leave.employee_id.kanaan_air_ticket_entitled:
                raise ValidationError(_("%s is not marked as eligible for an air ticket.") % leave.employee_id.name)
            if leave.request_date_from:
                year_start = leave.request_date_from.replace(month=1, day=1)
                year_end = leave.request_date_from.replace(month=12, day=31)
                existing_ticket = self.env["hr.leave"].sudo().search_count([
                    ("id", "!=", leave.id),
                    ("employee_id", "=", leave.employee_id.id),
                    ("kanaan_air_ticket_required", "=", True),
                    ("state", "not in", ["refuse", "cancel"]),
                    ("request_date_from", ">=", year_start),
                    ("request_date_from", "<=", year_end),
                ])
                if existing_ticket:
                    raise ValidationError(
                        _("Air ticket can be selected only once per calendar year (%s).") % leave.request_date_from.year
                    )

    @api.constrains("kanaan_handover_employee_id", "holiday_status_id", "request_date_from", "request_date_to", "state")
    def _check_kanaan_handover_required(self):
        for leave in self:
            if leave.state in ("refuse", "cancel"):
                continue
            if leave.kanaan_handover_required and not leave.kanaan_handover_employee_id:
                raise ValidationError(_("Please specify 'Who Takes Over the Work' for this leave request."))

    @api.model_create_multi
    def create(self, vals_list):
        leaves = super().create(vals_list)
        hr_group = self.env.ref("kanaan_leave_attendance.group_kanaan_hr_officer", raise_if_not_found=False)
        for leave in leaves:
            applicant_user = leave.employee_id.user_id
            # Section 8: If the HR officer applies for leave themselves, it goes directly to Halim
            if hr_group and applicant_user and hr_group in applicant_user.all_group_ids:
                leave.sudo().with_context(leave_skip_state_check=True).write({
                    "state": "validate1",
                    "kanaan_approval_stage": "management_pending",
                })
                leave.message_post(body=_("Submitted by HR Officer; routed directly to Management (Halim) for final approval."))
            else:
                # Ensure even 'no_validation' leave types (e.g. Sick Time Off) start at HR Pending
                vals = {"kanaan_approval_stage": "hr_pending"}
                if leave.state != "confirm":
                    vals["state"] = "confirm"
                    leave.sudo().mapped("meeting_id").write({"active": False})
                leave.sudo().with_context(leave_skip_state_check=True).write(vals)

            leave._kanaan_notify_handover_created()
        return leaves

    def _kanaan_notify_handover_created(self):
        self.ensure_one()
        if self.kanaan_handover_employee_id and self.kanaan_handover_employee_id.user_id:
            nominee_user = self.kanaan_handover_employee_id.user_id
            self.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=nominee_user.id,
                summary=_("Matter Handover Request: %s") % self.employee_id.name,
                note=_("You have been nominated to take over matters for %s from %s to %s. Please accept or reject the handover.")
                % (self.employee_id.name, self.request_date_from, self.request_date_to),
            )

    def action_kanaan_hr_approve(self):
        if not self.env.user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer"):
            raise UserError(_("Only the HR Officer can perform the first-level approval."))
        for leave in self:
            if leave.kanaan_is_sick_over_two and not leave.supported_attachment_ids and not leave.kanaan_hr_verified:
                raise UserError(_(
                    "Sick leave exceeding 2 consecutive days requires a DHA/MOH medical certificate "
                    "or HR verification before approval."
                ))
            if not self.env.context.get("kanaan_skip_overlap_check"):
                issues = leave._kanaan_get_overlap_and_coverage_issues(
                    include_general_overlap=False, approved_only=True)
                if issues:
                    raise ValidationError("\n".join(issues))
            next_stage = "accounts_pending" if leave.kanaan_air_ticket_required else "management_pending"
            leave.sudo().write({
                "state": "validate1",
                "kanaan_approval_stage": next_stage,
                "first_approver_id": self.env.user.employee_id.id,
            })
            msg = (
                _("HR approved. Routed to Accounts for air-ticket confirmation.")
                if next_stage == "accounts_pending"
                else _("HR approved. Routed to Management (Halim) for final approval.")
            )
            leave.message_post(body=msg)
        return True

    def action_kanaan_accounts_approve(self):
        if not self.env.user.has_group("kanaan_leave_attendance.group_kanaan_accounts"):
            raise UserError(_("Only Accounts can confirm the air-ticket entitlement."))
        for leave in self:
            if leave.kanaan_approval_stage != "accounts_pending":
                raise UserError(_("This leave is not pending Accounts air-ticket confirmation."))
            leave.sudo().write({
                "kanaan_air_ticket_confirmed": True,
                "kanaan_approval_stage": "management_pending",
            })
            leave.message_post(body=_("Accounts confirmed air-ticket entitlement. Routed to Management (Halim) for final approval."))
        return True

    def action_kanaan_management_approve(self):
        if not self.env.user.has_group("kanaan_leave_attendance.group_kanaan_management"):
            raise UserError(_("Only Management (Halim) can give final approval."))
        for leave in self:
            if leave.kanaan_approval_stage != "management_pending":
                raise UserError(_("Leave must be approved by HR (and Accounts if air ticket is selected) before Management approval."))
            if not self.env.context.get("kanaan_skip_overlap_check"):
                # issues = leave._kanaan_get_overlap_and_coverage_issues(include_general_overlap=False)
                issues = leave._kanaan_get_overlap_and_coverage_issues(include_general_overlap=False, approved_only=True)
                if issues:
                    raise ValidationError("\n".join(issues))
            leave.sudo()._action_validate(check_state=False)
            leave.sudo().write({
                "kanaan_approval_stage": "approved",
                "second_approver_id": self.env.user.employee_id.id,
            })
            leave._kanaan_assign_handover_to_matters()
        return True

    def action_approve(self, check_state=True):
        """Route standard Approve/Validate buttons (Kanban, List, etc.) through Kanaan's multi-level workflow."""
        for leave in self:
            # Skip base Odoo auto-validation in create() for 'no_validation' types
            if self.env.is_superuser() and leave.validation_type == "no_validation" and leave.kanaan_approval_stage == "hr_pending":
                continue
            if leave.kanaan_approval_stage == "hr_pending":
                leave.action_kanaan_hr_approve()
            elif leave.kanaan_approval_stage == "accounts_pending":
                leave.action_kanaan_accounts_approve()
            elif leave.kanaan_approval_stage == "management_pending":
                leave.action_kanaan_management_approve()
            else:
                raise UserError(_("This leave cannot be approved in its current stage (%s).") % leave.kanaan_approval_stage)
        return True

    def _action_validate(self, check_state=True):
        if not self.env.context.get("kanaan_skip_overlap_check"):
            for leave in self:
                issues = leave._kanaan_get_overlap_and_coverage_issues(
                    include_general_overlap=False, approved_only=True)
                if issues:
                    raise ValidationError("\n".join(issues))
        return super()._action_validate(check_state=check_state)

    def action_refuse(self):
        res = super().action_refuse()
        self.sudo().write({"kanaan_approval_stage": "refused"})
        return res

    # Withdrawal Workflow (HR Approval Required)
    def action_kanaan_request_withdraw(self):
        for leave in self:
            leave.sudo().write({"kanaan_withdraw_requested": True})
            leave.message_post(body=_("Employee requested to withdraw this leave application. Pending HR approval."))
        return True

    def action_kanaan_approve_withdraw(self):
        if not self.env.user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer"):
            raise UserError(_("Only the HR Officer can approve a leave withdrawal."))
        for leave in self:
            leave.sudo().mapped("meeting_id").write({"active": False})
            leave.sudo().write({
                "state": "cancel",
                "kanaan_approval_stage": "cancelled",
                "kanaan_withdraw_requested": False,
            })
            leave.message_post(body=_("Leave withdrawal approved by HR. Leave has been cancelled."))
        return True

    def _kanaan_close_handover_todo(self):
        """Close the nominee's 'Matter Handover' To Do."""
        for leave in self:
            user = leave.kanaan_handover_employee_id.user_id
            if user:
                leave.activity_ids.filtered(
                    lambda a: a.user_id == user and "Matter Handover" in (a.summary or "")
                ).action_feedback(feedback=_("Handover answered."))

    def _kanaan_hr_users(self):
        group = self.env.ref("kanaan_leave_attendance.group_kanaan_hr_officer", raise_if_not_found=False)
        if not group:
            return self.env["res.users"]
        users = group.user_ids if "user_ids" in group._fields else group.users
        return users

    def action_kanaan_accept_handover(self):
        for leave in self:
            leave._kanaan_close_handover_todo()
            leave.sudo().write({"kanaan_handover_state": "accepted"})
            leave.message_post(body=_("Matter handover accepted by %s.") % self.env.user.name)
        return True

    def action_kanaan_reject_handover(self):
        for leave in self:
            leave._kanaan_close_handover_todo()
            leave.sudo().write({"kanaan_handover_state": "rejected"})
            leave.message_post(body=_(
                "Matter handover rejected by %s. HR/Management please reassign."
            ) % self.env.user.name)
            # Notify HR with a To Do
            for hr_user in leave._kanaan_hr_users():
                leave.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=hr_user.id,
                    summary=_("Handover Rejected: %s") % leave.employee_id.name,
                    note=_("%s rejected the handover for %s (%s to %s). Please reassign the matters.")
                    % (self.env.user.name, leave.employee_id.name,
                       leave.request_date_from, leave.request_date_to),
                )
        return True

    def action_kanaan_reassign_handover(self):
        if not (self.env.user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer")
                or self.env.user.has_group("kanaan_leave_attendance.group_kanaan_management")):
            raise UserError(_("Only HR or Management can reassign the handover."))
        for leave in self:
            new_emp = leave.kanaan_reassign_employee_id
            if not new_emp:
                raise UserError(_("Please choose the person in 'Reassign To' first."))
            if new_emp == leave.employee_id:
                raise UserError(_("You cannot reassign the handover to the employee on leave."))
            old_name = leave.kanaan_handover_employee_id.name
            leave.sudo().write({
                "kanaan_handover_employee_id": new_emp.id,
                "kanaan_handover_state": "reassigned",
                "kanaan_reassign_employee_id": False,
            })
            # Close HR's 'Handover Rejected' To Do
            leave.activity_ids.filtered(
                lambda a: "Handover Rejected" in (a.summary or "")
            ).action_feedback(feedback=_("Reassigned to %s.") % new_emp.name)
            leave.message_post(body=_("Handover reassigned from %s to %s by %s.")
                               % (old_name, new_emp.name, self.env.user.name))
            # Sticky notification to the new person
            if new_emp.user_id:
                new_emp.user_id._bus_send("simple_notification", {
                    "type": "warning",
                    "title": _("Matters Assigned to You"),
                    "message": _("You will take over matters for %s from %s to %s (assigned by %s).")
                    % (leave.employee_id.name, leave.request_date_from,
                       leave.request_date_to, self.env.user.name),
                    "sticky": True,
                })
        return True

    # Section 7: Actual Return Date Adjustment
    def action_kanaan_apply_actual_return(self):
        if not self.env.user.has_group("kanaan_leave_attendance.group_kanaan_hr_officer"):
            raise UserError(_("Only the HR Officer can record and apply the actual return date."))
        for leave in self:
            if not leave.kanaan_actual_return_date:
                raise UserError(_("Please enter the Actual Return Date first."))
            # Actual leave end date is the day before the employee returned to the office
            adjusted_end = leave.kanaan_actual_return_date - timedelta(days=1)
            if adjusted_end < leave.request_date_from:
                raise ValidationError(_("Actual return date cannot be on or before the leave start date."))
            old_days = leave.number_of_days
            leave.sudo().with_context(leave_skip_state_check=True).write({
                "request_date_to": adjusted_end,
            })
            leave.message_post(body=_(
                "Actual return date (%s) applied by HR. Leave end date adjusted to %s (Days: %.2f -> %.2f)."
            ) % (leave.kanaan_actual_return_date, adjusted_end, old_days, leave.number_of_days))
        return True


    # Matter handover: add the handover colleague to the absent employee's matters
    def write(self, vals):
        res = super().write(vals)
        if "kanaan_handover_employee_id" in vals:
            self.filtered(lambda l: l.state == "validate")._kanaan_assign_handover_to_matters()
        return res

    def _kanaan_assign_handover_to_matters(self):
        Task = self.env["project.task"].sudo()
        today = fields.Date.context_today(self)
        for leave in self:
            if leave.state != "validate" or not leave.request_date_from or not leave.request_date_to:
                continue
            absent_user = leave.employee_id.user_id
            cover_user = leave.kanaan_handover_employee_id.user_id
            if not absent_user or not cover_user or absent_user == cover_user:
                continue
            if leave.request_date_to < today:
                continue
            leave_start = datetime.combine(leave.request_date_from, time.min)
            tasks = Task.search([
                ("user_ids", "in", absent_user.ids),
                ("date_deadline", "!=", False),
                ("date_deadline", ">=", leave_start),
                ("state", "not in", ["1_done", "1_canceled"]),
            ]).filtered(lambda t: cover_user not in t.user_ids)
            if not tasks:
                continue
            tasks.write({"user_ids": [(4, cover_user.id)]})
            note = _("%(cover)s added as assignee to cover for %(absent)s, on leave from %(start)s to %(end)s.",
                     cover=cover_user.name, absent=absent_user.name,
                     start=leave.request_date_from, end=leave.request_date_to)
            for task in tasks:
                task.message_post(body=note)
            leave.message_post(body=_("%(cover)s was added to %(count)s matter(s): %(names)s",
                                      cover=cover_user.name, count=len(tasks),
                                      names=", ".join(tasks.mapped("name"))))