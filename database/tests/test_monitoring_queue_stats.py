"""OPS-02-D: aggregate queue health for monitoring without tenant data."""
from uuid import uuid4

from conftest import mkdoc, require_failure


def as_monitor(db):
    role = f"qa_monitor_{uuid4().hex[:8]}"
    db.execute(f"CREATE ROLE {role} NOLOGIN NOBYPASSRLS IN ROLE docflow_monitor")
    db.execute(f"SET LOCAL ROLE {role}")
    return role


def test_monitor_sees_counts_across_companies_but_no_rows(db, tenants):
    for company, user in ((tenants["a"], tenants["ua"]), (tenants["b"], tenants["ub"])):
        doc = mkdoc(db, company, user)
        db.execute("INSERT INTO processing_jobs(company_id,document_id,kind,status) "
                   "VALUES(%s,%s,'EXTRACT','QUEUED')", (company, doc))
    expected = db.execute("SELECT count(*) FROM processing_jobs WHERE status='QUEUED'").fetchone()[0]
    as_monitor(db)
    stats = {s: (n, age) for s, n, age in db.execute("SELECT * FROM monitoring_queue_stats()").fetchall()}
    assert set(stats) == {"QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "DEAD"}
    assert stats["QUEUED"][0] == expected >= 2
    assert stats["QUEUED"][1] >= 0
    require_failure(db, "SELECT count(*) FROM processing_jobs", sqlstate="42501")


def test_queue_stats_are_not_executable_by_the_application(db):
    db.execute("SET LOCAL ROLE docflow_app")
    require_failure(db, "SELECT * FROM monitoring_queue_stats()", sqlstate="42501")


def test_monitor_sees_auth_counts_only(db, tenants):
    db.execute("SELECT login_attempts_record(%s, '198.51.100.7', false)", (f"{uuid4().hex}@example.invalid",))
    db.execute("UPDATE users SET locked_until = now() + interval '10 minutes' WHERE id=%s", (tenants["ub"],))
    as_monitor(db)
    failed, locked = db.execute("SELECT * FROM monitoring_auth_stats()").fetchone()
    assert failed >= 1 and locked >= 1
    columns = [d.name for d in db.execute("SELECT * FROM monitoring_auth_stats()").description]
    assert columns == ["failed_logins_5m", "locked_accounts"]
    require_failure(db, "SELECT count(*) FROM login_attempts", sqlstate="42501")
