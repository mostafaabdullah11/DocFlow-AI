"""Static migration coverage; full database rollback/reapply is in scripts/verify_rebuild.py."""
from pathlib import Path


def test_migrations_have_up_down_and_unique_versions():
    folder=Path(__file__).resolve().parents[1] / 'migrations'
    paths=sorted(folder.glob('*.sql'))
    assert len(paths) >= 13
    ids=[p.name.split('_',1)[0] for p in paths]
    assert len(ids)==len(set(ids))
    for path in paths:
        body=path.read_text(encoding='utf-8')
        assert '-- migrate:up' in body
        assert '-- migrate:down' in body
        assert body.index('-- migrate:up') < body.index('-- migrate:down')
        assert body.split('-- migrate:down',1)[1].strip()


def test_expected_tables_present_in_migration_sources():
    folder=Path(__file__).resolve().parents[1] / 'migrations'
    whole='\n'.join(p.read_text() for p in folder.glob('*.sql'))
    for table in ('companies','users','documents','invoices','invoice_items','purchase_orders',
                  'po_items','po_matches','validation_issues','duplicate_flags'):
        assert f'CREATE TABLE {table} (' in whole
    assert 'CREATE VIEW v_dashboard_counts AS' in whole
