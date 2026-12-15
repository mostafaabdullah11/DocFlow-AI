// Shared helpers for the QA-02-F k6 scripts.
//
// Environment (never commit real values):
//   BASE_URL      API origin, e.g. https://staging.example/api   (required)
//   QA_EMAIL      a MANAGER or EMPLOYEE account of the load-test company
//   QA_PASSWORD   its password
// Use a dedicated load-test company on staging. These accounts sign in with a
// password only (no TOTP), so the scripts never handle MFA secrets.
import http from 'k6/http';
import { check, fail } from 'k6';

export const BASE_URL = (__ENV.BASE_URL || '').replace(/\/$/, '');

export function requireEnv() {
  for (const name of ['BASE_URL', 'QA_EMAIL', 'QA_PASSWORD']) {
    if (!__ENV[name]) fail(`${name} is not set`);
  }
}

export function login() {
  const res = http.post(`${BASE_URL}/auth/login`,
    JSON.stringify({ email: __ENV.QA_EMAIL, password: __ENV.QA_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' }, tags: { name: 'POST /auth/login' } });
  check(res, { 'login 200': (r) => r.status === 200 });
  const body = res.json();
  if (!body || !body.access_token) fail('login did not return an access token (MFA account?)');
  return { Authorization: `Bearer ${body.access_token}` };
}

export function get(path, headers, name) {
  const res = http.get(`${BASE_URL}${path}`, { headers, tags: { name: name || `GET ${path}`, kind: 'read' } });
  check(res, { [`${name || path} 2xx`]: (r) => r.status >= 200 && r.status < 300 });
  return res;
}
