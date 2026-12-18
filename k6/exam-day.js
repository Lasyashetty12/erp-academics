// k6 load test for exam-day traffic against a STAGING API (never production).
//
//   k6 run -e BASE_URL=https://api-staging.example.com -e USERNAME=loadtest-student -e PASSWORD=... k6/exam-day.js
//
// Ramps to 6,000 virtual users (the spec's 5k-6k concurrent target). Each VU logs in once, then
// polls the endpoints students/parents hit when seating and results are published.
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = (__ENV.BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const PEAK = Number(__ENV.PEAK_VUS || 6000);

export const options = {
  scenarios: {
    exam_day: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '2m', target: Math.round(PEAK / 4) },
        { duration: '3m', target: PEAK },
        { duration: '5m', target: PEAK },
        { duration: '2m', target: 0 }
      ],
      gracefulRampDown: '30s'
    }
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{endpoint:health}': ['p(95)<300'],
    'http_req_duration{endpoint:my-seating}': ['p(95)<800'],
    'http_req_duration{endpoint:me}': ['p(95)<500']
  }
};

export function setup() {
  const res = http.get(`${BASE}/api/health`);
  check(res, { 'API reachable': (r) => r.status === 200 });
}

// Per-VU state (each k6 VU runs its own copy of this module).
let loggedIn = false;
let __VU_TOKEN = '';

export default function () {
  if (!loggedIn) {
    // Mobile-style login returns tokens in the body, so VUs don't need cookie/CSRF handling.
    const res = http.post(
      `${BASE}/api/auth/login`,
      JSON.stringify({ username: __ENV.USERNAME, password: __ENV.PASSWORD }),
      { headers: { 'Content-Type': 'application/json', 'X-Client-Type': 'mobile' }, tags: { endpoint: 'login' } }
    );
    if (!check(res, { 'login ok': (r) => r.status === 200 })) {
      sleep(5);
      return;
    }
    __VU_TOKEN = res.json('token');
    loggedIn = true;
  }
  const params = (endpoint) => ({ headers: { Authorization: `Bearer ${__VU_TOKEN}` }, tags: { endpoint } });

  check(http.get(`${BASE}/api/health`, { tags: { endpoint: 'health' } }), { health: (r) => r.status === 200 });
  check(http.get(`${BASE}/api/exam-management/my-seating`, params('my-seating')), { seating: (r) => r.status === 200 });
  check(http.get(`${BASE}/api/notifications/me`, params('notifications')), { notifications: (r) => r.status === 200 });
  check(http.get(`${BASE}/api/auth/me`, params('me')), { me: (r) => r.status === 200 });
  sleep(Math.random() * 4 + 3);
}
