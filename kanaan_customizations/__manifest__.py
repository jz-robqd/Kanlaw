{
    "name": "Kanaan Legal – Customizations",
    "version": "19.0.1.2.0",
    "summary": "Counterparties, hearing colours, file number on documents, timesheet add-line on top, customer field on matters, activity notes in calendar",
    "author": "Roboqode",
    "license": "LGPL-3",
    "depends": ["web", "mail", "contacts", "project", "hr_timesheet", "calendar", "documents"],
    "data": [
        "security/kanaan_security.xml",
        "views/res_partner_views.xml",
        "views/calendar_event_views.xml",
        "views/project_task_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "kanaan_customizations/static/src/timesheet_add_top/*",
            "kanaan_customizations/static/src/composer_patch/*",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
