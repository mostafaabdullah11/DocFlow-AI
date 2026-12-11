import { sleep } from 'k6';
import { mixedRead, readThresholds } from './common.js';
export const options = {vus:20,duration:'10m',thresholds:readThresholds};
export default function () { mixedRead(); sleep(1); }
