# Rajevo PeopleHub

Enterprise Employee & Workforce Management System for **Rajevo Private Limited**, Bengaluru, Karnataka, India.

---

## 1. Project Overview

Rajevo PeopleHub is a full-stack employee and workforce management application for managing employees, departments, teams, attendance, tasks, internal communication, meetings, announcements, company rules, salary structures, payroll, support workforce payments, and employee documents.

### Application Scope

- **Company:** Rajevo Private Limited
- **Office:** Bengaluru, Karnataka, India
- **Authenticated roles:** `ADMIN` and `MANAGER`
- **Login:** One shared login page at `/login`.
- **Employees and support workers:** Managed database records without separate login accounts.
- **Public signup:** Not available.

---

## 2. Key Features

1. **Authentication and Role-Based Access Control**
   - Argon2 password hashing and JWT authentication.
   - Database-backed session revocation.
   - Failed-login lockout and password reset functionality.
   - Mandatory first-login password change.
   - Server-side authorization for Admin and Manager roles.

2. **Admin and Manager Dashboards**
   - MySQL-backed employee, team, attendance, task, and workforce statistics.

3. **Employee Management**
   - Add, edit, view, search, filter, deactivate, and process resignations.
   - Unique Employee IDs.
   - Detailed employee profiles covering personal details, employment, education, skills, attendance, tasks, and documents.

4. **Department Management**
   - Create, edit, and delete unused departments.
   - Assign Department Heads and maintain head history.
   - View department employees and statistics.

5. **Team Management**
   - Assign employees to teams.
   - Primary and additional authorized Managers.
   - Employee team-transfer history.
   - One active team per employee.

6. **User Profiles**
   - Personal and contact information.
   - Education, qualifications, skills, certifications, and experience.
   - Profile photos, password changes, and login history.

7. **Task Management**
   - Create and assign tasks.
   - Progress updates, comments, attachments, and activity history.
   - Admin review and deadline extensions.
   - Task deadline and status statistics.

8. **Attendance Management**
   - `PRESENT`, `ABSENT`, `PAID_LEAVE`, `UNPAID_LEAVE`, `SICK_LEAVE`, `HALF_DAY`, and `HOLIDAY`.
   - Admin company-wide attendance management.
   - Managers can mark attendance for assigned team members, subject to permissions.
   - Daily records and monthly attendance reports.

9. **Live Meetings**
   - Instant and scheduled meetings.
   - Manager invitations and access control.
   - WebRTC camera, microphone, and screen-sharing interface.
   - Cross-device media testing remains necessary.

10. **Internal Messaging**
    - Real-time Admin and Manager messaging.
    - Attachments, unread counts, and online presence.

11. **Announcements and Notifications**
    - Create, edit, schedule, publish, and archive announcements.
    - Target all Managers, selected Managers, departments, and teams.
    - Attachments and read-receipt tracking.

12. **Salary Management**
    - Admin-only salary structures.
    - Effective dates, Employee ID lookup, and salary revision history.

13. **Payroll Management**
    - Company payroll for regular employees and non-department workforce.
    - Salary calculations, joining and exit proration, partial payments, payment history, and reconciliation.

14. **Non-Department Workforce Management**
    - Manage cleaning staff, cooking staff, housekeeping, security, drivers, helpers, and other support workers.
    - Worker IDs, payment terms, monthly obligations, and payments.

15. **Document Management**
    - Upload, preview, download, replace, verify, reject, archive, and restore documents.
    - Document categories and confidentiality levels.
    - Version history, expiry tracking, and activity logs.
    - Authenticated document access.

16. **Company Rules and Acknowledgements**
    - Admin-managed company rules.
    - Multiple categories and audience targeting.
    - Manager read-only access and acknowledgement tracking.

17. **Audit Logs and Security**
    - Audit history with actor, role, action, and entity details.
    - Secret redaction in error handling and health diagnostics.

---

## 3. User Roles and Permissions

| Role | Access |
|---|---|
| `ADMIN` | Company-wide access to employees, departments, teams, attendance, tasks, payroll, salary, workforce, permissions, announcements, documents, rules, and audit logs. |
| `MANAGER` | Assigned teams and departments, team members, tasks, attendance, invited meetings, targeted announcements, messaging, own profile, and explicitly granted permissions. |

Employees and support workers are managed records. They do not have separate login accounts.

---

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, JavaScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Database | MySQL 8+ |
| Authentication | Argon2, JWT |
| Web server | Nginx |
| Containerization | Docker, Docker Compose |
| Backend tests | pytest |
| Frontend tests | Vitest |
| Code quality | ESLint |

---

## 5. Application Architecture

### System Architecture

Rajevo PeopleHub follows a three-tier application architecture.

- **Presentation layer:** React frontend served by Nginx.
- **Application layer:** FastAPI backend handling APIs, authentication, authorization, and business logic.
- **Data layer:** MySQL database and persistent uploaded-document storage.

```mermaid
flowchart TB
    U["Admin / Manager"] --> B["Web Browser"]
    B --> F["React Frontend"]
    F --> N["Nginx Web Server"]
    N -->|"API requests"| A["FastAPI Backend"]
    A --> S["Authentication and RBAC"]
    S --> D["SQLAlchemy ORM"]
    D --> M[("MySQL Database")]
    A --> V["Uploaded Documents"]
```

### Docker Deployment Architecture

```mermaid
flowchart TB
    U["User Browser"] -->|"localhost:5173"| F["Frontend Container: Nginx"]
    F -->|"API proxy"| B["Backend Container: FastAPI"]
    B -->|"host.docker.internal:3307"| M[("MySQL on Host")]
    B --> V["Persistent Upload Storage"]

    subgraph DC["Docker Compose"]
        F
        B
    end

    V --> H["Host Directory: backend/uploads"]
```

The frontend and backend run in separate Docker containers managed by Docker Compose.

Nginx serves the React production build and forwards API requests to FastAPI through Docker's internal network.

MySQL runs separately on the host machine. The backend connects through `host.docker.internal:3307`.

Uploaded documents are persisted in the host's `backend/uploads` directory and mounted into the backend container. Container restarts and image rebuilds do not remove the host upload directory.

---

## 6. Project Folder Structure

```text
Rajevo private company/
├── backend/
│   ├── alembic/
│   │   └── versions/             # Database migrations
│   ├── app/
│   │   ├── models/               # SQLAlchemy models
│   │   ├── routers/              # FastAPI API routes
│   │   ├── services/             # Business logic
│   │   ├── config.py             # Application configuration
│   │   ├── database.py           # Database connection
│   │   ├── dependencies.py       # Authentication and RBAC
│   │   ├── security.py           # Password hashing and JWT
│   │   └── main.py               # FastAPI application
│   ├── tests/                    # Backend tests
│   ├── uploads/                  # Private uploaded files
│   ├── Dockerfile                # Backend Docker image
│   ├── .dockerignore             # Backend build exclusions
│   ├── .env.example              # Environment template
│   └── requirements.txt          # Python dependencies
│
├── frontend/
│   ├── src/
│   │   ├── api/                  # API client
│   │   ├── components/           # Shared components
│   │   ├── context/              # React contexts
│   │   ├── pages/
│   │   │   ├── admin/            # Admin pages
│   │   │   ├── auth/             # Authentication pages
│   │   │   ├── manager/          # Manager pages
│   │   │   └── shared/           # Shared application pages
│   │   └── App.jsx               # Routes and navigation
│   ├── Dockerfile                # Frontend Docker image
│   ├── .dockerignore             # Frontend build exclusions
│   ├── nginx.conf                # Nginx configuration
│   ├── package.json              # Frontend dependencies
│   └── vite.config.js            # Vite configuration
│
├── compose.yaml                  # Docker Compose configuration
├── .gitignore                    # Git exclusions
├── README.md                     # Project documentation
├── run_backend.ps1               # Local backend startup
└── run_frontend.ps1              # Local frontend startup
```

---

## 7. Prerequisites

### Local Development

- Python 3.11+
- Node.js 18+ and npm
- MySQL 8+
- Git

### Docker

- Docker Desktop with Docker Engine running.
- Docker Compose v2 or later.
- MySQL 8+ running on the host at port `3307`.
- Existing database `rajevo_peoplehub_v2_db`.

---

## 8. Local Installation and Setup

### Step 1: Configure Environment Variables

From the project root:

```powershell
cd backend
copy .env.example .env
```

Configure your MySQL credentials and application secrets in `backend/.env`.

Important variables:

| Variable | Description |
|---|---|
| `APP_NAME` | Application name |
| `ENVIRONMENT` | Runtime environment |
| `MYSQL_HOST` | MySQL host |
| `MYSQL_PORT` | MySQL port |
| `MYSQL_USER` | MySQL username |
| `MYSQL_PASSWORD` | MySQL password |
| `MYSQL_DATABASE` | Database name |
| `JWT_SECRET_KEY` | JWT signing secret |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime |
| `CORS_ORIGINS` | Allowed frontend origins |
| `UPLOAD_DIR` | Uploaded-file directory |
| `DISPLAY_TIMEZONE` | Business timezone |

Never commit the real `.env` file.

### Step 2: Database Migrations

Ensure MySQL is running and the database exists.

```powershell
cd backend
python -m alembic upgrade head
```

### Step 3: Start Backend

```powershell
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Step 4: Start Frontend

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

### Local Application URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger API Docs | http://localhost:8000/docs |
| Health Check | http://localhost:8000/health |

---

## 9. Docker Setup and Execution

The project supports containerized execution using Docker Compose.

### Docker Components

| Component | Technology | Port |
|---|---|---|
| Frontend | React production build + Nginx | 5173 |
| Backend | FastAPI + Uvicorn | 8000 |
| Database | MySQL on host machine | 3307 |
| Uploaded files | Persistent host directory | Bind mount |

### Step 1: Configure Environment

From the project root, create the environment file only if it does not already exist:

```bash
cp backend/.env.example backend/.env
```

Configure your actual credentials and application secrets in `backend/.env`.

Do not overwrite an existing working environment file.

### Step 2: Validate Compose Configuration

```bash
docker compose config --quiet
```

### Step 3: Build Images

```bash
docker compose build
```

### Step 4: Start Containers

```bash
docker compose up -d
```

### Step 5: Verify Containers

```bash
docker compose ps
curl http://localhost:8000/health
curl -I http://localhost:5173
```

### Docker Application URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger API Docs | http://localhost:8000/docs |
| Health Check | http://localhost:8000/health |

### Useful Docker Commands

```bash
# Start containers
docker compose up -d

# Stop containers without removing them
docker compose stop

# Restart containers
docker compose restart

# Rebuild images and start containers
docker compose up -d --build

# View container status
docker compose ps

# Backend logs
docker compose logs -f backend

# Frontend logs
docker compose logs -f frontend

# Stop and remove project containers and network
docker compose down
```

### Docker Configuration Files

| File | Purpose |
|---|---|
| `compose.yaml` | Defines services, networking, ports, environment, and storage |
| `backend/Dockerfile` | Builds the FastAPI backend image |
| `backend/.dockerignore` | Excludes unnecessary backend build files |
| `frontend/Dockerfile` | Builds the React frontend and serves it using Nginx |
| `frontend/.dockerignore` | Excludes unnecessary frontend build files |
| `frontend/nginx.conf` | Configures Nginx routing and API reverse proxy |

### Persistent Data

- MySQL runs separately on the host machine.
- Docker connects the backend to the existing MySQL database.
- Uploaded documents are stored in `backend/uploads`.
- This host directory is mounted inside the backend container at `/app/uploads`.
- Rebuilding or restarting containers does not remove the host upload directory.
- Do not delete the upload directory if existing documents must be preserved.

---

## 10. GitHub Repository and Version Control

GitHub should contain the application source code, dependency manifests, migrations, tests, Docker configuration, and documentation.

### Files to Keep in GitHub

- Backend and frontend source code.
- `backend/requirements.txt`.
- `frontend/package.json` and `frontend/package-lock.json`.
- `backend/.env.example`.
- Database migrations in `backend/alembic/`.
- Backend tests.
- `compose.yaml`.
- Backend and frontend Dockerfiles.
- Both `.dockerignore` files.
- `frontend/nginx.conf`.
- `.gitignore`.
- `README.md`.

### Files Never to Commit

- `backend/.env`.
- `backend/.demo_credentials.local.json`.
- Real passwords, JWT secrets, and API keys.
- Private employee documents and uploaded attachments.
- Database dumps containing real employee data.
- `frontend/node_modules/`.
- `frontend/dist/`.
- Python virtual environments and caches.

Never upload confidential company information or employee documents to GitHub, including private repositories.

---

## 11. Testing Commands

### Backend Tests

```powershell
cd backend
python -m pytest tests/test_core.py -v
```

### Frontend Checks

```powershell
cd frontend

# Lint
npm run lint

# Unit tests
npm test

# Production build
npm run build
```

### Previously Verified Results

- Backend tests: `3 passed`.
- Frontend lint: `0 errors, 0 warnings`.
- Frontend tests: `2 passed`.
- Frontend production build: successful.

These are previously recorded results, not a claim that the tests were rerun after Docker changes.

---

## 12. Security and Access Control

- Passwords are hashed using Argon2.
- JWT sessions are backed by revocable database records.
- Database credentials and JWT secrets are stored in local environment configuration.
- Uploaded documents are served through authenticated and permission-checked API routes.
- Manager access is scoped to assigned teams and granted permissions.
- Sensitive information is excluded from Git.
- Error handling and health diagnostics redact secrets.

---

## 13. Current Project Scope and Limitations

- **Cross-device live meetings:** Meeting invitations, access control, and WebRTC signaling are implemented. Audio, video, and screen sharing should be manually tested across separate physical devices and networks.
- **Email verification and SMTP:** External SMTP delivery is not configured locally. Development password-reset behavior is available.
- **Recurring tasks:** Reusable recurring task templates and automatic recurrence scheduling are not implemented.

---

## 14. Project Status

- Local full-stack application implemented.
- Admin and Manager roles implemented.
- MySQL database integration implemented.
- Docker configuration created for frontend and backend.
- Docker images built successfully.
- Docker containers started and verified.
- Document upload and Manager attendance tested in Docker.
- Docker restart and database health checks verified.
