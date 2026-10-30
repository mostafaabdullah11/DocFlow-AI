-- migrate:up
CREATE FUNCTION docflow_enforce_child_document_type()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
DECLARE
    actual_type TEXT;
    expected_type TEXT;
BEGIN
    expected_type := CASE TG_TABLE_NAME
        WHEN 'invoices' THEN 'INVOICE'
        WHEN 'purchase_orders' THEN 'PO'
        ELSE NULL
    END;
    IF expected_type IS NULL THEN
        RAISE EXCEPTION 'Unexpected table % for type validation', TG_TABLE_NAME;
    END IF;

    SELECT d.doc_type INTO actual_type
    FROM documents d
    WHERE d.company_id = NEW.company_id AND d.id = NEW.document_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Parent document % does not exist in company %',
            NEW.document_id, NEW.company_id
            USING ERRCODE = '23503';
    END IF;
    IF actual_type <> expected_type THEN
        RAISE EXCEPTION 'Table % requires doc_type %, document has %',
            TG_TABLE_NAME, expected_type, actual_type
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER trg_invoices_document_type
BEFORE INSERT OR UPDATE OF company_id, document_id ON invoices
FOR EACH ROW EXECUTE FUNCTION docflow_enforce_child_document_type();

CREATE TRIGGER trg_purchase_orders_document_type
BEFORE INSERT OR UPDATE OF company_id, document_id ON purchase_orders
FOR EACH ROW EXECUTE FUNCTION docflow_enforce_child_document_type();

-- Don't allow the type to be changed after structured child data exists.
CREATE FUNCTION docflow_protect_document_type()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    IF NEW.doc_type IS DISTINCT FROM OLD.doc_type THEN
        IF (NEW.doc_type <> 'INVOICE'
            AND EXISTS (SELECT 1 FROM invoices WHERE document_id = OLD.id))
           OR (NEW.doc_type <> 'PO'
            AND EXISTS (SELECT 1 FROM purchase_orders WHERE document_id = OLD.id))
        THEN
            RAISE EXCEPTION 'Cannot change doc_type of linked document %', OLD.id
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER trg_documents_protect_type
BEFORE UPDATE OF doc_type ON documents
FOR EACH ROW EXECUTE FUNCTION docflow_protect_document_type();

-- migrate:down
DROP TRIGGER trg_documents_protect_type ON documents;
DROP TRIGGER trg_purchase_orders_document_type ON purchase_orders;
DROP TRIGGER trg_invoices_document_type ON invoices;
DROP FUNCTION docflow_protect_document_type();
DROP FUNCTION docflow_enforce_child_document_type();
