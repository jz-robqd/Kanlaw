from odoo import api, models, tools


class MailActivity(models.Model):
    _inherit = "mail.activity"

    def _kanaan_sync_note_to_calendar(self):
        """When an activity is assigned to a user and has a note,
        sync that note into the linked calendar event's description."""
        for activity in self:
            if activity.calendar_event_id and activity.user_id and not tools.is_html_empty(activity.note):
                event = activity.calendar_event_id.sudo()
                if tools.is_html_empty(event.description) or activity.env.context.get("kanaan_force_sync_note"):
                    event.with_context(kanaan_skip_desc_sync=True).write({"description": activity.note})

    @api.model_create_multi
    def create(self, vals_list):
        activities = super().create(vals_list)
        activities._kanaan_sync_note_to_calendar()
        return activities

    def write(self, vals):
        res = super().write(vals)
        if "note" in vals or "calendar_event_id" in vals or "user_id" in vals:
            self._kanaan_sync_note_to_calendar()
        return res

    def action_create_calendar_event(self):
        self.ensure_one()
        action = super().action_create_calendar_event()
        if self.note and not tools.is_html_empty(self.note) and self.user_id:
            ctx = dict(action.get("context", {}))
            ctx["default_description"] = self.note
            action["context"] = ctx
        return action
