import http from 'k6/http';
import { check, fail } from 'k6';
import { Rate } from 'k6/metrics';

export const errors = new Rate('non_4xx_errors');
const base = (__ENV.QA_BASE_URL || '').replace(/\/$/, '');
// Explicit staging-only opt-in and exact origin approved by M5; never use prod.
if (__ENV.QA_STAGING_APPROVED !== '1' || !/^https:\/\/[^/?#]+$/.test(base) || base !== __ENV.QA_APPROVED_STAGING_ORIGIN) {
  throw new Error('Use an explicitly approved disposable HTTPS staging origin only');
}
export const origin = base;
let token, expires = 0;
export function call(method, path, body, expected, tag, headers = {}) {
  if (!path.startsWith('/') || path.startsWith('//')) fail('Relative API path required');
  const r = http.request(method, origin + path, body, {headers, redirects: 0, tags: {name:tag, qa_route:tag}});
  errors.add(r.status === 0 || r.status >= 500);
  if (!check(r, {[tag + ' expected HTTP status']: x => expected.includes(x.status)})) fail(tag + ' unexpected status ' + r.status);
  return r;
}
export function authHeaders() {
  // One dedicated account per VU, no real accounts; reauthenticate before 15m expiry.
  if (!token || Date.now() >= expires) {
    const accounts = JSON.parse(__ENV.QA_ACCOUNTS_JSON || '[]');
    const account = accounts[__VU-1];
    if (!account || !account.email || !account.password) fail('Missing dedicated QA VU account');
    const r = call('POST','/auth/login',JSON.stringify({email:account.email,password:account.password}),[200],'login',{'Content-Type':'application/json'});
    token = r.json('access_token');
    if (!token) fail('Use designated non-MFA smoke accounts or agreed staging auth fixture');
    expires = Date.now()+10*60*1000;
  }
  return {Authorization:'Bearer '+token};
}
export function read(path, tag) { return call('GET',path,null,[200],tag,authHeaders()); }
export function mixedRead() {
  const id = __ENV.QA_DOCUMENT_ID;
  if (!id || !/^[0-9a-f-]{36}$/i.test(id)) fail('Provide a fictional seeded document UUID');
  read('/documents?search=QA','list');
  read('/documents/'+id,'detail');
  read('/documents/'+id+'/evidence','evidence');
  read('/dashboard','dashboard');
  read('/analytics/overview','analytics');
  call('POST','/copilot/query',JSON.stringify({question:'Total spend in January 2026 in EGP'}),[200],'copilot', {...authHeaders(),'Content-Type':'application/json'});
}
export const readThresholds = {
  non_4xx_errors:['rate<0.01'], checks:['rate==1'],
  'http_req_duration{qa_route:list}':['p(95)<500'],
  'http_req_duration{qa_route:detail}':['p(95)<500'],
  'http_req_duration{qa_route:dashboard}':['p(95)<500'],
  'http_req_duration{qa_route:copilot}':['p(95)<1500'],
};
