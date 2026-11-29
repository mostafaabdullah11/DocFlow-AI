from conftest import require_failure, unique


def test_case_insensitive_email_and_trim(db,tenants):
    require_failure(db,"INSERT INTO users(company_id,email,full_name,password_hash,role) VALUES (%s,%s,'X','hash','EMPLOYEE')",
                    (tenants['b'], f' {tenants["ua"]}@EXAMPLE.INVALID '), '23505')


def test_bad_role(db,tenants):
    require_failure(db,"INSERT INTO users(company_id,email,full_name,password_hash,role) VALUES (%s,%s,'X','hash','SUPERADMIN')",
                    (tenants['a'], unique()+'@example.invalid'),'23514')


def test_missing_password_hash(db,tenants):
    require_failure(db,"INSERT INTO users(company_id,email,full_name,role) VALUES (%s,%s,'X','EMPLOYEE')",
                    (tenants['a'], unique()+'@example.invalid'),'23502')


def test_invalid_company(db,tenants):
    require_failure(db,"INSERT INTO users(company_id,email,full_name,password_hash,role) VALUES (%s,%s,'X','hash','EMPLOYEE')",
                    (unique(),unique()+'@example.invalid'),'23503')
