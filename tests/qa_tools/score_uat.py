"""Score anonymized, completed UAT CSVs; no fabricated or default responses."""
import argparse
import csv
import statistics
from pathlib import Path


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def sus(values):
    if len(values) != 10 or any(v not in range(1, 6) for v in values):
        raise ValueError('SUS requires ten responses in 1..5')
    return 2.5 * sum(v-1 if i % 2 == 0 else 5-v for i,v in enumerate(values))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    a = p.parse_args()
    people = read(a.directory/'participants.csv')
    tasks = read(a.directory/'tasks.csv')
    study = read(a.directory/'evidence.csv')
    if len(people) < 6:
        p.error('At least six real consented participants required')
    ids = {r['participant'] for r in people}
    if len(ids) != len(people) or '' in ids or any(r['consent'] != 'yes' for r in people):
        p.error('Unique participant IDs and recorded consent required')
    roles = [r['role'] for r in people]
    if not {'OWNER','ADMIN','MANAGER','EMPLOYEE'} <= set(roles) or roles.count('MANAGER') < 2 or roles.count('EMPLOYEE') < 3:
        p.error('All four roles, two managers and three employees required (at least seven if roles are exclusive)')
    scores = [sus([int(r[f'q{i}']) for i in range(1,11)]) for r in people]
    if not tasks or any(r['participant'] not in ids or r['success'] not in ('0','1') or float(r['seconds']) < 0 for r in tasks):
        p.error('Invalid task records; record eligible tasks only')
    if {r['participant'] for r in tasks} != ids or len({(r['participant'],r['task']) for r in tasks}) != len(tasks):
        p.error('Each participant needs unique task records')
    paired = []
    for pid in sorted(ids):
        rows = sorted((r for r in study if r['participant']==pid),key=lambda r:int(r['order']))
        if len(rows) != 4 or [int(r['order']) for r in rows] != [1,2,3,4] or len({r['document'] for r in rows}) != 4:
            p.error(f'{pid}: four distinct ordered documents required')
        if ''.join(r['highlight'] for r in rows) not in ('1001','0110'):
            p.error(f'{pid}: use ABBA or BAAB')
        for r in rows:
            if float(r['seconds']) < 0 or not 0 <= int(r['errors_found']) <= int(r['seeded_errors']):
                p.error(f'{pid}: invalid study measurements')
        on=[r for r in rows if r['highlight']=='1']; off=[r for r in rows if r['highlight']=='0']
        paired.append((statistics.mean(float(r['seconds']) for r in off)-statistics.mean(float(r['seconds']) for r in on),
                       statistics.mean(int(r['errors_found']) for r in on)-statistics.mean(int(r['errors_found']) for r in off)))
    if any(r['participant'] not in ids for r in study):
        p.error('Unknown participant in study')
    success=100*sum(int(r['success']) for r in tasks)/len(tasks)
    print(f'Participants: {len(people)}; task success: {success:.2f}% ({sum(int(r["success"]) for r in tasks)}/{len(tasks)})')
    print(f'SUS mean: {statistics.mean(scores):.2f}; sample SD: {statistics.stdev(scores):.2f}')
    print(f'Paired mean time saved (off minus on): {statistics.mean(x[0] for x in paired):.2f}s')
    print(f'Paired mean additional errors detected (on minus off): {statistics.mean(x[1] for x in paired):.2f}')
    print('Numerical gate:', 'PASS' if success >=85 and statistics.mean(scores)>=70 else 'FAIL')
    print('Critical/High defects, counterbalance across participants and consent protocol require manual review.')


if __name__=='__main__':
    main()
