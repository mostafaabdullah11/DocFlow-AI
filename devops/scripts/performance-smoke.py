#!/usr/bin/env python3
"""Bounded, read-only HTTP readiness benchmark. Defaults to local only."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import statistics
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen


def request(url: str, timeout: float):
    t0 = time.perf_counter()
    try:
        with urlopen(url, timeout=timeout) as response:
            status = response.status
            response.read(4096)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        return time.perf_counter() - t0, False, str(error)
    return time.perf_counter() - t0, status == 200, str(status)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', default='http://127.0.0.1:8001/ready')
    p.add_argument('--requests', type=int, default=30)
    p.add_argument('--concurrency', type=int, default=3)
    p.add_argument('--timeout', type=float, default=5)
    p.add_argument('--allow-remote', action='store_true', help='Only for owned/authorized systems')
    args = p.parse_args()
    parsed = urlparse(args.url)
    if parsed.scheme not in ('http', 'https') or parsed.path not in ('/ready', '/api/ready'):
        p.error('Only /ready or /api/ready HTTP(S) URLs are allowed')
    if parsed.hostname not in ('localhost', '127.0.0.1', '::1') and not args.allow_remote:
        p.error('Remote testing requires --allow-remote and authorization')
    if not 1 <= args.requests <= 200 or not 1 <= args.concurrency <= 10 or not 0 < args.timeout <= 30:
        p.error('Requests 1-200, concurrency 1-10, timeout 0-30')
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(request, args.url, args.timeout) for _ in range(args.requests)]
        results = [f.result() for f in as_completed(futures)]
    wall = time.perf_counter() - start
    times = sorted(r[0] * 1000 for r in results)
    passed = sum(r[1] for r in results)
    p95 = times[math.ceil(len(times) * .95) - 1]
    print(f'URL: {args.url}\nSuccess: {passed}/{len(results)}')
    print(f'Median: {statistics.median(times):.1f} ms; p95: {p95:.1f} ms; Throughput: {len(results)/wall:.2f} requests/s')
    if passed != len(results):
        print('Failure examples:', [r[2] for r in results if not r[1]][:3])
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
