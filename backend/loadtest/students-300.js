// Load test: 300 students, each signed in as stuN, using the timetable, attendance summary and exams.
// Seed the accounts first:  python manage.py seed_load_test --students 300 --password "<password>"
// Run:  k6 run -e BASE_URL=https://manchester-api.onrender.com -e LOAD_PASSWORD="<password>" k6/students-300.js
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const PASSWORD = __ENV.LOAD_PASSWORD;

export const options = {
  stages: [
    { duration: '1m', target: 300 }, // ramp up as students arrive
    { duration: '5m', target: 300 }, // hold at 300 concurrent students
    { duration: '30s', target: 0 }
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{name:timetable}': ['p(95)<800'],
    'http_req_duration{name:summary}': ['p(95)<800'],
    'http_req_duration{name:login}': ['p(95)<3000']
  }
};

function csrfToken(jar) {
  const cookies = jar.cookiesForURL(BASE);
  return cookies.csrftoken ? cookies.csrftoken[0] : '';
}

export default function () {
  const jar = http.cookieJar();
  http.get(`${BASE}/api/auth/csrf`, { jar, tags: { name: 'csrf' } });
  const login = http.post(
    `${BASE}/api/auth/login`,
    JSON.stringify({ username: `stu${__VU}`, password: PASSWORD }),
    { jar, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken(jar) }, tags: { name: 'login' } }
  );
  if (!check(login, { 'logged in': (r) => r.status === 200 })) {
    sleep(5);
    return;
  }

  for (let i = 0; i < 10; i++) {
    const timetable = http.get(`${BASE}/api/timetable/`, { jar, tags: { name: 'timetable' } });
    check(timetable, { 'timetable ok': (r) => r.status === 200 });

    const summary = http.get(`${BASE}/api/attendance/me/summary`, { jar, tags: { name: 'summary' } });
    check(summary, { 'summary ok': (r) => r.status === 200 });

    const exams = http.get(`${BASE}/api/exams/`, { jar, tags: { name: 'exams' } });
    check(exams, { 'exams ok': (r) => r.status === 200 });

    sleep(10 + Math.random() * 10); // students check every 10 to 20 seconds, not continuously
  }
}
