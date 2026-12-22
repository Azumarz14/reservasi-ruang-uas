import http from 'k6/http';
import { check, sleep } from 'k6';

// Jalankan via Docker (lihat README). BASE_URL mengarah ke Nginx di app-net.
const BASE = __ENV.BASE_URL || 'http://nginx';
const JSON_H = { headers: { 'Content-Type': 'application/json' } };

// 409 (bentrok jadwal) adalah respons valid, bukan error.
http.setResponseCallback(http.expectedStatuses(200, 201, 409));

export const options = {
  stages: [
    { duration: '20s', target: 50 },
    { duration: '30s', target: 150 },
    { duration: '40s', target: 300 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<300'],
    http_req_failed: ['rate<0.01'],
  },
};

const pad = (n) => String(n).padStart(2, '0');

export default function () {
  const r = Math.random();
  if (r < 0.5) {
    check(http.get(`${BASE}/api/rooms`), { 'rooms 200': (x) => x.status === 200 });
  } else if (r < 0.85) {
    check(http.get(`${BASE}/api/reservations`), { 'list 200': (x) => x.status === 200 });
  } else {
    const h = Math.floor(Math.random() * 22);
    const payload = JSON.stringify({
      room_id: 1 + Math.floor(Math.random() * 6),
      borrower: `VU${__VU}`,
      nim: `${100000 + __VU}`,
      purpose: 'k6 load test',
      date: `2031-${pad(1 + Math.floor(Math.random() * 12))}-${pad(1 + Math.floor(Math.random() * 28))}`,
      start_time: `${pad(h)}:00`,
      end_time: `${pad(h + 1)}:00`,
    });
    const res = http.post(`${BASE}/api/reservations`, payload, JSON_H);
    check(res, { 'create 201/409': (x) => x.status === 201 || x.status === 409 });
  }
  sleep(0.1);
}
