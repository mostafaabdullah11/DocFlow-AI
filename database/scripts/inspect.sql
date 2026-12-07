-- Safe, read-only verification. Uses the current PostgreSQL database.
SELECT (SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' AND table_name NOT IN ('schema_migrations')) AS application_tables,
       (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('companies','users','documents','invoices','invoice_items','purchase_orders','po_items','po_matches','validation_issues','duplicate_flags')) AS application_columns,
       (SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public' AND c.contype='f') AS foreign_keys,
       (SELECT count(*) FROM information_schema.views WHERE table_schema='public' AND table_name='v_dashboard_counts') AS dashboard_views;
SELECT * FROM v_dashboard_counts ORDER BY company_id;
SELECT version();
