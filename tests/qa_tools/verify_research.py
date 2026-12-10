"""Independent, read-only verification of dataset integrity and evaluation evidence."""
import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'ai-eval/datasets'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_check():
    errors, hashes, count, newline_only = [], {}, 0, 0
    for path in sorted(DATA.glob('*/manifest.json')):
        hashes[path.parent.name] = digest(path)
        obj = json.loads(path.read_text(encoding='utf-8'))
        pairs = []
        for entry in obj.get('entries', []):
            pairs.extend([(entry['document'], entry['sha256']),
                          (entry['ground_truth'], entry['ground_truth_sha256'])])
        for block in (obj, obj.get('history', {})):
            if 'file' in block:
                pairs.append((block['file'], block['sha256']))
        for name, expected in pairs:
            target = path.parent / name
            count += 1
            if not target.is_file() or digest(target) != expected:
                errors.append(str(target.relative_to(ROOT)))
                if target.is_file() and target.suffix == '.json':
                    lf = target.read_bytes().replace(b'\r\n', b'\n')
                    if expected in {hashlib.sha256(lf).hexdigest(), hashlib.sha256(lf.replace(b'\n', b'\r\n')).hexdigest()}:
                        newline_only += 1
    return hashes, count, errors, newline_only


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--frozen', type=Path, help='Trusted IM2 manifest-hash JSON, keyed by dataset')
    p.add_argument('--snapshot', type=Path, help='Write current hashes (NOT proof of IM2 freeze)')
    p.add_argument('--sample', type=Path, help='Write 30 field predictions for blinded manual review')
    p.add_argument('--results', type=Path, default=ROOT/'ai-eval/results/final')
    p.add_argument('--reference', type=Path, help='Independent immutable H-18 results directory')
    args = p.parse_args()
    hashes, count, errors, newline_only = manifest_check()
    print(f'{len(hashes)} manifests, {count} referenced files, {len(errors)} mismatches')
    print(f'{newline_only} mismatches match after LF/CRLF conversion (diagnostic only, still mismatches)')
    for e in errors:
        print('MISMATCH', e)
    if args.snapshot:
        args.snapshot.write_text(json.dumps(hashes, indent=2)+'\n', encoding='utf-8')
    if args.frozen:
        expected = json.loads(args.frozen.read_text(encoding='utf-8'))
        for key in sorted(set(expected) | set(hashes)):
            if expected.get(key) != hashes.get(key):
                errors.append(f'IM2 manifest mismatch: {key}')
                print(errors[-1])
    else:
        print('IM2 freeze verification: NOT RUN (trusted reference required)')
    for name in ('D3', 'D8_independent'):
        print(f'{name}: '+('present; verify approved freeze and provenance' if (DATA/name/'manifest.json').exists() else 'MISSING or unmanifested'))
    if args.reference:
        names = sorted(x.name for x in args.reference.glob('rq*.json'))
        if not names or args.reference.resolve() == args.results.resolve():
            p.error('Reference must be a separate non-empty H-18 results directory')
        for name in names:
            ref = json.loads((args.reference/name).read_text(encoding='utf-8'))
            actual = args.results/name
            if not actual.exists() or json.loads(actual.read_text(encoding='utf-8')) != ref:
                errors.append(f'H-18 difference: {name}')
                print(errors[-1])
        print(f'H-18 comparison: {len(names)} JSON files (exact comparison; investigate timing differences)')
    else:
        print('H-18 reproduction comparison: NOT RUN')
    if args.sample:
        report = json.loads((args.results/'rq1_per_document.json').read_text(encoding='utf-8'))
        population = []
        for doc in report['documents']:
            if doc.get('split') not in ('test', 'independent'):
                continue
            fields = doc['profiles']['rules+ranker+calibration']['fields']
            for field, item in sorted(fields.items()):
                if item.get('pred') is not None:
                    population.append([doc['dataset'], doc['id'], field, item['pred']])
        population.sort(key=lambda x: tuple(map(str,x)))
        rows = random.Random(20261210).sample(population, 30)
        with args.sample.open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['dataset','document_id','field','prediction','reviewer_value','correct','evidence_page_bbox_verified','notes'])
            writer.writerows(row+['','','',''] for row in rows)
        print('30 predictions sampled; human review NOT RUN')
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
