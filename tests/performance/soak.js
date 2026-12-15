// QA-02-F soak: 5 virtual users for 60 minutes, no errors.
// Memory growth (≤ 10 %) is read from the container metrics dashboard
// (devops monitoring) at the start and end of the run and recorded in
// docs/testing/performance-report.md.
//
//   k6 run -e BASE_URL=... -e QA_EMAIL=... -e QA_PASSWORD=... tests/performance/soak.js
import { sleep } from 'k6';
import { get, login, requireEnv } from './lib.js';

export const options = {
  scenarios: { soak: { executor: 'constant-vus', vus: 5, duration: __ENV.DURATION || '60m' } },
  thresholds: { http_req_failed: ['rate==0'], 'http_req_duration{kind:read}': ['p(95)<500'] },
};

export function setup() {
  requireEnv();
}

let headers = null;
let signedInAt = 0;

export default function () {
  // Access tokens live 15 minutes; sign in again before they expire.
  if (!headers || Date.now() - signedInAt > 10 * 60 * 1000) {
    headers = login();
    signedInAt = Date.now();
  }
  get('/documents?page=1&size=20', headers, 'GET /documents');
  get('/dashboard/v2', headers, 'GET /dashboard/v2');
  get('/notifications/unread-count', headers, 'GET /notifications/unread-count');
  sleep(2);
}
