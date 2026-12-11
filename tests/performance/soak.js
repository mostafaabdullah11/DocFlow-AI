import { sleep } from 'k6';
import { mixedRead, readThresholds } from './common.js';
export const options = {vus:5,duration:'60m',thresholds:{...readThresholds,non_4xx_errors:['rate==0']}};
export default function () { mixedRead(); sleep(1); }
// M5 must capture container working-set memory before/after + trend; <=10% growth.
