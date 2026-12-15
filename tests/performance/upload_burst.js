// QA-02-F upload burst: 30 documents (EN/AR, text PDFs, scans, photos) uploaded
// at once; every one must leave processing within 10 minutes and none may be lost.
//
//   k6 run -e BASE_URL=... -e QA_EMAIL=... -e QA_PASSWORD=... tests/performance/upload_burst.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';
import { BASE_URL, login, requireEnv } from './lib.js';

const SOURCES = [
  'invoice_alt_layout_03.pdf', 'invoice_discount_04.pdf', 'invoice_european_06.pdf',
  'invoice_jpg_clear_12.jpg', 'invoice_jpg_lowq_13.jpg', 'invoice_multiline_05.pdf',
  'invoice_noisy_09.pdf', 'invoice_png_clear_11.png', 'invoice_png_lowq_14.png',
  'invoice_with_items_01.pdf',
];
const ARABIC = (__ENV.ARABIC_FILES || '').split(',').filter(Boolean); // e.g. D2 test documents
const FILES = [...SOURCES.map((n) => `../../ai-eval/documents/${n}`), ...ARABIC];
const CONTENT = FILES.map((path) => ({ name: path.split('/').pop(), bytes: open(path, 'b') }));
const MIME = { pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg' };

const processed = new Counter('documents_processed');
const lost = new Counter('documents_lost');
const timeToDone = new Trend('time_to_processed_ms', true);

export const options = {
  scenarios: { burst: { executor: 'per-vu-iterations', vus: 30, iterations: 1, maxDuration: '12m' } },
  thresholds: {
    documents_lost: ['count==0'],
    documents_processed: ['count==30'],
    time_to_processed_ms: ['max<600000'],
  },
};

export function setup() {
  requireEnv();
  return { headers: login() };
}

export default function ({ headers }) {
  const file = CONTENT[(__VU - 1) % CONTENT.length];
  const ext = file.name.split('.').pop().toLowerCase();
  const started = Date.now();
  const res = http.post(`${BASE_URL}/documents`, {
    document_type: 'INVOICE',
    file: http.file(file.bytes, `burst-${__VU}-${file.name}`, MIME[ext]),
  }, { headers, tags: { name: 'POST /documents' } });
  if (!check(res, { 'upload 201': (r) => r.status === 201 })) { lost.add(1); return; }
  const id = res.json().document_id;
  while (Date.now() - started < 600000) {
    const status = http.get(`${BASE_URL}/documents/${id}`, { headers, tags: { name: 'GET /documents/{id}' } });
    const body = status.json() || {};
    if (status.status === 200 && !['UPLOADED', 'PROCESSING'].includes(body.status)) {
      processed.add(1);
      timeToDone.add(Date.now() - started);
      return;
    }
    sleep(5);
  }
  lost.add(1);
}
