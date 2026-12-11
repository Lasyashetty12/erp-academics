# SIR MV Campus ERP (Django backend)

Campus management API for SIR MV PU College, rebuilt on the same stack as the Demo ERP:
Django 5 and Django REST Framework (`backend/`), Celery with Redis for background jobs, Supabase
Postgres in production, and Cloudflare R2 for files. The React client (Vite, TypeScript on Vercel)
is not part of this repository yet.

This repository covers the first modules in the order of work: project setup, authentication,
academics (classes, subjects, students, teachers, rooms), timetable with its generator, attendance,
and exams with seating allocation and marks entry.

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

## Run the tests

```bash
pytest
```

The tests use their own settings and a temporary database. They never touch the shared database.

## Authentication

Sessions are httpOnly cookies. Every unsafe request (POST, PUT, DELETE) must send the CSRF token in the
`X-CSRFToken` header.

1. `GET /api/auth/csrf` sets the `csrftoken` cookie.
2. `POST /api/auth/login` with `{"username", "password"}` sets the `sessionid` cookie.
   Django rotates the CSRF token on login, so the client must read `csrftoken` again afterwards.
3. `GET /api/auth/me` returns the signed-in user and role.
4. `POST /api/auth/logout` ends the session.

Login is rate-limited (`LOGIN_RATE`, default `10/min`).

## Modules

| App | Endpoints | Who can use it |
| --- | --- | --- |
| accounts | `/api/auth/*` | Everyone (login); signed-in users (me, logout) |
| academics | `/api/academics/classes`, `rooms`, `subjects`, `students`, `teachers` | Read: signed in. Write: admin, principal. Students list: staff only |
| timetable | `GET /api/timetable/`, `POST /api/timetable/generate` (Celery job, 202) | Students see their class, teachers their periods, staff all |
| attendance | `POST /api/attendance/sessions`, `PUT /api/attendance/sessions/<id>/marks`, `GET /api/attendance/me/summary` | Teachers mark only subjects they teach; admin and principal mark any |
| exams | `/api/exams/`, `subjects`, `subjects/<id>/marks`, `<id>/seating` (Celery job, 202) | Staff manage exams; subject teacher enters marks; students see their own seat |

Schema: `/api/schema/` (OpenAPI). Interactive docs: `/api/docs/`. The client generates its typed
API from the schema.

## Background jobs

Timetable generation and exam seating run in Celery. In development, with `REDIS_URL` empty, jobs run
inline so no worker is needed. In production they run in the `sirmv-celery` worker.

The timetable engine (`apps/workers/engines/timetable.py`) and the seating engine
(`apps/workers/engines/exam_allocation.py`) are pure Python with no database access, so they are
unit-tested directly.

## Deployment

`render.yaml` defines the Redis instance, the regular API, the peak API, and the Celery worker, all in
Singapore beside the Supabase database. Secrets are entered in the Render dashboard, never committed.

Before the first exam:
- Load test the peak service on staging (`k6`).
- Scale `sirmv-api-peak` to 2 or more instances for the exam window, then back down.
- Confirm Supabase backups and test one restore.

## Not yet ported

These modules from the SIR MV Express code are still to be ported: OMR and OCR (OpenCV, Tesseract or
PaddleOCR in the worker), face matching (pending the consent decision), hostel and outpass, admissions,
counselling, discipline, SMS and push notifications, Parent Connect, report cards, and the remaining
roles (principal, HOD, floor attender, warden, gate staff, parent).
