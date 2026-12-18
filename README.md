# Demo ERP — Campus Management

Campus management for Demo ERP: attendance, timetable, exams and board marks, hostel and outpass,
admissions, calendar, leaderboard, notices, and Parent Connect (parent and student voice calls).
Installable as a PWA with push notifications.

## Stack

- Client: React 19, TypeScript, Vite, Tailwind CSS v4 (`client/`)
- API: Django 5 and Django REST Framework (`backend/`), cookie sessions with CSRF protection
- Database: PostgreSQL (Supabase), or a local SQLite file in development
- Hosting: Vercel for the client, Render for the API (`render.yaml`)

## Setup

Backend (port 8000):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp ../.env.example .env                                  # set DJANGO_SECRET_KEY and DATABASE_URL
python manage.py migrate
python manage.py createsuperuser                         # the first admin; role ADMIN
python manage.py runserver 8000
```

Client (port 3000, proxies `/api` to port 8000):

```bash
cd client
npm install
npm run dev
```

The app starts empty. Sign in as the admin you created, then add branches, classes, staff and students
from the screens.

## Client scripts

| Script | Purpose |
| --- | --- |
| `npm run dev` | Dev server with API proxy |
| `npm run build` | Type-check and production build |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | oxlint (React, TypeScript, jsx-a11y rules) |
| `npm run format` / `format:check` | Prettier |

## Environment variables

Backend: see `.env.example` (`DJANGO_SECRET_KEY`, `DATABASE_URL`, and for production `DJANGO_ALLOWED_HOSTS`,
`CORS_ALLOWED_ORIGINS`, `COOKIE_DOMAIN`). Optional VAPID keys enable push notifications.

Client build (optional): `VITE_API_URL` (API address when it is not on the same origin),
`VITE_DEV_API_PROXY` (dev proxy target, default `http://127.0.0.1:8000`), `VITE_SITE_URL` (SEO tags),
`VITE_ORG_PHONE`, `VITE_ORG_ADDRESS`, `VITE_ORG_SOCIAL`.

## Structure

```
client/src
  academic/     role-based screens (students, staff, classes, exams, hostel, parent connect)
  components/   shared UI (navbar, sidebar, call overlay, error boundaries)
  context/      auth and brand state
  pages/        standalone pages and modules
  services/     API client
  utils/        helpers (rbac, portraits, effects)
  sw.ts         service worker (precache, push, image cache)
backend
  config/       Django settings (base, dev, prod, test), URLs
  apps/         accounts, academics, attendance, campus, exams, core, common, workers
  tests/        pytest suite
k6/             load test for exam day
```

## Deployment

Push to `main`. Vercel builds `client/`; Render runs the API from `backend/` using `render.yaml`.
Run `python manage.py migrate` after each deploy that adds migrations.
hi from chandrakala

