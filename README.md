# Rajevo PeopleHub

Enterprise Employee & Workforce Management System for **Rajevo Private Limited** (Bengaluru, Karnataka, India).

---

## Project Overview

Rajevo PeopleHub is a full-stack local web application for managing company employees, departments, teams, attendance, tasks, internal communication, live meetings, announcements, company rules, salary structures, monthly payroll, non-department support workforce payments, and secure employee/workforce documents.

### Application Scope
- **Single company:** Rajevo Private Limited
- **Single office:** Bengaluru, Karnataka, India
- **Two authenticated roles:** `ADMIN` and `MANAGER`
- **One shared login page:** `/login` (no public signup, no role selector)
- **Employees & support workers:** Managed database records (no separate login accounts)

---

## Key Features

1. **Authentication & Role-Based Access Control (RBAC)**
   - Shared `/login` page with Argon2 password hashing, JWT authentication, database-backed session revocation, failed-login lockout, forgot/reset password flow, and mandatory first-login password change.
   - Server-side authorization enforced on every API route (`ADMIN` company-wide, `MANAGER` strictly scoped to assigned teams, departments, and granted permissions).
2. **Admin & Manager Dashboards**
   - Live MySQL-backed statistics for headcount, teams without managers, employees without teams, today's attendance, unmarked attendance, pending requests, tasks, and workforce summaries.
3. **Employee Management**
   - Add, edit, view, search, filter, deactivate, and process resignations/exits.
   - Permanent, concurrency-safe unique Employee IDs (`RAJEVO-<PREFIX>-0001`).
   - Tabbed employee profiles (Personal, Employment & Team History, Education & Skills, Attendance & Tasks, Documents, and Admin-only Banking/Identity/Audit).
   - Scoped Manager editing and profile photo upload/replacement when authorized.
4. **Department Management**
   - Create, edit, and delete unused departments, assign Department Heads (with head history), and view live active/inactive counts and department member directories.
5. **Team Management & Employee Assignments**
   - Strict **one-active-team-per-employee** rule with complete transfer history (`previous_manager_id`, `new_manager_id`, `joined_at`, `left_at`, `changed_by_id`).
   - Supports Primary Team Manager and Additional Authorized Managers with per-team permissions.
   - Debounced, paginated backend employee search when adding members to a team.
6. **User Profiles (Admin & Manager)**
   - Editable personal, contact, location, education, qualifications, skills, certifications, experience, biography, and emergency contact details, plus profile photo upload, password change, and login history.
7. **Task Management**
   - Unique Task IDs (`RAJEVO-TASK-0001`), Manager-first assignment, eligible employee distribution (no duplicates), progress updates (`0–100%`), comments, file attachments, activity timeline, Admin deadline extensions (preserving original deadline), and Admin review (`APPROVED`, `REVISION_REQUESTED`, `REJECTED`).
   - Live statistics using `Asia/Kolkata` timezone (`OVERDUE`, `DUE_TODAY`, `DUE_SOON`).
8. **Attendance Management**
   - Seven statuses: `PRESENT`, `ABSENT`, `PAID_LEAVE`, `UNPAID_LEAVE`, `SICK_LEAVE`, `HALF_DAY`, and `HOLIDAY`.
   - Admin company-wide final submission & override; scoped Manager marking for assigned team members (corrections require `attendance.correct`).
   - Daily records, marked/not-marked indicators, and monthly attendance reports.
9. **Live Meetings**
   - Instant (`LIVE`) and scheduled meetings with searchable multi-Manager invitation picker.
   - In-app invitations delivered strictly to invited Managers; join endpoint enforces invitation checks (`403` for uninvited Managers) and ended-meeting status (`400`).
   - WebRTC video-room component (`LiveMeetingRoom.jsx`) with camera, microphone, screen sharing, and signaling relay. *(See Limitations regarding cross-device media testing.)*
10. **Internal Messaging**
    - Real-time WebSocket messaging (`ADMIN ↔ MANAGER` and `MANAGER ↔ MANAGER`) with attachment support, unread counts, and online presence.
11. **Company Announcements & Notifications**
    - Admin create, edit, schedule, publish, archive, and attach files (`PDF`, `DOC/DOCX`, `XLS/XLSX`, `JPG/PNG`).
    - Multi-audience targeting (All Managers, Selected Managers, Departments, Teams), deduplicated in-app notifications, Manager read-only view, and Admin read-receipt tracking.
12. **Salary Management**
    - Admin-only salary structures with effective dates, exact Employee ID lookup, duplicate same-day version prevention, and revision history.
13. **Payroll Management**
    - Unified Admin-only **Company Payroll Overview** combining Regular Employees and Non-Department Workforce.
    - Effective-date salary selection, calendar-day mid-month joining/exit proration (`Decimal`, `ROUND_HALF_UP`), multiple partial payments with append-only payment history, status calculation (`PAID`, `PARTIALLY_PAID`, `PENDING`, `DUE_SOON`, `OVERDUE`), missing-eligible-employee preview & generation, reconciliation, and protection of `APPROVED`/`PAID` periods.
14. **Non-Department Workforce Management**
    - Admin-only module separate from regular company departments/payroll (e.g., Cleaning Staff, Cooking Staff, Housekeeping, Security, Drivers, Office Helpers, Maintenance, custom categories).
    - Auto-generated Worker IDs (`RAJEVO-<CAT>-0001`), payment-term history, monthly obligations (`Asia/Kolkata`), partial/full payments, reversal entries, and CSV export.
15. **Employee & Workforce Document Management**
    - Upload with live debounced Employee/Worker ID & name search, auto-recorded UTC upload timestamp displayed as `DD-MM-YYYY`, configurable categories (`Personal`, `Education`, `Employment`, `Training`, `Company`), confidentiality levels (`GENERAL`, `RESTRICTED`, `HIGHLY_CONFIDENTIAL`).
    - Authenticated preview (PDF/images) and download, metadata editing, document replacement with full version history, verify/reject (with required reason), expiry tracking, archive/restore, and activity logs.
    - Integrated **Documents** tab inside every Employee Profile.
16. **Company Rules & Acknowledgements**
    - Dedicated Admin & Manager **Company Rules** section (replacing the legacy Org Chart view without removing organization records).
    - 10 default categories, multi-audience targeting, Admin CRUD/archive, Manager read-only view, and Manager acknowledgement tracking.
17. **Audit Logs & Security**
    - Append-only audit logs with actor identity, role, department/designation, action, and entity labels.
    - Secret redaction in error handlers and `/health` diagnostics.

---

## User Roles & Permissions

| Role | Access Scope |
|---|---|
| `ADMIN` | Full company-wide access across all modules, including Payroll, Salary Structures, Non-Department Workforce, Managers & Permissions, Company Rules management, Announcements publishing, Document verification/archive, and Audit Logs. |
| `MANAGER` | Strictly scoped access to assigned departments, teams, team members, tasks, attendance, meetings invited to, targeted announcements, read-only targeted company rules, internal messaging, own profile, and permitted document/employee actions explicitly granted by Admin. |

Employees and non-department support workers are managed records and do not receive login accounts.

---

## Technology Stack

- **Frontend:** React 18, Vite 6, JavaScript, Tailwind CSS (6 runtime dependencies: `axios`, `lucide-react`, `react`, `react-dom`, `react-router-dom`, `recharts`)
- **Backend:** Python 3, FastAPI, SQLAlchemy 2, Pydantic, Alembic, Argon2, JWT (`PyJWT`)
- **Database:** MySQL 8+ (`rajevo_peoplehub_v2_db`, port `3307`)
- **Testing & Quality:** `pytest`, `vitest`, `eslint`

---

## Application Architecture & Folder Structure

```text
Rajevo private company/
├── backend/
│   ├── alembic/versions/        # Versioned database migrations (0001 → 0016)
│   ├── app/
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── routers/             # FastAPI route modules
│   │   ├── services/            # Audit, payroll calculation, constants
│   │   ├── config.py            # Environment loading & safe URL construction
│   │   ├── database.py          # Engine & session management
│   │   ├── dependencies.py      # Auth & RBAC scoping helpers
│   │   ├── security.py          # Argon2 hashing & JWT helpers
│   │   └── main.py              # FastAPI app, CORS, router registration, /health
│   ├── tests/test_core.py       # Backend pytest suite
│   ├── uploads/                 # Git-ignored private file storage
│   └── .env.example             # Environment variable template
├── frontend/
│   ├── src/
│   │   ├── api/client.js        # Axios client
│   │   ├── components/          # Shared UI & layout shell
│   │   ├── context/             # AuthContext & ToastContext
│   │   ├── pages/
│   │   │   ├── admin/           # Admin-only pages (Payroll, Salary, Workforce, etc.)
│   │   │   ├── auth/            # Login, Forgot/Reset/Force Password Change
│   │   │   ├── manager/         # Manager dashboard
│   │   │   └── shared/          # Employees, Organization, Tasks, Attendance, Docs, Rules, etc.
│   │   └── App.jsx              # Route definitions & sidebar navigation
│   └── vite.config.js           # Dev server (:5173) & proxy to 127.0.0.1:8000 (ws: true)
└── README.md
```

---

## Prerequisites

- **Python** 3.11+ (tested on Python 3.13)
- **Node.js** 18+ and **npm**
- **MySQL** 8+ running on `127.0.0.1:3307` with database `rajevo_peoplehub_v2_db`

---

## Installation & Local Setup

### 1. Environment Variables
Copy the backend template and configure your local credentials (never commit `backend/.env`):

```powershell
cd backend
copy .env.example .env
```

Key settings in `backend/.env.example`:

| Variable | Description | Default / Example |
|---|---|---|
| `APP_NAME` | Application display name | `Rajevo PeopleHub` |
| `ENVIRONMENT` | Runtime mode | `development` |
| `MYSQL_HOST` | MySQL host | `127.0.0.1` |
| `MYSQL_PORT` | MySQL port | `3307` |
| `MYSQL_USER` | MySQL username | `root` |
| `MYSQL_PASSWORD` | MySQL password (set in `.env`) | `YOUR_MYSQL_PASSWORD` |
| `MYSQL_DATABASE` | Target MySQL database | `rajevo_peoplehub_v2_db` |
| `JWT_SECRET_KEY` | Strong random signing secret | `CHANGE_ME_TO_A_LONG_RANDOM_SECRET` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime | `480` |
| `CORS_ORIGINS` | Allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `UPLOAD_DIR` | Private local upload directory | `uploads` |
| `DISPLAY_TIMEZONE` | Business timezone | `Asia/Kolkata` |

### 2. Database & Migrations
Ensure MySQL 8 is running and database `rajevo_peoplehub_v2_db` exists, then run:

```powershell
cd backend
python -m alembic upgrade head
```

Current migration head: `0016_company_rules` (67 tables).

### 3. Start Backend
```powershell
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 4. Start Frontend
```powershell
cd frontend
npm install
npm run dev
```

---

## Local Application URLs

| Service | URL |
|---|---|
| Frontend | `http://localhost:5173` |
| Backend API | `http://localhost:8000` |
| Swagger API Docs | `http://localhost:8000/docs` |
| Health Check | `http://localhost:8000/health` |

---

## Testing Commands

```powershell
# Backend unit tests
cd backend
python -m pytest tests/test_core.py -v

# Frontend lint, unit tests, and production build
cd frontend
npm run lint
npm test
npm run build
```

Latest verified results:
- `pytest tests/test_core.py -v`: `3 passed`
- `npm run lint`: `0 errors, 0 warnings`
- `npm test`: `2 passed` (`App.test.jsx`)
- `npm run build`: succeeded (`2088 modules transformed`, `0 warnings`)

---

## Security & Access Control

- Passwords hashed with **Argon2**; never stored or logged in plaintext.
- JWT access tokens backed by revocable `auth_sessions` records.
- Database passwords, JWT secrets, and uploaded files are excluded from Git via `.gitignore`.
- Uploaded documents and attachments are served only through authenticated, permission-checked API routes (no public static file URLs).
- SQLAlchemy errors and `/health` diagnostics redact secrets.

---

## Current Project Scope & Limitations

- **Cross-device live meetings:** Meeting invitations, access control, ended-meeting checks, and WebRTC signaling are implemented; real-time audio/video/screen-sharing across separate physical networks has not been tested in automated CLI audits and should be verified manually with two browsers/devices.
- **Email verification / SMTP delivery:** External SMTP is not configured locally; forgot-password returns a development-only reset link when `ENVIRONMENT=development`, and Admin login email changes apply directly after duplicate validation.
- **Recurring task automation:** Reusable recurring task templates and automatic recurrence schedulers are not implemented in the current version.
