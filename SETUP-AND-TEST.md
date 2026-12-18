# Joel + Chandrakala integrated build: setup and test guide

This is the `merge-chandrakala` branch: `merge-joel` (Joel's people, classes, students, admissions, batches,
timetable) with all of Chandrakala's exam and campus modules added on top, running on one backend and one database.

Nothing has been pushed to GitHub, migrated on Supabase or deployed yet.

## What is in it

| Module | Screen | Backend |
| --- | --- | --- |
| Exam management | Set up exam (classes, rooms from the Blueprint, seating, ask HODs), Live exam, Halls | `/api/exam-workspace/*` |
| Invigilator requests (HOD) | Duty requests: only faculty who are free in the **live timetable** are offered | `/api/exam-workspace/requests/<id>/assign` |
| My exam duty (teacher, HOD) | Duties with a 30-second QR code and room attendance marking | `/api/exam-management/my-duties`, `/sessions/<id>/attendance` |
| Invigilation scanner (exam office, floor attender) | Scan the invigilator's QR to mark them present | `/api/exam-management/invigilation-scan` |
| Exam seating (student) | Own room, bench and seat | `/api/exam-management/my-seating` |
| Blueprint | College and hostel campuses with floors, rooms, benches, beds | `/api/blueprint/campuses` |
| Hostel | Blocks, Requests, Room Shuffle (saved), Outpass, Records (allot and vacate beds) | `/api/hostel/*` |
| Gate pass | Outpass list and new outpass; head warden approves | `/api/gate-pass/outpasses` |
| SMS | Workflows, manual send, history (logged only, no gateway yet) | `/api/sms/*` |
| Notice board | Role-targeted announcements | `/api/announcements` |
| Fee | Office: fee setting and collection with receipts. Student: own fee and receipts | `/api/fee/*` |
| College calendar | Events; every saved exam appears here automatically | `/api/calendar` |
| Reported issues | Report, forward and close floor issues with photos | `/api/floor-issues` |
| Top-bar bell | HODs are told about duty requests, teachers about their duties | `/api/notifications/*` |

### How the two sides are connected

- **Timetable to exams:** when a HOD picks invigilators, anyone with a lecture during the exam (from the live
  timetable and its real period times) is refused. Lectures of the classes writing the exam are cancelled, so
  their teachers are free.
- **Blueprint to timetable and exams:** the college rooms you draw in Blueprint are the same rooms the timetable
  generator and the exam seating use.
- **Students to hostel:** a student marked as a hostel resident gets a free bed in a hostel of their gender
  automatically, and loses it when they stop being a resident.
- **Exams to calendar:** saving an exam adds it to the college calendar; deleting it removes it.

## Run it on your computer (local SQLite, no Supabase needed)

Needs Python 3.12+ and Node 20+.

```bash
# backend
cd backend
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp ../.env.example .env                # set DJANGO_SECRET_KEY; keep DATABASE_URL empty
python manage.py migrate
python manage.py seed_attendance_demo  # test classes, 330 students, 55 staff, rooms, periods
python manage.py seed_demo_roles --password "Demo@12345"
python manage.py runserver 8000
```

```bash
# client (second terminal)
cd client
npm ci
npm run dev                            # http://localhost:3000
```

Every demo login uses the password you gave above:

| Login | Role | Try |
| --- | --- | --- |
| `demo_admin` | Admin | Blueprint, Exam management, Hostel, Fee, SMS, Calendar |
| `demo_exam` | Exam office | Set up an exam, Invigilation scanner |
| `demo_hod` | HOD | Duty requests, My exam duties |
| `demo_faculty` | Teacher | My exam duties, Notice board |
| `demo_warden` / `demo_headwarden` | Warden / head warden | Hostel, Room shuffle, Records, Gate pass (head warden approves) |
| `demo_floor` | Floor attender | Invigilation scanner, Reported issues |
| `demo_gate` | Gate security | Gate pass list |
| `demo_staff` | Office staff | Fee collection |
| `demo_student` | Student | Exam seating, My fee, Notice board |

Set `VITE_DEMO_LOGIN=1` in `client/.env` to get one-click buttons for these on the login page.

### A quick test path

1. `demo_admin` > **Blueprint**: add a college campus with your rooms (benches and seats per bench), and a boys
   and a girls hostel with rooms and beds. In **Students**, set a few students to hostel resident and watch them
   get beds in **Hostel > Records**.
2. Build a timetable in **Timetable generator** (or use the one you have).
3. `demo_exam` > **Exam management > Set up exam**: pick classes, rooms, seating, then **Save and send to HODs**.
   The exam shows on the **College calendar**.
4. As a HOD (or admin) > **Duty requests**: only free faculty are listed. Assign them. The teacher gets a bell
   notification and sees the duty in **My exam duties**, with a QR code from one hour before the exam.
5. `demo_floor` > **Invigilation scanner**: scan the QR. The teacher marks their room's attendance, and the
   **Live exam** view fills in present, absent and on leave.
6. `demo_admin` > **Fee > Fee setting**: add a fee for 11th. **Collect fee**: pick a section and a student and
   save a receipt. Log in as that student to see it.

### Tests

```bash
cd backend && pytest          # 126 tests, including 38 for these modules
cd client && npx tsc -p tsconfig.app.json --noEmit && npm run build
```

## Supabase (only when you approve)

The Supabase database is built from SQL, not `manage.py migrate`. Run `sql/exam_campus_modules.sql` once in the
Supabase SQL editor. It only adds 23 new tables (with row-level security on) and records the migrations; it does
not change existing tables or data. It was checked on a local PostgreSQL 16: after running it, Django reports
every migration as applied and all the new endpoints work.

## Choices made and what is still open

- **Fee** had no backend on either branch (the old screen was a static mock), so the fee module is new: fee heads
  per standard, optionally per batch or for hostel residents only, with payments and receipts.
- **SMS** sending is recorded in the SMS history only. No SMS gateway is connected yet.
- **Outpass OTP** in the new-outpass form is still the on-screen demo code; the outpass itself is saved on the server.
- **Not built yet:** student and parent self-service screens for outpass and hostel (those tiles are hidden for
  them), parents linked to their children (so the parent exam seating and fee tiles are hidden), and Parent Connect
  calls (this was already missing on `merge-joel`).
- The older `exam_workspace` app from the earlier zip was used as a reference only; its tables are not used.
- No screen logic was rewritten. Chandrakala's screens are copied as they are, except for: the ui import path,
  the room shuffle now saving the new beds, and the exam screen reading real attendance instead of sample marks.
