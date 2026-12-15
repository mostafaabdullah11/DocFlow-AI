// QA-02-F mixed read load: 20 virtual users for 10 minutes.
// Targets (§6.12): API reads p95 < 500 ms; copilot p95 < 1.5 s; 0 % 5xx.
//
//   k6 run -e BASE_URL=... -e QA_EMAIL=... -e QA_PASSWORD=... \
//          --summary-export=perf-mixed.json tests/performance/mixed_read.js
import { sleep } from 'k6';
import http from 'k6/http';
import { BASE_URL, get, login, requireEnv } from './lib.js';

export const options = {
  scenarios: {
    mixed: { executor: 'constant-vus', vus: 20, duration: __ENV.DURATION || '10m' },
  },
  thresholds: {
    'http_req_failed': ['rate<0.01'],
    'http_req_duration{kind:read}': ['p(95)<500'],
    'http_req_duration{kind:copilot}': ['p(95)<1500'],
  },
};

export function setup() {
  requireEnv();
  return { headers: login() };
}

const QUESTIONS = [
  'How much did we spend last month?',
  'Who are my top suppliers?',
  'كم أنفقنا الشهر الماضي؟',
];

export default function ({ headers }) {
  const read = (path, name) => get(path, headers, name);
  const list = read('/documents?page=1&size=20&status=PENDING_REVIEW', 'GET /documents');
  read('/dashboard/v2', 'GET /dashboard/v2');
  read('/analytics/overview', 'GET /analytics/overview');
  const items = (list.json() || {}).items || [];
  if (items.length) {
    const pick = items[Math.floor(Math.random() * items.length)];
    const id = pick.id || pick.document_id;
    read(`/documents/${id}`, 'GET /documents/{id}');
    read(`/documents/${id}/evidence`, 'GET /documents/{id}/evidence');
  }
  http.post(`${BASE_URL}/copilot/query`,
    JSON.stringify({ question: QUESTIONS[__ITER % QUESTIONS.length] }),
    { headers: { ...headers, 'Content-Type': 'application/json' },
      tags: { name: 'POST /copilot/query', kind: 'copilot' } });
  sleep(1);
}
