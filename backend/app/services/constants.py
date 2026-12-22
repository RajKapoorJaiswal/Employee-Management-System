# Central catalog of Manager permissions and company defaults

COMPANY_NAME = "Rajevo Private Limited"
OFFICE_CITY = "Bengaluru, Karnataka, India"
INITIAL_OFFICE_NAME = "Rajevo Private Limited — Bengaluru (Initial Dev/Test Location)"
INITIAL_OFFICE_ADDRESS = "Kalyani Grand PG, BTM 2nd Stage, 13th Cross Road, Bengaluru, Karnataka, India"
INITIAL_GEOFENCE_RADIUS_METERS = 1000

PERMISSION_CATALOG = [
    ("employees.view", "View Assigned Employees", "Employees", "View employees in assigned departments and teams"),
    ("employees.edit", "Edit Permitted Employee Details", "Employees", "Update permitted profile fields for assigned employees"),
    ("employees.documents", "View Employee Documents", "Employees", "View and download documents of assigned employees"),
    ("teams.manage", "Create/Edit Teams", "Organization", "Create and edit teams within assigned departments"),
    ("teams.assign_employees", "Assign Employees to Teams", "Organization", "Add or remove employees in assigned teams"),
    ("teams.assign_leaders", "Assign Team Leaders", "Organization", "Assign team leader responsibilities within assigned teams"),
    ("attendance.view", "View Attendance", "Attendance", "View attendance records for assigned employees"),
    ("attendance.manage", "Manage Attendance", "Attendance", "Record or update attendance for assigned employees"),
    ("attendance.correct", "Correct Attendance", "Attendance", "Submit or approve attendance corrections"),
    ("attendance.gps_view", "View GPS Attendance Details", "Attendance", "View latitude, longitude, accuracy, and distance data"),
    ("leave.view", "View Leave", "Leave", "View leave applications and balances for assigned employees"),
    ("leave.approve", "Approve Leave", "Leave", "Approve or reject leave requests for assigned employees"),
    ("salary.view", "View Salary", "Payroll", "View salary structures of assigned employees"),
    ("payroll.view", "View Payroll", "Payroll", "View payroll summaries for assigned employees"),
    ("requests.salary_revision", "Submit Salary Revision Requests", "Payroll", "Request salary revisions for Admin approval"),
    ("requests.incentive", "Submit Incentive Requests", "Payroll", "Request employee incentives for Admin approval"),
    ("requests.overtime", "Submit Overtime Requests", "Payroll", "Request overtime approval for Admin review"),
    ("tasks.create", "Create Tasks", "Projects & Tasks", "Create tasks for assigned teams/employees"),
    ("tasks.assign", "Assign Tasks", "Projects & Tasks", "Assign and reassign tasks"),
    ("projects.create", "Create Projects", "Projects & Tasks", "Create projects in assigned departments"),
    ("announcements.publish", "Publish Announcements", "Communication", "Publish department or team announcements"),
    ("training.create", "Create Training Plans", "Training", "Create training programs for assigned teams"),
    ("reports.view", "View Reports", "Reports", "View authorized department and team reports"),
    ("recruitment.request", "Submit Hiring Requests", "Recruitment", "Submit hiring requests for Admin approval"),
]

DEFAULT_LEAVE_TYPES = [
    ("ANNUAL", "Annual Leave", 18.0, True, False, "Paid annual vacation leave"),
    ("SICK", "Sick Leave", 12.0, True, False, "Paid medical/sick leave"),
    ("CASUAL", "Casual Leave", 8.0, True, False, "Paid personal/casual leave"),
    ("UNPAID", "Unpaid Leave", 30.0, False, False, "Leave without pay"),
]

DEFAULT_DEPARTMENTS = [
    ("FSD", "Full Stack Development", "End-to-end web and platform engineering"),
    ("FED", "Frontend Development", "React, UI/UX engineering and design systems"),
    ("BED", "Backend Development", "FastAPI, databases, APIs and integrations"),
    ("DEVOPS", "DevOps Engineering", "CI/CD, automation, reliability and monitoring"),
    ("CLOUD", "Cloud Engineering", "Cloud architecture and scalable infrastructure"),
    ("QA", "Software Testing", "Manual, automated and performance testing"),
    ("HR", "Human Resources", "Talent, onboarding, culture and compliance"),
    ("FIN", "Finance", "Payroll, accounting and financial governance"),
    ("SALES", "Sales and Marketing", "Business growth, partnerships and marketing"),
]
