# Manchester Campus ERP (Django backend)

Campus management API for Manchester PU College, rebuilt on the same stack as the Demo ERP:
Django 5 and Django REST Framework (`backend/`), Supabase Postgres in production, and Celery with Redis
available when you move off the free tier. The React client (`client/`, Vite and TypeScript on Vercel) talks to it.

This repository covers the first modules in the order of work: project setup, authentication,
academics (classes, subjects, students, teachers, rooms), timetable with its generator, attendance,
and exams with seating allocation and marks entry.

## Project layout

```
backend/    Django API: apps/ (accounts, academics, timetable, attendance, exams, online_tests, questions,
            common, workers), qpaper/ (Question Paper Generator), config/, tests/, loadtest/
client/     React + TypeScript app (Vite): src/ (pages, features, components, services, utils), public/
database/   schema.sql (empty-project setup) and migrations/ (hand-run SQL for Supabase)
render.yaml Render blueprint for the API; client/vercel.json is the Vercel setup for the client
```

## Setup

Requires Python 3.12 or newer. Run these from the `backend/` folder.

```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp ../.env.example .env                   # set DJANGO_SECRET_KEY; leave DATABASE_URL empty
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste the output into .env
python manage.py migrate
python manage.py setup_college --username admin --password "Choose-A-Long-Password" --name "Admin"
python manage.py runserver 8000
```

With `DATABASE_URL` empty, Django uses a private `dev.sqlite3` file that is never committed. Set
`DATABASE_URL` only for the Supabase deployment.

## Database setup on Supabase

`database/schema.sql` creates all 23 tables on an empty Supabase project. It also records the
24 Django migrations as applied, so Django sees the schema as up to date.

1. In the Supabase dashboard, open **SQL Editor** on the empty project and paste the whole of `database/schema.sql`. Run it once.
2. Check the **Table Editor**: the tables should be there, and each has row-level security enabled.
3. Put the pooled connection string (port 6543) into `backend/.env` as `DATABASE_URL`, with `DB_SSL_MODE=require`.
4. Create the first admin with `python manage.py setup_college --username admin --password "..."`.

Do not run `manage.py migrate` against a database created from `database/schema.sql`. For later model changes, run
`makemigrations` and `migrate` against the database, or write the new SQL by hand.

Row-level security blocks access through Supabase's public API keys. Django connects as the database owner,
so it is not affected.

## Run the tests

```bash
pytest
```

The tests use their own settings and a temporary database. They never touch the shared database.
`pytest` runs `backend/tests` only. `backend/qpaper/tests` is the Question Paper module's own suite; it expects an
open API while the ERP limits the module to staff, so about 20 of its tests fail unless that permission is relaxed.
The ERP's own checks for the module are in `backend/tests/test_qpaper_access.py`.

## Question Paper Generator

A dashboard tile for admin, principal, HOD and teachers (`backend/qpaper` and `client/src/features/qpaper`).
My papers, New paper (NEET, JEE Main, JEE Advanced, assignment), Question bank (your own questions), Previous
year (JEE papers by exam, year and series) and Grand tests. A test can bring in the questions of one of your papers.
Set the `DB_*_URL` question banks, `QPAPER_FRONTEND_URL` and `MATHPIX_*` as listed in `.env.example`.
Making PDFs needs Chromium on a worker, so it is off on the free Render plan.

## Authentication

Sessions are httpOnly cookies. Every unsafe request (POST, PUT, DELETE) must send the CSRF token in the
`X-CSRFToken` header.

1. `GET /api/auth/csrf` sets the `csrftoken` cookie.
2. `POST /api/auth/login` with `{"username", "password"}` sets the `sessionid` cookie.
   Django rotates the CSRF token on login, so the client must read `csrftoken` again afterwards.
3. `GET /api/auth/me` returns the signed-in user and role.
4. `POST /api/auth/logout` ends the session.

Login is rate-limited per username (`LOGIN_USER_RATE`, default `10/min`) and loosely per IP (`LOGIN_IP_RATE`).

## Modules

| App | Endpoints | Who can use it |
| --- | --- | --- |
| accounts | `/api/auth/*` | Everyone (login); signed-in users (me, logout) |
| academics | `/api/academics/classes`, `rooms`, `subjects`, `students`, `teachers` | Read: signed in. Write: admin, principal. Students list: staff only |
| timetable | `GET /api/timetable/`, `POST /api/timetable/generate` (Celery job, 202) | Students see their class, teachers their periods, staff all |
| attendance | `POST /api/attendance/sessions`, `PUT /api/attendance/sessions/<id>/marks`, `GET /api/attendance/me/summary` | Teachers mark only subjects they teach; admin and principal mark any |
| exams | `/api/exams/`, `subjects`, `subjects/<id>/marks`, `<id>/seating` (Celery job, 202) | Staff manage exams; subject teacher enters marks; students see their own seat |
| exams (workspace) | `/api/exam-workspace/*`, `/api/exam-management/*` | Exam office plans exams; HOD picks free faculty (checked against the live timetable); invigilators show a QR and mark their room; floor attender scans; students see their seat |
| campus | `/api/blueprint/*`, `/api/hostel/*`, `/api/gate-pass/*`, `/api/announcements`, `/api/calendar`, `/api/sms/*`, `/api/floor-issues`, `/api/fee/*`, `/api/notifications/*`, `/api/workspace/academics` | Blueprint: admin, principal (wardens edit hostels). Hostel and gate pass: wardens, head warden decides. Fee: admin, principal, office staff; students see their own |
| qpaper | `/api/qpaper/*` (papers, own questions, read-only question banks, previous year papers, PDF jobs) | Admin, principal, HOD and teachers only (`QuestionPaperStaff`) |

Schema: `/api/schema/` (OpenAPI). Interactive docs: `/api/docs/`. The client generates its typed
API from the schema.

## Background jobs

Timetable generation and exam seating run inline in the web service when `REDIS_URL` is empty. This is the
free-tier setup: Render has no free background worker. When you move to a paid plan, set `REDIS_URL`, add a
Celery worker (`celery -A config worker`), and the same tasks run there instead.

The timetable engine (`apps/workers/engines/timetable.py`) and the seating engine
(`apps/workers/engines/exam_allocation.py`) are pure Python with no database access, so they are
unit-tested directly.

## Sizing for about 300 students at once (free tier)

| Limit | Free tier | What the code does about it |
| --- | --- | --- |
| Render web service | 512 MB RAM, 0.1 CPU, sleeps after 15 min idle | 2 gunicorn workers with 8 threads, recycled every 1,000 requests. Keep it awake with a 5-minute uptime monitor on `/api/health` |
| Render instance hours | 750 per month | One service running 24/7 uses about 744 hours. Do not add a second free service |
| Supabase database | 500 MB, pauses after a week of low activity | Lean schema: no `created_at` on the attendance table, and indexes on every foreign key. The uptime monitor also keeps the database active |
| Supabase connections | 200 through the pooler | Pooled connections (`DB_CONN_MAX_AGE=60`, health checks on) |
| Vercel Hobby | Personal, non-commercial use only | A college ERP is probably commercial. Plan for Pro |

Reads are cheap and short-lived. The timetable is cached for 60 seconds per class, and every list is paginated
to 25 rows (50 at most). Attendance and marks are saved in one bulk upsert per class, so two staff saving at the
same moment cannot create duplicate rows. A second lecture for the same class, date and period returns 409 instead
of a server error.

Login is limited per username (`LOGIN_USER_RATE`, 10 per minute) and loosely per IP (`LOGIN_IP_RATE`, 300 per
minute). A per-IP limit alone would lock out a whole classroom behind one campus connection. Sessions last 30 days,
so students log in once per term, not per period.

**The main risk is the first-day login rush.** Password hashing is deliberately slow, and on 0.1 CPU, 300 logins
at the same moment will queue. Stagger the first logins (for example, by class) and let the sessions last.

## Load test

`backend/loadtest/students-300.js` simulates 300 students, each logged in as `stuN` and reading the timetable, attendance
summary and exams every 10 to 20 seconds. It ramps up over a minute, holds for five minutes, and fails the run
if more than 1% of requests fail or the 95th percentile is over 800 ms.

```bash
python manage.py seed_load_test --students 300 --password "Load-Test-Pass1"   # on a test database only
k6 run -e BASE_URL=https://manchester-api.onrender.com -e LOAD_PASSWORD="Load-Test-Pass1" backend/loadtest/students-300.js
```

Run it on a staging copy before exam week, and note the results. Load tests on free hosting show what the free
tier can take. They do not guarantee no defects, and they do not replace a rehearsal of the real exam day.

## Deployment (free tier)

`render.yaml` defines a single free web service in Singapore, beside the Supabase project. Secrets go in the
Render dashboard, never in git. Frontend: Vercel with `VITE_API_URL` set to the Render address.

Before the first real use:
- Apply `database/schema.sql` to the Supabase project, then run `setup_college` for the admin.
- Set a 5-minute uptime monitor on `https://<api>/api/health`.
- Run `python manage.py clearsessions` now and then, so expired sessions do not fill the database.
- Confirm Supabase backups (on the free tier there are none, so export the data regularly).

## Not yet ported

The exam and campus modules from the `chandrakala` branch are in (see `sql/exam_campus_modules.sql` for the
Supabase tables). Still open there: student and parent self-service for outpass and hostel, parents linked to
their children (for seating and fee), a real SMS gateway (sending is logged only), and Parent Connect calls.

These modules from the Manchester Express code are still to be ported: OMR and OCR, face matching (pending the
consent decision), hostel and outpass, admissions, counselling, discipline, SMS and push notifications, Parent
Connect, report cards, and the remaining roles (principal, HOD, floor attender, warden, gate staff, parent).

cd E:\erp-academics\backend

# Create the virtual environment once (skip if .venv already exists)
# python -m venv .venv
# pip install -r requirements.txt -r requirements-dev.txt

superadmin / EoF0qeUULBxTkp