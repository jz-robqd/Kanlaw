{
    "name": "Kanaan Legal – Leave & Attendance",
    "version": "19.0.1.0.0",
    "summary": "Multi-level leave approvals, conditional leave fields, air ticket workflow, office coverage & overlap checks, matter handover, and BioStar employee mapping",
    "author": "Roboqode",
    "license": "LGPL-3",
    "depends": ["hr_holidays", "hr", "mail", "project"],
    "data": [
        "security/kanaan_leave_security.xml",
        "security/ir.model.access.csv",
        "views/hr_leave_type_views.xml",
        "views/hr_leave_views.xml",
    ],
    "installable": True,
    "application": False,
}
