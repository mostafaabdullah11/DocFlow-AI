import http from 'k6/http';
import { check, fail, sleep } from 'k6';
import { Trend, Counter } from 'k6/metrics';
import { call } from './common.js';
const files = [
  {name:'d1_04_invoice_t3.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_04_invoice_t3.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d1_05_invoice_t4.png',data:open('../../ai-eval/datasets/D1/documents/d1_05_invoice_t4.png','b'),mime:'image/png',tag:'scanned'},
  {name:'d1_08_invoice_t7.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_08_invoice_t7.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d1_13_invoice_t2.jpg',data:open('../../ai-eval/datasets/D1/documents/d1_13_invoice_t2.jpg','b'),mime:'image/jpeg',tag:'scanned'},
  {name:'d1_17_invoice_t6.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_17_invoice_t6.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d1_01_invoice_t0.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_01_invoice_t0.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_02_invoice_t1.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_02_invoice_t1.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_07_invoice_t6.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_07_invoice_t6.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_10_invoice_t9.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_10_invoice_t9.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_11_invoice_t0.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_11_invoice_t0.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_14_invoice_t3.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_14_invoice_t3.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_16_invoice_t5.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_16_invoice_t5.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_19_invoice_t8.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_19_invoice_t8.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_20_invoice_t9.pdf',data:open('../../ai-eval/datasets/D1/documents/d1_20_invoice_t9.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d1_22_invoice_t1.png',data:open('../../ai-eval/datasets/D1/documents/d1_22_invoice_t1.png','b'),mime:'image/png',tag:'scanned'},
  {name:'d2_02_ar_invoice_t1.jpg',data:open('../../ai-eval/datasets/D2/documents/d2_02_ar_invoice_t1.jpg','b'),mime:'image/jpeg',tag:'scanned'},
  {name:'d2_07_ar_invoice_t6.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_07_ar_invoice_t6.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d2_10_ar_invoice_t9.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_10_ar_invoice_t9.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d2_13_ar_invoice_t2.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_13_ar_invoice_t2.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d2_19_ar_invoice_t8.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_19_ar_invoice_t8.pdf','b'),mime:'application/pdf',tag:'scanned'},
  {name:'d2_01_ar_invoice_t0.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_01_ar_invoice_t0.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_03_ar_invoice_t2.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_03_ar_invoice_t2.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_05_ar_invoice_t4.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_05_ar_invoice_t4.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_06_ar_invoice_t5.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_06_ar_invoice_t5.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_09_ar_invoice_t8.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_09_ar_invoice_t8.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_11_ar_invoice_t0.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_11_ar_invoice_t0.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_14_ar_invoice_t3.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_14_ar_invoice_t3.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_15_ar_invoice_t4.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_15_ar_invoice_t4.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_17_ar_invoice_t6.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_17_ar_invoice_t6.pdf','b'),mime:'application/pdf',tag:'searchable'},
  {name:'d2_18_ar_invoice_t7.pdf',data:open('../../ai-eval/datasets/D2/documents/d2_18_ar_invoice_t7.pdf','b'),mime:'application/pdf',tag:'searchable'},
];
const processed = new Counter('qa_processed');
const elapsed = new Trend('qa_upload_to_review_ms',true);
export const options = {scenarios:{burst:{executor:'per-vu-iterations',vus:30,iterations:1,maxDuration:'10m',gracefulStop:'0s'}},thresholds:{qa_processed:['count==30'],checks:['rate==1'],non_4xx_errors:['rate<0.01'],'qa_upload_to_review_ms{kind:searchable}':['p(95)<=5000'],'qa_upload_to_review_ms{kind:scanned}':['p(95)<=20000']}};
export default function () {
  const f = files[(__VU-1)%files.length];
  const tokens=JSON.parse(__ENV.QA_BURST_TOKENS_JSON || '[]');
  if (!tokens[__VU-1]) fail('Provide a short-lived token per dedicated staging VU, issued before burst');
  const h={Authorization:'Bearer '+tokens[__VU-1]};
  const start=Date.now();
  const upload=call('POST','/documents',{document_type:'INVOICE',file:http.file(f.data,`${__VU}-${f.name}`,f.mime)},[201],'upload',h);
  const id=upload.json('document_id');
  if (!id) fail('Missing document ID');
  while (Date.now()-start<590000) {
    const r=call('GET','/documents/'+id+'/status',null,[200],'status',h);
    const status=r.json('status');
    if (status==='PENDING_REVIEW') { processed.add(1); elapsed.add(Date.now()-start,{kind:f.tag}); return; }
    if (!['UPLOADED','PROCESSING'].includes(status)) fail('Unexpected terminal state: '+status);
    sleep(1);
  }
  check(false,{'document finished within deadline':v=>v});
  fail('Document not processed in time');
}
