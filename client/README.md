# Manchester Campus ERP client

React 19 and TypeScript, built with Vite and Tailwind CSS v4, the same stack as the Demo ERP client.
It talks only to the Django API in `../backend`.

## Run locally

Start the backend first (see `../README.md`), then:

```bash
npm install
npm run dev          # http://localhost:3000, /api is proxied to http://127.0.0.1:8000
```

## Build

```bash
npm run build        # type-check and production build
npm run lint
```

## Production

Set `VITE_API_URL` to the Render API address (for example `https://api.example.com`) before building on
Vercel. The API must list this site's origin in `CORS_ALLOWED_ORIGINS`.

## Screens

| Screen | Roles |
| --- | --- |
| Login | Everyone |
| Timetable (grid by period and day; staff can rebuild it) | Everyone; admin and principal rebuild |
| Mark attendance (open a lecture, mark each student) | Admin, principal, teacher |
| My attendance (per-subject percentage) | Student |
| Exams (create exams, enter marks, allocate and view seats) | Everyone sees exams; admin and principal manage; teachers enter marks for their subjects |

The client hides screens by role for convenience only. The server enforces every permission.
