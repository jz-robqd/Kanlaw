from odoo import api, fields, models, tools


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    kanaan_lawyer_id = fields.Many2one(
        "res.users",
        string="Lawyer",
        compute="_compute_kanaan_lawyer",
        store=True,
        index=True,
        help="Lawyer responsible for this hearing, used to colour the Hearings calendar. "
             "Taken from (1) the activity's assignee, (2) any attendee other than the "
             "organiser, (3) the case's assignees, else the organiser.",
    )

    @api.depends("user_id", "partner_ids", "activity_ids.user_id", "res_model", "res_id")
    def _compute_kanaan_lawyer(self):
        Task = self.env["project.task"].sudo()
        for event in self:
            organizer = event.user_id
            lawyer = event.activity_ids.user_id.filtered(lambda u: u != organizer)[:1]
            if not lawyer:
                others = event.partner_ids - organizer.partner_id
                lawyer = others.sudo().user_ids.filtered(lambda u: not u.share)[:1]
            if not lawyer and event.res_model == "project.task" and event.res_id:
                task = Task.browse(event.res_id).exists()
                lawyer = (task.user_ids - organizer)[:1] or task.user_ids[:1]
            event.kanaan_lawyer_id = lawyer or organizer

    def _kanaan_populate_description_from_activity(self):
        """If calendar event description is empty, auto-populate from assigned activity's note."""
        for event in self:
            if tools.is_html_empty(event.description) and event.activity_ids:
                assigned_act = event.activity_ids.filtered(
                    lambda a: a.user_id and a.note and not tools.is_html_empty(a.note)
                )[:1]
                if assigned_act:
                    event.sudo().with_context(kanaan_skip_desc_sync=True).write({
                        "description": assigned_act.note,
                        "notes": event.notes or assigned_act.note,
                    })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Sync notes -> description so text written in the Notes tab appears under Calendar description
            if vals.get("notes") and not tools.is_html_empty(vals.get("notes")) and tools.is_html_empty(vals.get("description")):
                vals["description"] = vals["notes"]
            elif vals.get("description") and not tools.is_html_empty(vals.get("description")) and tools.is_html_empty(vals.get("notes")):
                vals["notes"] = vals["description"]

            if tools.is_html_empty(vals.get("description")):
                act_ids = []
                for cmd in vals.get("activity_ids") or []:
                    if isinstance(cmd, (list, tuple)):
                        if cmd[0] == 6 and len(cmd) > 2:
                            act_ids.extend(cmd[2])
                        elif cmd[0] == 4 and len(cmd) > 1:
                            act_ids.append(cmd[1])
                if not act_ids:
                    act_ids = self.env.context.get("orig_activity_ids") or []
                if act_ids:
                    acts = self.env["mail.activity"].sudo().browse(act_ids).exists()
                    assigned_act = acts.filtered(
                        lambda a: a.user_id and a.note and not tools.is_html_empty(a.note)
                    )[:1]
                    if assigned_act:
                        vals["description"] = assigned_act.note
                        if tools.is_html_empty(vals.get("notes")):
                            vals["notes"] = assigned_act.note

        events = super().create(vals_list)
        events._kanaan_populate_description_from_activity()
        return events

    def write(self, vals):
        if "notes" in vals and not tools.is_html_empty(vals["notes"]) and ("description" not in vals or tools.is_html_empty(vals.get("description"))):
            vals = dict(vals, description=vals["notes"])
        elif "description" in vals and not tools.is_html_empty(vals["description"]) and ("notes" not in vals or tools.is_html_empty(vals.get("notes"))):
            vals = dict(vals, notes=vals["description"])

        res = super().write(vals)
        if "activity_ids" in vals or ("description" not in vals and not self.env.context.get("kanaan_skip_desc_sync")):
            self._kanaan_populate_description_from_activity()
        return res
