-- migrate:up

-- Final M1/M2 audit corrections. Every block names the audit finding it fixes
-- (docs/M1_M2_FINAL_AUDIT_AND_COMPLETION_REPORT.md). Additive and reversible:
-- no existing column is dropped and no historical financial row is altered.

------------------------------------------------------------------------------
-- M1-03  Company settings defaults (section 6.4: 50,000 and 3 days)
------------------------------------------------------------------------------
ALTER TABLE company_settings
  ALTER COLUMN dual_approval_threshold SET DEFAULT 50000.00,
  ALTER COLUMN duplicate_window_days SET DEFAULT 3;
-- Only rows still holding the old defaults and never edited by a person.
UPDATE company_settings SET dual_approval_threshold = 50000.00, duplicate_window_days = 3
 WHERE updated_by IS NULL AND dual_approval_threshold = 100000.00 AND duplicate_window_days = 90;

------------------------------------------------------------------------------
-- M1-04  UNKNOWN document type (section 6.13). OTHER/UNKNOWN never reach the
-- ledger: credit notes, invoices and PO versions require their own types.
------------------------------------------------------------------------------
ALTER TABLE documents DROP CONSTRAINT ck_documents_type;
ALTER TABLE documents ADD CONSTRAINT ck_documents_type CHECK(doc_type IN (
 'INVOICE','PO','CREDIT_NOTE','CONTRACT','QUOTATION','DELIVERY_NOTE','PO_AMENDMENT',
 'PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER','UNKNOWN'
));

-- M2-04  AI classifier labels use the section 6.13 vocabulary (PURCHASE_ORDER);
-- the documents table keeps the v1 code 'PO'. One mapping, used everywhere.
CREATE FUNCTION docflow_doc_type_for_label(p_label TEXT) RETURNS TEXT
LANGUAGE SQL IMMUTABLE AS $$
 SELECT CASE p_label
   WHEN 'PURCHASE_ORDER' THEN 'PO'
   WHEN 'INVOICE' THEN 'INVOICE' WHEN 'CREDIT_NOTE' THEN 'CREDIT_NOTE'
   WHEN 'CONTRACT' THEN 'CONTRACT' WHEN 'QUOTATION' THEN 'QUOTATION'
   WHEN 'DELIVERY_NOTE' THEN 'DELIVERY_NOTE' WHEN 'PO_AMENDMENT' THEN 'PO_AMENDMENT'
   WHEN 'PO_CANCELLATION' THEN 'PO_CANCELLATION'
   WHEN 'PAYMENT_CONFIRMATION' THEN 'PAYMENT_CONFIRMATION'
   WHEN 'OTHER' THEN 'OTHER' ELSE 'UNKNOWN' END;
$$;

------------------------------------------------------------------------------
-- M1-05  Durable worker: claim/requeue across tenants when the worker has no
-- tenant context yet (it learns company_id from the claimed row). A request
-- that already carries app.company_id stays restricted to its own tenant.
------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION jobs_claim_next(p_worker_id TEXT)
RETURNS TABLE(job_id UUID,company_id UUID,document_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE ctx UUID := NULLIF(current_setting('app.company_id',true),'')::uuid;
BEGIN
 IF p_worker_id IS NULL OR btrim(p_worker_id)='' THEN RAISE EXCEPTION 'worker required'; END IF;
 -- Exhausted queued jobs can never run again: move them to DEAD first.
 UPDATE public.processing_jobs j SET status='DEAD', finished_at=now(), locked_by=NULL, locked_at=NULL
  WHERE j.status='QUEUED' AND j.attempts>=j.max_attempts AND (ctx IS NULL OR j.company_id=ctx);
 RETURN QUERY WITH candidate AS (
  SELECT j.id FROM public.processing_jobs j
  WHERE (ctx IS NULL OR j.company_id = ctx)
    AND j.status='QUEUED' AND j.run_after<=now() AND j.attempts<j.max_attempts
  ORDER BY j.run_after,j.created_at FOR UPDATE SKIP LOCKED LIMIT 1
 )
 UPDATE public.processing_jobs j SET status='RUNNING', attempts=j.attempts+1,
   locked_by=p_worker_id, locked_at=now()
 FROM candidate c WHERE j.id=c.id
 RETURNING j.id,j.company_id,j.document_id;
END;
$$;

CREATE OR REPLACE FUNCTION jobs_requeue_stuck(p_older_than INTERVAL) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE changed BIGINT;
    ctx UUID := NULLIF(current_setting('app.company_id',true),'')::uuid;
BEGIN
 IF p_older_than IS NULL OR p_older_than <= INTERVAL '0 second' THEN
   RAISE EXCEPTION 'Positive interval required';
 END IF;
 UPDATE public.processing_jobs j SET
   status=CASE WHEN attempts>=max_attempts THEN 'DEAD' ELSE 'QUEUED' END,
   locked_by=NULL,locked_at=NULL,run_after=now(),
   finished_at=CASE WHEN attempts>=max_attempts THEN now() ELSE NULL END
 WHERE (ctx IS NULL OR j.company_id=ctx)
   AND j.status='RUNNING' AND j.locked_at < now()-p_older_than;
 GET DIAGNOSTICS changed=ROW_COUNT;
 RETURN changed;
END;
$$;

-- Finishing a claimed job runs under the tenant context (RLS applies).
CREATE FUNCTION jobs_complete(p_job_id UUID) RETURNS BOOLEAN
LANGUAGE plpgsql AS $$
BEGIN
 UPDATE processing_jobs SET status='SUCCEEDED', finished_at=now(), locked_by=NULL, locked_at=NULL,
   last_error=NULL
  WHERE id=p_job_id AND status='RUNNING';
 RETURN FOUND;
END;
$$;

-- A failure is retried with exponential backoff until max_attempts, then DEAD.
-- The stored error is truncated and must never contain document content.
CREATE FUNCTION jobs_fail(p_job_id UUID, p_error TEXT) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE result TEXT;
BEGIN
 UPDATE processing_jobs SET
   status = CASE WHEN attempts>=max_attempts THEN 'DEAD' ELSE 'QUEUED' END,
   run_after = now() + make_interval(mins => power(2, LEAST(attempts,10))::int),
   finished_at = CASE WHEN attempts>=max_attempts THEN now() ELSE NULL END,
   locked_by=NULL, locked_at=NULL, last_error=left(COALESCE(p_error,'error'),500)
  WHERE id=p_job_id AND status='RUNNING'
  RETURNING status INTO result;
 RETURN result;
END;
$$;
ALTER FUNCTION jobs_claim_next(TEXT) OWNER TO docflow_owner;
ALTER FUNCTION jobs_requeue_stuck(INTERVAL) OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION jobs_complete(UUID), jobs_fail(UUID,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION jobs_complete(UUID), jobs_fail(UUID,TEXT) TO docflow_app;

------------------------------------------------------------------------------
-- M1-06  Lossless storage of the AI extraction contract (v1 + additive v2)
------------------------------------------------------------------------------
CREATE TABLE extraction_runs (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 document_id UUID NOT NULL,
 run_no INTEGER NOT NULL CHECK(run_no>0),
 contract_version SMALLINT NOT NULL CHECK(contract_version IN (1,2)),
 document_type TEXT NOT NULL CHECK(document_type IN ('INVOICE','PO')),
 outcome TEXT NOT NULL CHECK(outcome IN ('SUCCESS','PARTIAL','FAILED')),
 mode TEXT,
 execution TEXT,
 language TEXT CHECK(language IS NULL OR language IN ('en','ar','mixed')),
 text_source TEXT CHECK(text_source IS NULL OR text_source IN ('PDF_TEXT','OCR','MIXED','NONE')),
 pages INTEGER CHECK(pages IS NULL OR pages>=0),
 ocr_engine JSONB,
 ocr_languages TEXT[] NOT NULL DEFAULT '{}',
 missing_ocr_languages TEXT[] NOT NULL DEFAULT '{}',
 extraction_profile TEXT,
 model_versions JSONB NOT NULL DEFAULT '{}'::jsonb,
 review_required BOOLEAN NOT NULL DEFAULT FALSE,
 review_reasons TEXT[] NOT NULL DEFAULT '{}',
 warnings TEXT[] NOT NULL DEFAULT '{}',
 field_sources JSONB NOT NULL DEFAULT '{}'::jsonb,
 -- Complete contract JSON minus ocr_text (kept once, in documents.ocr_text).
 payload JSONB NOT NULL,
 payload_sha256 TEXT NOT NULL CHECK(payload_sha256 ~ '^[0-9a-f]{64}$'),
 invalid_evidence_count INTEGER NOT NULL DEFAULT 0 CHECK(invalid_evidence_count>=0),
 created_by UUID,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 UNIQUE(company_id,document_id,run_no),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 FOREIGN KEY(company_id,created_by) REFERENCES users(company_id,id)
);
CREATE INDEX ix_extraction_runs_latest ON extraction_runs(company_id,document_id,run_no DESC);

CREATE TABLE extraction_field_results (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 run_id UUID NOT NULL,
 document_id UUID NOT NULL,
 field_name TEXT NOT NULL CHECK(btrim(field_name)<>''),
 value TEXT,
 confidence NUMERIC(5,4) CHECK(confidence BETWEEN 0 AND 1),
 raw_confidence NUMERIC(5,4) CHECK(raw_confidence BETWEEN 0 AND 1),
 method TEXT NOT NULL CHECK(method IN ('PDF_TEXT_RULE','PDF_TEXT_RANKER','PDF_TEXT_TABLE',
   'OCR_RULE','OCR_RANKER','OCR_TABLE','LLM','MISSING','UNSPECIFIED')),
 reasons TEXT[] NOT NULL DEFAULT '{}',
 evidence_count INTEGER NOT NULL DEFAULT 0 CHECK(evidence_count>=0),
 UNIQUE(company_id,id),
 UNIQUE(company_id,run_id,field_name),
 FOREIGN KEY(company_id,run_id) REFERENCES extraction_runs(company_id,id),
 FOREIGN KEY(company_id,document_id) REFERENCES documents(company_id,id),
 -- A missing value is explicit: no confidence, no evidence, never invented.
 CONSTRAINT ck_field_missing_has_no_score CHECK(value IS NOT NULL OR (confidence IS NULL AND evidence_count=0)),
 CONSTRAINT ck_field_no_evidence_reason CHECK(evidence_count>0 OR value IS NULL
   OR 'NO_EVIDENCE' = ANY(reasons) OR method IN ('LLM','UNSPECIFIED'))
);
CREATE INDEX ix_field_results_doc ON extraction_field_results(company_id,document_id,field_name);

ALTER TABLE extraction_evidence ADD COLUMN run_id UUID,
 ADD COLUMN line_no INTEGER CHECK(line_no IS NULL OR line_no>0),
 ADD CONSTRAINT fk_evidence_run FOREIGN KEY(company_id,run_id) REFERENCES extraction_runs(company_id,id);
CREATE INDEX ix_evidence_run ON extraction_evidence(company_id,run_id,target,field_name);

-- Extraction runs are history: never rewritten (a new run is a new row).
-- The application roles can only append. Removing a whole tenant (offboarding,
-- disposable test tenants) is a maintenance task of the schema owner.
CREATE FUNCTION docflow_extraction_history_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' AND pg_has_role(current_user,'docflow_owner','USAGE') THEN
  RETURN OLD;
 END IF;
 RAISE EXCEPTION '% is append-only extraction history', TG_TABLE_NAME USING ERRCODE='23514';
END;
$$;
CREATE TRIGGER trg_extraction_runs_immutable BEFORE UPDATE OR DELETE ON extraction_runs
 FOR EACH ROW EXECUTE FUNCTION docflow_extraction_history_immutable();
CREATE TRIGGER trg_field_results_immutable BEFORE UPDATE OR DELETE ON extraction_field_results
 FOR EACH ROW EXECUTE FUNCTION docflow_extraction_history_immutable();

-- A drawable evidence box: page >= 1 and a normalised [x0,y0,x1,y1] with x0<x1, y0<y1.
CREATE FUNCTION docflow_evidence_box_ok(ev JSONB) RETURNS BOOLEAN LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE x0 NUMERIC; y0 NUMERIC; x1 NUMERIC; y1 NUMERIC;
BEGIN
 IF jsonb_typeof(ev)<>'object' OR jsonb_typeof(ev->'bbox')<>'array' OR jsonb_array_length(ev->'bbox')<>4
    OR COALESCE(ev->>'page','') !~ '^[0-9]{1,6}$' OR (ev->>'page')::int<1 THEN
  RETURN FALSE;
 END IF;
 x0 := round((ev->'bbox'->>0)::numeric,5); y0 := round((ev->'bbox'->>1)::numeric,5);
 x1 := round((ev->'bbox'->>2)::numeric,5); y1 := round((ev->'bbox'->>3)::numeric,5);
 RETURN x0>=0 AND x0<x1 AND x1<=1 AND y0>=0 AND y0<y1 AND y1<=1;
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
 RETURN FALSE;
END;
$$;

-- Writer: stores one AI result (nested or flat v2 shape) for a document.
-- SECURITY INVOKER: runs under the caller's tenant context and RLS.
CREATE FUNCTION ai_store_extraction(p_document_id UUID, p_payload JSONB, p_actor UUID DEFAULT NULL)
RETURNS UUID LANGUAGE plpgsql AS $$
DECLARE
 v_company UUID; v_type TEXT; v_run UUID; v_run_no INTEGER;
 meta JSONB := COALESCE(p_payload->'extraction','{}'::jsonb);
 doc JSONB := COALESCE(p_payload->'extraction'->'document','{}'::jsonb);
 fields JSONB; line_ev JSONB; stored JSONB; k TEXT; f JSONB; ev JSONB; le JSONB;
 v_version SMALLINT; v_lang TEXT; v_count INTEGER; v_invalid INTEGER := 0; v_item UUID;
 x0 NUMERIC; y0 NUMERIC; x1 NUMERIC; y1 NUMERIC; v_reasons TEXT[];
BEGIN
 IF p_payload IS NULL OR jsonb_typeof(p_payload)<>'object' THEN
  RAISE EXCEPTION 'AI payload must be a JSON object' USING ERRCODE='22023';
 END IF;
 SELECT d.company_id,d.doc_type INTO v_company,v_type FROM documents d WHERE d.id=p_document_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Document not visible in this tenant' USING ERRCODE='23503'; END IF;
 IF p_payload->>'document_type' IS DISTINCT FROM v_type THEN
  RAISE EXCEPTION 'AI document_type % does not match document %', p_payload->>'document_type', v_type
   USING ERRCODE='23514';
 END IF;
 fields := COALESCE(meta->'fields', p_payload->'fields', '{}'::jsonb);
 line_ev := COALESCE(meta->'line_evidence', '[]'::jsonb);
 IF jsonb_array_length(line_ev)=0 AND jsonb_typeof(p_payload->'line_items')='array' THEN
  SELECT COALESCE(jsonb_agg(jsonb_build_object('line_no',li->'line_no','evidence',COALESCE(li->'evidence','[]'::jsonb),
         'reasons',COALESCE(li->'reasons','[]'::jsonb))),'[]'::jsonb)
    INTO line_ev FROM jsonb_array_elements(p_payload->'line_items') li;
 END IF;
 v_version := CASE WHEN fields <> '{}'::jsonb OR (COALESCE(meta->>'contract_version',p_payload->>'contract_version'))='2'
               THEN 2 ELSE 1 END;
 v_lang := COALESCE(meta->>'language', p_payload->>'language');
 stored := p_payload - 'ocr_text';
 -- Evidence that cannot be drawn is kept in the payload and counted, never stored as a box.
 SELECT count(*) INTO v_invalid FROM (
  SELECT e.value AS ev FROM jsonb_each(fields) fe
   CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(fe.value->'evidence')='array'
     THEN fe.value->'evidence' ELSE '[]'::jsonb END) e
  UNION ALL
  SELECT e.value FROM jsonb_array_elements(line_ev) l
   CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(l.value->'evidence')='array'
     THEN l.value->'evidence' ELSE '[]'::jsonb END) e
 ) s WHERE NOT docflow_evidence_box_ok(s.ev);
 SELECT COALESCE(max(run_no),0)+1 INTO v_run_no FROM extraction_runs
  WHERE company_id=v_company AND document_id=p_document_id;
 INSERT INTO extraction_runs(company_id,document_id,run_no,contract_version,document_type,outcome,mode,execution,
   language,text_source,pages,ocr_engine,ocr_languages,missing_ocr_languages,extraction_profile,model_versions,
   review_required,review_reasons,warnings,field_sources,payload,payload_sha256,invalid_evidence_count,created_by)
 VALUES(v_company,p_document_id,v_run_no,v_version,v_type,p_payload->>'outcome',meta->>'mode',meta->>'execution',
   v_lang,doc->>'text_source',(doc->>'pages')::int,COALESCE(meta->'ocr_engine',p_payload->'ocr_engine'),
   ARRAY(SELECT jsonb_array_elements_text(COALESCE(meta->'ocr_languages','[]'::jsonb))),
   ARRAY(SELECT jsonb_array_elements_text(COALESCE(meta->'missing_ocr_languages','[]'::jsonb))),
   meta->>'extraction_profile',COALESCE(meta->'model_versions','{}'::jsonb),
   COALESCE((meta->>'review_required')::boolean,false),
   ARRAY(SELECT jsonb_array_elements_text(COALESCE(meta->'review_reasons','[]'::jsonb))),
   ARRAY(SELECT jsonb_array_elements_text(COALESCE(p_payload->'warnings','[]'::jsonb))),
   COALESCE(meta->'field_sources','{}'::jsonb),stored,encode(digest(stored::text,'sha256'),'hex'),v_invalid,p_actor)
 RETURNING id INTO v_run;

 IF v_version=1 THEN
  -- Contract v1: the header values and heuristic scores are all there is.
  FOR k IN SELECT unnest(ARRAY['number','supplier_name','date','currency','subtotal','tax_amount',
                                'discount_amount','total_amount']) LOOP
   INSERT INTO extraction_field_results(company_id,run_id,document_id,field_name,value,confidence,method,reasons)
   VALUES(v_company,v_run,p_document_id,k,p_payload->'header'->>k,
     CASE WHEN p_payload->'header'->>k IS NULL THEN NULL
          ELSE (p_payload->'field_confidence'->>('header.'||k))::numeric END,
     CASE WHEN p_payload->'header'->>k IS NULL THEN 'MISSING' ELSE 'UNSPECIFIED' END,
     CASE WHEN p_payload->'header'->>k IS NULL THEN ARRAY['MISSING'] ELSE ARRAY[]::text[] END);
  END LOOP;
 END IF;

 FOR k, f IN SELECT key, value FROM jsonb_each(fields) LOOP
  v_count := 0;
  FOR ev IN SELECT value FROM jsonb_array_elements(COALESCE(f->'evidence','[]'::jsonb)) LOOP
   IF docflow_evidence_box_ok(ev) THEN
    x0 := round((ev->'bbox'->>0)::numeric,5); y0 := round((ev->'bbox'->>1)::numeric,5);
    x1 := round((ev->'bbox'->>2)::numeric,5); y1 := round((ev->'bbox'->>3)::numeric,5);
    INSERT INTO extraction_evidence(company_id,document_id,target,field_name,page,bbox_x0,bbox_y0,bbox_x1,bbox_y1,
      source_text,method,confidence,raw_confidence,reasons,extraction_run,run_id)
    VALUES(v_company,p_document_id,'FIELD',k,(ev->>'page')::int,x0,y0,x1,y1,ev->>'text',f->>'method',
      round((f->>'confidence')::numeric,3),round((f->>'raw_confidence')::numeric,3),
      ARRAY(SELECT jsonb_array_elements_text(COALESCE(f->'reasons','[]'::jsonb))),v_run_no,v_run);
    v_count := v_count+1;
   END IF;   -- an invalid box stays in the payload and is counted in invalid_evidence_count
  END LOOP;
  v_reasons := ARRAY(SELECT jsonb_array_elements_text(COALESCE(f->'reasons','[]'::jsonb)));
  IF v_count=0 AND f->>'value' IS NOT NULL AND NOT ('NO_EVIDENCE' = ANY(v_reasons))
     AND COALESCE(f->>'method','') NOT IN ('LLM','UNSPECIFIED') THEN
   v_reasons := array_append(v_reasons,'NO_EVIDENCE');   -- explicit, never an invented box
  END IF;
  INSERT INTO extraction_field_results(company_id,run_id,document_id,field_name,value,confidence,raw_confidence,
    method,reasons,evidence_count)
  VALUES(v_company,v_run,p_document_id,k,f->>'value',
    CASE WHEN f->>'value' IS NULL THEN NULL ELSE (f->>'confidence')::numeric END,
    CASE WHEN f->>'value' IS NULL THEN NULL ELSE (f->>'raw_confidence')::numeric END,
    COALESCE(f->>'method','MISSING'),v_reasons,v_count);
 END LOOP;

 FOR le IN SELECT value FROM jsonb_array_elements(line_ev) LOOP
  v_item := NULL;
  IF v_type='INVOICE' THEN
   SELECT it.id INTO v_item FROM invoice_items it JOIN invoices i ON i.company_id=it.company_id AND i.id=it.invoice_id
    WHERE i.document_id=p_document_id AND it.line_no=(le->>'line_no')::int;
  ELSE
   SELECT it.id INTO v_item FROM po_items it JOIN purchase_orders p ON p.company_id=it.company_id AND p.id=it.purchase_order_id
    WHERE p.document_id=p_document_id AND it.line_no=(le->>'line_no')::int;
  END IF;
  FOR ev IN SELECT value FROM jsonb_array_elements(COALESCE(le->'evidence','[]'::jsonb)) LOOP
   IF docflow_evidence_box_ok(ev) THEN
    x0 := round((ev->'bbox'->>0)::numeric,5); y0 := round((ev->'bbox'->>1)::numeric,5);
    x1 := round((ev->'bbox'->>2)::numeric,5); y1 := round((ev->'bbox'->>3)::numeric,5);
    INSERT INTO extraction_evidence(company_id,document_id,target,field_name,line_item_id,line_no,page,
      bbox_x0,bbox_y0,bbox_x1,bbox_y1,source_text,reasons,extraction_run,run_id)
    VALUES(v_company,p_document_id,'LINE_ITEM','line_item',v_item,(le->>'line_no')::int,(ev->>'page')::int,
      x0,y0,x1,y1,ev->>'text',ARRAY(SELECT jsonb_array_elements_text(COALESCE(le->'reasons','[]'::jsonb))),
      v_run_no,v_run);
   END IF;
  END LOOP;
 END LOOP;

 IF v_lang IS NOT NULL THEN
  UPDATE documents SET language=v_lang WHERE id=p_document_id AND language IS DISTINCT FROM v_lang;
 END IF;
 -- po_reference (section 6.7): AI may fill it, never overwrite a human correction.
 IF v_type='INVOICE' AND fields ? 'po_reference' THEN
  UPDATE invoices i SET po_reference = fields->'po_reference'->>'value'
   WHERE i.document_id=p_document_id
     AND i.po_reference IS DISTINCT FROM fields->'po_reference'->>'value'
     AND NOT EXISTS (SELECT 1 FROM field_corrections c WHERE c.company_id=i.company_id
                     AND c.document_id=i.document_id AND c.field_name='po_reference');
 END IF;
 RETURN v_run;
END;
$$;

------------------------------------------------------------------------------
-- M1-07  Human corrections: AI value vs human value, with the AI evidence
-- context needed by anomaly A8 and by the research correction rate.
------------------------------------------------------------------------------
ALTER TABLE field_corrections ADD COLUMN run_id UUID,
 ADD COLUMN ai_method TEXT,
 ADD COLUMN ai_had_evidence BOOLEAN,
 ADD COLUMN document_revision INTEGER CHECK(document_revision IS NULL OR document_revision>0),
 ADD CONSTRAINT fk_corrections_run FOREIGN KEY(company_id,run_id) REFERENCES extraction_runs(company_id,id);
CREATE TRIGGER trg_field_corrections_immutable BEFORE UPDATE OR DELETE ON field_corrections
 FOR EACH ROW EXECUTE FUNCTION docflow_extraction_history_immutable();

-- Same business value despite formatting ("1500" = "1500.00", case/space-insensitive text).
CREATE FUNCTION docflow_same_value(a TEXT, b TEXT) RETURNS BOOLEAN LANGUAGE SQL IMMUTABLE AS $$
 SELECT CASE
  WHEN a IS NULL OR b IS NULL THEN a IS NULL AND b IS NULL
  WHEN btrim(a) ~ '^-?[0-9]+(\.[0-9]+)?$' AND btrim(b) ~ '^-?[0-9]+(\.[0-9]+)?$'
   THEN btrim(a)::numeric = btrim(b)::numeric
  ELSE lower(regexp_replace(btrim(a),'\s+',' ','g')) = lower(regexp_replace(btrim(b),'\s+',' ','g')) END;
$$;

-- Records a human change of an AI-extracted field. Returns NULL (nothing stored)
-- when no AI run exists for the document (manual entry is not a correction) or
-- when the value is unchanged since the AI result / the last correction.
CREATE FUNCTION ai_record_correction(p_document_id UUID, p_field_name TEXT, p_human_value TEXT, p_actor UUID)
RETURNS UUID LANGUAGE plpgsql AS $$
DECLARE v_company UUID; v_rev INTEGER; r RECORD; v_id UUID; v_last JSONB; v_has_last BOOLEAN;
BEGIN
 IF p_actor IS NULL THEN RAISE EXCEPTION 'A human actor is required' USING ERRCODE='23502'; END IF;
 SELECT company_id,revision INTO v_company,v_rev FROM documents WHERE id=p_document_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Document not visible in this tenant' USING ERRCODE='23503'; END IF;
 SELECT f.run_id,f.value,f.confidence,f.method,f.evidence_count INTO r
  FROM extraction_field_results f JOIN extraction_runs x ON x.company_id=f.company_id AND x.id=f.run_id
  WHERE f.company_id=v_company AND f.document_id=p_document_id AND f.field_name=p_field_name
  ORDER BY x.run_no DESC LIMIT 1;
 IF NOT FOUND THEN RETURN NULL; END IF;
 SELECT c.human_value INTO v_last FROM field_corrections c
  WHERE c.company_id=v_company AND c.document_id=p_document_id AND c.field_name=p_field_name AND c.run_id=r.run_id
  ORDER BY c.corrected_at DESC, c.id DESC LIMIT 1;
 v_has_last := FOUND;
 IF v_has_last AND docflow_same_value(v_last #>> '{}', p_human_value) THEN RETURN NULL; END IF;
 IF NOT v_has_last AND docflow_same_value(r.value, p_human_value) THEN RETURN NULL; END IF;
 INSERT INTO field_corrections(company_id,document_id,field_name,ai_value,ai_confidence,human_value,corrected_by,
   run_id,ai_method,ai_had_evidence,document_revision)
 VALUES(v_company,p_document_id,p_field_name,to_jsonb(r.value),r.confidence,to_jsonb(p_human_value),p_actor,
   r.run_id,r.method,r.evidence_count>0,v_rev)
 RETURNING id INTO v_id;
 RETURN v_id;
END;
$$;

-- Correction feed in the vocabulary of ai.intelligence.anomalies.detect()
-- (document["corrections"]: field, old_value, new_value, confidence, has_evidence) -> A8.
CREATE VIEW v_ai_correction_feed WITH (security_invoker=true) AS
SELECT c.company_id,c.document_id,c.field_name AS field,c.ai_value #>> '{}' AS old_value,
 c.human_value #>> '{}' AS new_value,c.ai_confidence AS confidence,c.ai_had_evidence AS has_evidence,
 c.ai_method,c.run_id,c.corrected_by,c.corrected_at
FROM field_corrections c;

-- Section 6.3: any edit of extracted business data increases documents.revision
-- (once per transaction), so approval steps of older revisions become stale.
CREATE FUNCTION docflow_bump_document_revision() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_doc UUID; v_key TEXT;
BEGIN
 IF TG_TABLE_NAME IN ('invoices','purchase_orders') THEN
  v_doc := COALESCE(NEW.document_id, OLD.document_id);
 ELSIF TG_TABLE_NAME='invoice_items' THEN
  SELECT document_id INTO v_doc FROM invoices WHERE id=COALESCE(NEW.invoice_id,OLD.invoice_id);
 ELSE
  SELECT document_id INTO v_doc FROM purchase_orders WHERE id=COALESCE(NEW.purchase_order_id,OLD.purchase_order_id);
 END IF;
 IF v_doc IS NULL THEN RETURN NULL; END IF;
 v_key := 'docflow.rev_' || replace(v_doc::text,'-','');
 IF current_setting(v_key, true) IS DISTINCT FROM '1' THEN
  UPDATE documents SET revision=revision+1 WHERE id=v_doc;
  PERFORM set_config(v_key,'1',true);
 END IF;
 RETURN NULL;
END;
$$;
CREATE TRIGGER trg_invoices_revision AFTER UPDATE ON invoices
 FOR EACH ROW EXECUTE FUNCTION docflow_bump_document_revision();
CREATE TRIGGER trg_invoice_items_revision AFTER INSERT OR UPDATE OR DELETE ON invoice_items
 FOR EACH ROW EXECUTE FUNCTION docflow_bump_document_revision();
CREATE TRIGGER trg_purchase_orders_revision AFTER UPDATE ON purchase_orders
 FOR EACH ROW EXECUTE FUNCTION docflow_bump_document_revision();
CREATE TRIGGER trg_po_items_revision AFTER INSERT OR UPDATE OR DELETE ON po_items
 FOR EACH ROW EXECUTE FUNCTION docflow_bump_document_revision();

-- Approval steps recorded for an older revision are no longer valid.
CREATE VIEW v_current_approval_steps WITH (security_invoker=true) AS
SELECT s.*, (s.document_revision = d.revision) AS is_current
FROM approval_steps s JOIN documents d ON d.company_id=s.company_id AND d.id=s.document_id;

------------------------------------------------------------------------------
-- M1-16 / M2-04  AI classification results (mail, thread, attachment, document)
------------------------------------------------------------------------------
CREATE TABLE ai_classifications (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 subject_kind TEXT NOT NULL CHECK(subject_kind IN ('EMAIL_MESSAGE','EMAIL_ATTACHMENT','EMAIL_THREAD','DOCUMENT')),
 subject_id UUID NOT NULL,
 label TEXT NOT NULL,
 predicted_label TEXT NOT NULL,
 confidence NUMERIC(5,4) NOT NULL CHECK(confidence BETWEEN 0 AND 1),
 probabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
 decision TEXT NOT NULL CHECK(decision IN ('AUTO','REVIEW_REQUIRED')),
 flags TEXT[] NOT NULL DEFAULT '{}',
 evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
 model_version TEXT NOT NULL CHECK(btrim(model_version)<>''),
 reviewed_label TEXT,
 reviewed_by UUID,
 reviewed_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(company_id,id),
 FOREIGN KEY(company_id,reviewed_by) REFERENCES users(company_id,id),
 CONSTRAINT ck_classification_labels CHECK(
  label IN ('PURCHASE_ORDER','INVOICE','CREDIT_NOTE','CONTRACT','QUOTATION','DELIVERY_NOTE','PO_AMENDMENT',
            'PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER','UNKNOWN')
  AND predicted_label IN ('PURCHASE_ORDER','INVOICE','CREDIT_NOTE','CONTRACT','QUOTATION','DELIVERY_NOTE',
            'PO_AMENDMENT','PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER','UNKNOWN')
  AND (reviewed_label IS NULL OR reviewed_label IN ('PURCHASE_ORDER','INVOICE','CREDIT_NOTE','CONTRACT',
            'QUOTATION','DELIVERY_NOTE','PO_AMENDMENT','PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER','UNKNOWN'))),
 -- A review-required prediction is never auto-labelled.
 CONSTRAINT ck_classification_review CHECK(decision='AUTO' OR label='UNKNOWN'),
 CONSTRAINT ck_classification_reviewer CHECK((reviewed_label IS NULL) = (reviewed_by IS NULL)
   AND (reviewed_by IS NULL) = (reviewed_at IS NULL))
);
CREATE INDEX ix_classifications_subject ON ai_classifications(company_id,subject_kind,subject_id,created_at DESC);
CREATE FUNCTION docflow_classification_subject_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_found BOOLEAN;
BEGIN
 v_found := CASE NEW.subject_kind
   WHEN 'EMAIL_MESSAGE' THEN EXISTS(SELECT 1 FROM email_messages WHERE company_id=NEW.company_id AND id=NEW.subject_id)
   WHEN 'EMAIL_ATTACHMENT' THEN EXISTS(SELECT 1 FROM email_attachments WHERE company_id=NEW.company_id AND id=NEW.subject_id)
   WHEN 'EMAIL_THREAD' THEN EXISTS(SELECT 1 FROM email_threads WHERE company_id=NEW.company_id AND id=NEW.subject_id)
   ELSE EXISTS(SELECT 1 FROM documents WHERE company_id=NEW.company_id AND id=NEW.subject_id) END;
 IF NOT v_found THEN
  RAISE EXCEPTION 'Classification subject is missing in this tenant' USING ERRCODE='23503';
 END IF;
 IF TG_OP='UPDATE' AND (to_jsonb(NEW)-'reviewed_label'-'reviewed_by'-'reviewed_at')
    IS DISTINCT FROM (to_jsonb(OLD)-'reviewed_label'-'reviewed_by'-'reviewed_at') THEN
  RAISE EXCEPTION 'AI classification output is immutable; only the human review may be added' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_classification_guard BEFORE INSERT OR UPDATE ON ai_classifications
 FOR EACH ROW EXECUTE FUNCTION docflow_classification_subject_guard();

CREATE FUNCTION ai_store_classification(p_subject_kind TEXT, p_subject_id UUID, p_result JSONB)
RETURNS UUID LANGUAGE plpgsql AS $$
DECLARE v_company UUID := NULLIF(current_setting('app.company_id',true),'')::uuid; v_id UUID;
BEGIN
 IF v_company IS NULL THEN
  SELECT company_id INTO v_company FROM (
   SELECT company_id FROM email_messages WHERE id=p_subject_id UNION ALL
   SELECT company_id FROM email_attachments WHERE id=p_subject_id UNION ALL
   SELECT company_id FROM email_threads WHERE id=p_subject_id UNION ALL
   SELECT company_id FROM documents WHERE id=p_subject_id) s LIMIT 1;
 END IF;
 INSERT INTO ai_classifications(company_id,subject_kind,subject_id,label,predicted_label,confidence,probabilities,
   decision,flags,evidence,model_version)
 VALUES(v_company,p_subject_kind,p_subject_id,p_result->>'label',p_result->>'predicted',
   (p_result->>'confidence')::numeric,COALESCE(p_result->'probabilities','{}'::jsonb),p_result->>'decision',
   ARRAY(SELECT jsonb_array_elements_text(COALESCE(p_result->'flags','[]'::jsonb))),
   COALESCE(p_result->'evidence','[]'::jsonb),p_result->>'model_version')
 RETURNING id INTO v_id;
 RETURN v_id;
END;
$$;

------------------------------------------------------------------------------
-- M2-05  Anomaly and duplicate outputs of ai/intelligence -> flags
------------------------------------------------------------------------------
-- M1-15  Resolving or dismissing an anomaly needs a human note.
ALTER TABLE anomaly_flags ADD CONSTRAINT ck_anomaly_resolution_note
 CHECK(status='OPEN' OR (resolution_note IS NOT NULL AND btrim(resolution_note)<>'')) NOT VALID;
DO $$ BEGIN
 ALTER TABLE anomaly_flags VALIDATE CONSTRAINT ck_anomaly_resolution_note;
EXCEPTION WHEN check_violation THEN
 RAISE NOTICE 'Older resolved anomalies without a note are kept; the rule applies to new changes';
END $$;

CREATE FUNCTION ai_store_anomalies(p_document_id UUID, p_result JSONB) RETURNS INTEGER
LANGUAGE plpgsql AS $$
DECLARE v_company UUID; s JSONB; n INTEGER := 0; c INTEGER;
BEGIN
 SELECT company_id INTO v_company FROM documents WHERE id=p_document_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Document not visible in this tenant' USING ERRCODE='23503'; END IF;
 FOR s IN SELECT value FROM jsonb_array_elements(COALESCE(p_result->'signals','[]'::jsonb)) LOOP
  CONTINUE WHEN COALESCE((s->>'resolved')::boolean,false);
  INSERT INTO anomaly_flags(company_id,document_id,code,severity,explanation,evidence)
  VALUES(v_company,p_document_id,s->>'code',s->>'severity',s->>'explanation',
         jsonb_build_object('name',s->>'name','values',COALESCE(s->'values','{}'::jsonb)))
  ON CONFLICT (document_id,code) WHERE status='OPEN' DO NOTHING;
  GET DIAGNOSTICS c = ROW_COUNT;
  n := n + c;
 END LOOP;
 UPDATE documents SET risk_score=(p_result->>'risk_score')::smallint, risk_level=p_result->>'risk_level'
  WHERE id=p_document_id;
 RETURN n;
END;
$$;

CREATE FUNCTION ai_store_duplicates(p_document_id UUID, p_matches JSONB) RETURNS INTEGER
LANGUAGE plpgsql AS $$
DECLARE v_company UUID; m JSONB; n INTEGER := 0; c INTEGER;
BEGIN
 SELECT company_id INTO v_company FROM documents WHERE id=p_document_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Document not visible in this tenant' USING ERRCODE='23503'; END IF;
 FOR m IN SELECT value FROM jsonb_array_elements(COALESCE(p_matches,'[]'::jsonb)) LOOP
  INSERT INTO duplicate_flags(company_id,document_id,matched_document_id,basis,similarity_score,explanation)
  VALUES(v_company,p_document_id,(m->>'candidate_id')::uuid,m->>'basis',
         round((m->>'similarity_score')::numeric,3),COALESCE(m->'explanation','{}'::jsonb))
  ON CONFLICT (company_id, LEAST(document_id,matched_document_id), GREATEST(document_id,matched_document_id))
  DO NOTHING;
  GET DIAGNOSTICS c = ROW_COUNT;
  n := n + c;
 END LOOP;
 RETURN n;
END;
$$;

------------------------------------------------------------------------------
-- M1-08  MatchingCandidate contract fields; AI output is immutable
------------------------------------------------------------------------------
ALTER TABLE matching_candidates
 ADD COLUMN raw_score NUMERIC(5,4) CHECK(raw_score IS NULL OR raw_score BETWEEN 0 AND 1),
 ADD COLUMN reasons TEXT[] NOT NULL DEFAULT '{}',
 ADD COLUMN anchors TEXT[] NOT NULL DEFAULT '{}',
 ADD COLUMN proposed_line_links JSONB NOT NULL DEFAULT '[]'::jsonb,
 ADD COLUMN candidate_rank INTEGER CHECK(candidate_rank IS NULL OR candidate_rank>0),
 ADD COLUMN ai_recommendation TEXT CHECK(ai_recommendation IS NULL OR
   ai_recommendation IN ('AUTO_ASSOCIATE','REVIEW_REQUIRED','UNMATCHED'));
CREATE INDEX ix_candidates_invoice ON matching_candidates(company_id,invoice_id,candidate_rank);
CREATE FUNCTION docflow_candidate_immutable() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Matching candidates are immutable AI evidence' USING ERRCODE='23514'; END;
$$;
CREATE TRIGGER trg_candidates_immutable BEFORE UPDATE OR DELETE ON matching_candidates
 FOR EACH ROW EXECUTE FUNCTION docflow_candidate_immutable();

-- Stores hybrid_matching.rank()/decide() output. Never creates a decision,
-- an allocation or a ledger row: those need a human (CONFIRM/MANUAL).
CREATE FUNCTION ai_store_match_candidates(p_invoice_id UUID, p_candidates JSONB, p_decision JSONB DEFAULT NULL)
RETURNS INTEGER LANGUAGE plpgsql AS $$
DECLARE v_company UUID; c JSONB; v_version UUID; n INTEGER := 0; v_rank INTEGER := 0;
BEGIN
 SELECT company_id INTO v_company FROM invoices WHERE id=p_invoice_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Invoice not visible in this tenant' USING ERRCODE='23503'; END IF;
 FOR c IN SELECT value FROM jsonb_array_elements(COALESCE(p_candidates,'[]'::jsonb)) LOOP
  v_rank := v_rank + 1;
  SELECT v.id INTO v_version FROM po_versions v
   WHERE v.company_id=v_company AND v.purchase_order_id=(c->>'po_id')::uuid AND v.is_effective;
  IF NOT FOUND THEN
   RAISE EXCEPTION 'PO % has no effective version in this tenant', c->>'po_id' USING ERRCODE='23503';
  END IF;
  INSERT INTO matching_candidates(company_id,invoice_id,po_version_id,model_version,rule_features,semantic_features,
    calibrated_score,raw_score,runner_up_gap,conflict_flags,immutable_evidence,reasons,anchors,proposed_line_links,
    candidate_rank,ai_recommendation)
  VALUES(v_company,p_invoice_id,v_version,COALESCE(c->>'matching_model_version','unknown'),
    COALESCE(c->'breakdown','{}'::jsonb),
    jsonb_build_object('line_links',COALESCE(c->'proposed_line_links','[]'::jsonb)),
    round((c->>'calibrated_confidence')::numeric,3),round((c->>'candidate_score')::numeric,4),
    LEAST(1,GREATEST(0,round((c->>'ambiguity_margin')::numeric,3))),
    ARRAY(SELECT jsonb_array_elements_text(COALESCE(c->'conflicts','[]'::jsonb))),
    jsonb_build_object('evidence',COALESCE(c->'evidence','[]'::jsonb)),
    ARRAY(SELECT jsonb_array_elements_text(COALESCE(c->'reasons','[]'::jsonb))),
    ARRAY(SELECT jsonb_array_elements_text(COALESCE(c->'anchors','[]'::jsonb))),
    COALESCE(c->'proposed_line_links','[]'::jsonb),v_rank,
    CASE WHEN p_decision IS NOT NULL AND p_decision->>'po_id'=c->>'po_id' THEN p_decision->>'decision'
         WHEN p_decision IS NOT NULL AND v_rank=1 AND p_decision->>'po_id' IS NULL THEN p_decision->>'decision'
         ELSE NULL END);
  n := n + 1;
 END LOOP;
 RETURN n;
END;
$$;

------------------------------------------------------------------------------
-- M1-09  Allocation eligibility: a source line's amount is never allocated twice
-- (sum of POSTED net amounts <= line amount, source line row-locked).
-- Replaces the guard of migration 136 (all its checks kept).
------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION docflow_allocation_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_currency TEXT; v_effective BOOLEAN; v_decision TEXT; v_invoice UUID;
    v_decision_invoice UUID; v_decision_po_version UUID; v_source_currency TEXT;
    v_line_amount NUMERIC; v_used_amount NUMERIC;
BEGIN
 IF NEW.state='POSTED' THEN
  SELECT v.currency,v.is_effective INTO v_currency,v_effective
  FROM po_version_lines l JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
  WHERE l.company_id=NEW.company_id AND l.id=NEW.po_version_line_id FOR UPDATE OF v;
  IF NOT FOUND OR NOT v_effective OR v_currency<>NEW.currency THEN
   RAISE EXCEPTION 'Allocation requires active PO version and matching currency' USING ERRCODE='23514';
  END IF;
  IF NEW.invoice_item_id IS NOT NULL THEN
   SELECT i.id,i.currency,l.line_total INTO v_invoice,v_source_currency,v_line_amount
    FROM invoice_items l JOIN invoices i ON i.company_id=l.company_id AND i.id=l.invoice_id
    WHERE l.company_id=NEW.company_id AND l.id=NEW.invoice_item_id FOR UPDATE OF l;
   SELECT COALESCE(sum(net_amount),0) INTO v_used_amount
    FROM invoice_po_line_allocations
    WHERE company_id=NEW.company_id AND invoice_item_id=NEW.invoice_item_id AND state='POSTED' AND id<>NEW.id;
  ELSE
   SELECT cn.source_invoice_id,cn.currency,cl.net_amount
    INTO v_invoice,v_source_currency,v_line_amount
    FROM credit_note_lines cl JOIN credit_notes cn ON cn.company_id=cl.company_id AND cn.id=cl.credit_note_id
    WHERE cl.company_id=NEW.company_id AND cl.id=NEW.credit_note_line_id FOR UPDATE OF cl;
   SELECT COALESCE(sum(net_amount),0) INTO v_used_amount
    FROM invoice_po_line_allocations
    WHERE company_id=NEW.company_id AND credit_note_line_id=NEW.credit_note_line_id AND state='POSTED' AND id<>NEW.id;
  END IF;
  IF v_source_currency IS DISTINCT FROM NEW.currency THEN
   RAISE EXCEPTION 'Source line currency mismatch' USING ERRCODE='23514';
  END IF;
  -- The money bound is exact. Quantities are not compared: allocations carry the
  -- PO line's unit (uom) and source lines have none, so "1 lot" may be 1.5 EA.
  IF v_line_amount IS NULL THEN
   RAISE EXCEPTION 'Source line needs a confirmed amount before posting' USING ERRCODE='23514';
  END IF;
  IF v_used_amount + NEW.net_amount > v_line_amount THEN
   RAISE EXCEPTION 'Allocation exceeds the eligible amount of the source line (% of %)',
     v_used_amount + NEW.net_amount, v_line_amount USING ERRCODE='23514';
  END IF;
  SELECT decision,invoice_id,po_version_id INTO v_decision,v_decision_invoice,v_decision_po_version
   FROM matching_decisions WHERE company_id=NEW.company_id AND id=NEW.matching_decision_id;
  IF v_decision NOT IN ('CONFIRM','MANUAL') OR v_decision IS NULL
     OR v_decision_invoice IS DISTINCT FROM v_invoice
     OR v_decision_po_version IS DISTINCT FROM
      (SELECT po_version_id FROM po_version_lines WHERE id=NEW.po_version_line_id AND company_id=NEW.company_id) THEN
   RAISE EXCEPTION 'Human matching decision must match source invoice and current PO version' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;

------------------------------------------------------------------------------
-- M1-10 / M1-11  Ledger: one posting and at most one reversal per allocation;
-- reversals mirror the posting exactly; corrections stay inside the bounds.
------------------------------------------------------------------------------
CREATE UNIQUE INDEX ux_ledger_one_posting_per_allocation ON reconciliation_events(company_id,allocation_id)
 WHERE event_kind IN ('INVOICE','CREDIT');
CREATE UNIQUE INDEX ux_ledger_one_reversal_per_allocation ON reconciliation_events(company_id,allocation_id)
 WHERE event_kind='REVERSAL';

CREATE FUNCTION docflow_ledger_adjustment_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE p RECORD; v_net NUMERIC; v_qty NUMERIC; a RECORD;
BEGIN
 IF NEW.event_kind NOT IN ('REVERSAL','CORRECTION') THEN RETURN NEW; END IF;
 SELECT * INTO p FROM reconciliation_events
  WHERE company_id=NEW.company_id AND allocation_id=NEW.allocation_id AND event_kind IN ('INVOICE','CREDIT');
 IF NOT FOUND THEN
  RAISE EXCEPTION '% needs an earlier posting of the same allocation', NEW.event_kind USING ERRCODE='23514';
 END IF;
 IF NEW.event_kind='REVERSAL' THEN
  IF NEW.signed_quantity<>-p.signed_quantity OR NEW.signed_net<>-p.signed_net OR NEW.signed_discount<>-p.signed_discount
     OR NEW.signed_tax<>-p.signed_tax OR NEW.signed_gross<>-p.signed_gross THEN
   RAISE EXCEPTION 'A reversal must exactly negate the original posting' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
 END IF;
 IF EXISTS (SELECT 1 FROM reconciliation_events WHERE company_id=NEW.company_id
            AND allocation_id=NEW.allocation_id AND event_kind='REVERSAL') THEN
  RAISE EXCEPTION 'A reversed allocation cannot be corrected; post a new allocation' USING ERRCODE='23514';
 END IF;
 SELECT net_amount,quantity INTO a FROM invoice_po_line_allocations WHERE company_id=NEW.company_id AND id=NEW.allocation_id;
 SELECT COALESCE(sum(signed_net),0)+NEW.signed_net, COALESCE(sum(signed_quantity),0)+NEW.signed_quantity
  INTO v_net, v_qty FROM reconciliation_events WHERE company_id=NEW.company_id AND allocation_id=NEW.allocation_id;
 IF (p.event_kind='INVOICE' AND (v_net<0 OR v_net>a.net_amount OR v_qty<0 OR v_qty>a.quantity))
    OR (p.event_kind='CREDIT' AND (v_net>0 OR v_net<-a.net_amount OR v_qty>0 OR v_qty<-a.quantity)) THEN
  RAISE EXCEPTION 'Correction moves the allocation outside its authorised bounds' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
CREATE TRIGGER trg_ledger_adjustment_guard BEFORE INSERT ON reconciliation_events
 FOR EACH ROW EXECUTE FUNCTION docflow_ledger_adjustment_guard();

------------------------------------------------------------------------------
-- M1-12  Payments: approved invoices only; never above what is owed.
------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION docflow_payment_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_currency TEXT; v_total NUMERIC; v_status TEXT; v_paid NUMERIC; v_credit NUMERIC;
BEGIN
 SELECT i.currency,i.total_amount,d.status INTO v_currency,v_total,v_status
  FROM invoices i JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id
  WHERE i.company_id=NEW.company_id AND i.id=NEW.invoice_id FOR UPDATE OF i;
 IF v_currency IS DISTINCT FROM NEW.currency THEN
  RAISE EXCEPTION 'Payment currency does not match invoice currency' USING ERRCODE='23514';
 END IF;
 IF btrim(NEW.verified_evidence_ref)='' THEN
  RAISE EXCEPTION 'Verified payment evidence required' USING ERRCODE='23514';
 END IF;
 IF v_status IS DISTINCT FROM 'APPROVED' OR v_total IS NULL THEN
  RAISE EXCEPTION 'Payments can only be recorded against an approved invoice with a total' USING ERRCODE='23514';
 END IF;
 SELECT COALESCE(sum(amount),0) INTO v_paid FROM payment_events
  WHERE company_id=NEW.company_id AND invoice_id=NEW.invoice_id;
 SELECT COALESCE(credited_gross,0) INTO v_credit FROM v_invoice_outstanding
  WHERE company_id=NEW.company_id AND invoice_id=NEW.invoice_id;
 IF v_paid + NEW.amount > v_total - COALESCE(v_credit,0) THEN
  RAISE EXCEPTION 'Payment exceeds the outstanding amount (% + % > % - %)', v_paid, NEW.amount, v_total, v_credit
   USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;

------------------------------------------------------------------------------
-- M1-13  Four independent lifecycle statuses (section 6.17); gross basis.
------------------------------------------------------------------------------
ALTER TABLE invoices ADD COLUMN due_date DATE,
 ADD CONSTRAINT ck_invoices_due_date CHECK(due_date IS NULL OR invoice_date IS NULL OR due_date>=invoice_date);

CREATE VIEW v_invoice_payment_status WITH (security_invoker=true) AS
SELECT o.company_id,o.invoice_id,o.currency,o.invoice_gross,o.credited_gross,o.paid_gross,o.outstanding_gross,
 i.due_date,d.status AS document_status,
 CASE WHEN d.status<>'APPROVED' THEN NULL
      WHEN o.outstanding_gross<=0 THEN 'PAID'
      WHEN i.due_date IS NOT NULL AND i.due_date<CURRENT_DATE THEN 'OVERDUE'
      WHEN o.paid_gross>0 THEN 'PARTIALLY_PAID'
      ELSE 'UNPAID' END AS payment_status
FROM v_invoice_outstanding o
JOIN invoices i ON i.company_id=o.company_id AND i.id=o.invoice_id
JOIN documents d ON d.company_id=i.company_id AND d.id=i.document_id;

CREATE VIEW v_po_lifecycle_status WITH (security_invoker=true) AS
WITH po AS (
 SELECT p.company_id,p.id AS purchase_order_id,p.document_id,pd.project_id,
  (SELECT v.id FROM po_versions v WHERE v.company_id=p.company_id AND v.purchase_order_id=p.id AND v.is_effective) AS effective_version_id,
  EXISTS(SELECT 1 FROM po_versions v WHERE v.company_id=p.company_id AND v.purchase_order_id=p.id AND v.status='CANCELLED') AS has_cancelled_version,
  (SELECT e.status FROM po_status_events e WHERE e.company_id=p.company_id AND e.purchase_order_id=p.id
     AND e.lifecycle='EXECUTION' ORDER BY e.occurred_at DESC LIMIT 1) AS last_execution_event
 FROM purchase_orders p JOIN documents pd ON pd.company_id=p.company_id AND pd.id=p.document_id
), lines AS (
 SELECT po.purchase_order_id, sum(l.quantity) AS ordered_qty,
  COALESCE((SELECT sum(f.quantity) FROM fulfilment_events f JOIN po_version_lines l2 ON l2.company_id=f.company_id
            AND l2.id=f.po_version_line_id WHERE l2.po_version_id=po.effective_version_id),0) AS fulfilled_qty
 FROM po JOIN po_version_lines l ON l.company_id=po.company_id AND l.po_version_id=po.effective_version_id
 GROUP BY po.purchase_order_id, po.effective_version_id
), linked AS (
 SELECT po.purchase_order_id, ps.payment_status, i.document_id
 FROM po JOIN reconciliation_events e ON e.company_id=po.company_id AND e.po_version_id=po.effective_version_id
  AND e.event_kind='INVOICE'
 JOIN invoice_po_line_allocations a ON a.company_id=e.company_id AND a.id=e.allocation_id
 JOIN invoice_items it ON it.company_id=a.company_id AND it.id=a.invoice_item_id
 JOIN invoices i ON i.company_id=it.company_id AND i.id=it.invoice_id
 JOIN v_invoice_payment_status ps ON ps.company_id=i.company_id AND ps.invoice_id=i.id
 WHERE NOT EXISTS (SELECT 1 FROM reconciliation_events r WHERE r.company_id=e.company_id
                   AND r.allocation_id=e.allocation_id AND r.event_kind='REVERSAL')
)
SELECT po.company_id, po.purchase_order_id, po.effective_version_id,
 CASE WHEN po.last_execution_event='CANCELLED' OR (po.effective_version_id IS NULL AND po.has_cancelled_version) THEN 'CANCELLED'
      WHEN l.ordered_qty>0 AND l.fulfilled_qty>=l.ordered_qty THEN 'COMPLETED'
      WHEN l.fulfilled_qty>0 THEN 'PARTIALLY_COMPLETED'
      WHEN po.last_execution_event='IN_PROGRESS' THEN 'IN_PROGRESS'
      ELSE 'PENDING' END AS execution_status,
 CASE WHEN b.invoiced_gross IS NULL OR b.invoiced_gross=0 THEN 'NOT_INVOICED'
      WHEN b.invoiced_gross>b.ordered_gross THEN 'OVER_INVOICED'
      WHEN b.invoiced_gross=b.ordered_gross THEN 'FULLY_INVOICED'
      ELSE 'PARTIALLY_INVOICED' END AS invoicing_status,
 CASE WHEN NOT EXISTS (SELECT 1 FROM linked x WHERE x.purchase_order_id=po.purchase_order_id) THEN 'UNPAID'
      WHEN EXISTS (SELECT 1 FROM linked x WHERE x.purchase_order_id=po.purchase_order_id AND x.payment_status='OVERDUE') THEN 'OVERDUE'
      WHEN NOT EXISTS (SELECT 1 FROM linked x WHERE x.purchase_order_id=po.purchase_order_id
                       AND x.payment_status IS DISTINCT FROM 'PAID') THEN 'PAID'
      WHEN EXISTS (SELECT 1 FROM linked x WHERE x.purchase_order_id=po.purchase_order_id
                   AND x.payment_status IN ('PAID','PARTIALLY_PAID')) THEN 'PARTIALLY_PAID'
      ELSE 'UNPAID' END AS payment_status,
 CASE WHEN EXISTS (SELECT 1 FROM linked x JOIN documents d ON d.company_id=po.company_id AND d.id=x.document_id
                   WHERE x.purchase_order_id=po.purchase_order_id AND d.status IN ('UPLOADED','PROCESSING','PENDING_REVIEW','REVIEWED'))
        THEN 'UNDER_REVIEW'
      WHEN EXISTS (SELECT 1 FROM document_requirements r
                   WHERE r.company_id=po.company_id AND r.is_required
                     AND (r.project_id IS NULL OR r.project_id=po.project_id)
                     AND NOT EXISTS (SELECT 1 FROM documents d WHERE d.company_id=po.company_id AND d.archived_at IS NULL
                        AND d.doc_type=docflow_doc_type_for_label(r.document_type)
                        AND (d.id=po.document_id
                             OR (po.project_id IS NOT NULL AND d.project_id=po.project_id)
                             OR d.id IN (SELECT x.document_id FROM linked x WHERE x.purchase_order_id=po.purchase_order_id))))
        THEN 'MISSING_DOCUMENTS'
      ELSE 'COMPLETE' END AS document_status,
 b.ordered_gross, b.invoiced_gross, b.remaining_gross, b.invoicing_progress
FROM po
LEFT JOIN lines l ON l.purchase_order_id=po.purchase_order_id
LEFT JOIN v_po_balance b ON b.company_id=po.company_id AND b.po_version_id=po.effective_version_id;

------------------------------------------------------------------------------
-- M1-21  Extraction quality on field results (one row per extracted field).
------------------------------------------------------------------------------
DROP VIEW v_extraction_quality;
CREATE VIEW v_extraction_quality WITH (security_invoker=true) AS
SELECT f.company_id,f.field_name,x.language,f.method,
 count(*) FILTER (WHERE f.value IS NOT NULL)::bigint AS extracted_count,
 count(*) FILTER (WHERE f.value IS NOT NULL AND EXISTS (
  SELECT 1 FROM field_corrections c WHERE c.company_id=f.company_id AND c.run_id=f.run_id
   AND c.field_name=f.field_name))::bigint AS corrected_count,
 count(*) FILTER (WHERE f.value IS NULL)::bigint AS missing_count,
 count(*) FILTER (WHERE f.value IS NOT NULL AND f.evidence_count=0)::bigint AS no_evidence_count,
 avg(f.confidence)::numeric(5,4) AS mean_confidence
FROM extraction_field_results f
JOIN extraction_runs x ON x.company_id=f.company_id AND x.id=f.run_id
WHERE x.run_no=(SELECT max(r.run_no) FROM extraction_runs r WHERE r.company_id=x.company_id AND r.document_id=x.document_id)
GROUP BY f.company_id,f.field_name,x.language,f.method;

-- Latest AI result per field with its evidence boxes (review UI / API read).
CREATE VIEW v_document_ai_fields WITH (security_invoker=true) AS
SELECT f.company_id,f.document_id,x.run_no,x.contract_version,x.language,f.field_name,f.value,
 f.confidence,f.raw_confidence,f.method,f.reasons,f.evidence_count,
 COALESCE((SELECT jsonb_agg(jsonb_build_object('page',e.page,'bbox',jsonb_build_array(e.bbox_x0,e.bbox_y0,e.bbox_x1,e.bbox_y1),
   'text',e.source_text) ORDER BY e.page,e.bbox_y0,e.bbox_x0)
   FROM extraction_evidence e WHERE e.company_id=f.company_id AND e.run_id=f.run_id
    AND e.target='FIELD' AND e.field_name=f.field_name),'[]'::jsonb) AS evidence
FROM extraction_field_results f
JOIN extraction_runs x ON x.company_id=f.company_id AND x.id=f.run_id
WHERE x.run_no=(SELECT max(r.run_no) FROM extraction_runs r WHERE r.company_id=x.company_id AND r.document_id=x.document_id);

------------------------------------------------------------------------------
-- M1-14  Disconnect / retention purge of mailbox content (DB-02-T).
-- Keeps identities, hashes and provenance links needed for idempotency and
-- audit; never touches documents, invoices or ledger rows.
------------------------------------------------------------------------------
CREATE FUNCTION connection_purge_content(p_connection_id UUID, p_actor UUID, p_reason TEXT)
RETURNS JSONB LANGUAGE plpgsql AS $$
DECLARE v_company UUID; n_msg BIGINT; n_att BIGINT; n_thr BIGINT; n_cur BIGINT;
BEGIN
 IF p_reason IS NULL OR btrim(p_reason)='' THEN RAISE EXCEPTION 'A purge reason is required' USING ERRCODE='23514'; END IF;
 SELECT company_id INTO v_company FROM external_connections WHERE id=p_connection_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Connection not visible in this tenant' USING ERRCODE='23503'; END IF;
 UPDATE external_connections SET disconnected_at=COALESCE(disconnected_at,now()), credential_envelope_ref=NULL,
   readiness='EXTERNAL_ACCESS_PENDING' WHERE id=p_connection_id;
 DELETE FROM sync_cursors WHERE company_id=v_company AND connection_id=p_connection_id;
 GET DIAGNOSTICS n_cur=ROW_COUNT;
 UPDATE email_attachments a SET content_storage_ref=NULL, normalized_filename='[redacted]'
  FROM email_messages m WHERE m.company_id=a.company_id AND m.id=a.email_message_id
   AND m.company_id=v_company AND m.connection_id=p_connection_id
   AND (a.content_storage_ref IS NOT NULL OR a.normalized_filename<>'[redacted]');
 GET DIAGNOSTICS n_att=ROW_COUNT;
 UPDATE email_messages SET subject=NULL, sender_address=NULL, recipient_addresses=NULL, body_storage_ref=NULL,
   deleted_at=COALESCE(deleted_at,now())
  WHERE company_id=v_company AND connection_id=p_connection_id;
 GET DIAGNOSTICS n_msg=ROW_COUNT;
 UPDATE email_threads SET subject=NULL WHERE company_id=v_company AND connection_id=p_connection_id;
 GET DIAGNOSTICS n_thr=ROW_COUNT;
 INSERT INTO audit_logs(company_id,actor_user_id,action,entity_type,entity_id,outcome,details)
 VALUES(v_company,p_actor,'connection.purge','external_connection',p_connection_id,'SUCCESS',
   jsonb_build_object('reason',p_reason,'messages',n_msg,'attachments',n_att,'threads',n_thr,'cursors',n_cur));
 RETURN jsonb_build_object('messages',n_msg,'attachments',n_att,'threads',n_thr,'cursors',n_cur);
END;
$$;

------------------------------------------------------------------------------
-- RLS for the new tables; grants for views and functions.
------------------------------------------------------------------------------
SELECT docflow_secure_tenant_table('public.extraction_runs'::regclass);
SELECT docflow_secure_tenant_table('public.extraction_field_results'::regclass);
SELECT docflow_secure_tenant_table('public.ai_classifications'::regclass);
REVOKE UPDATE,DELETE ON extraction_runs,extraction_field_results,field_corrections FROM docflow_app;
GRANT SELECT ON v_invoice_payment_status,v_po_lifecycle_status,v_extraction_quality,v_document_ai_fields,
 v_current_approval_steps,v_ai_correction_feed TO docflow_app,docflow_readonly;
REVOKE ALL ON FUNCTION ai_store_extraction(UUID,JSONB,UUID), ai_record_correction(UUID,TEXT,TEXT,UUID),
 ai_store_classification(TEXT,UUID,JSONB), ai_store_anomalies(UUID,JSONB), ai_store_duplicates(UUID,JSONB),
 ai_store_match_candidates(UUID,JSONB,JSONB), connection_purge_content(UUID,UUID,TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ai_store_extraction(UUID,JSONB,UUID), ai_record_correction(UUID,TEXT,TEXT,UUID),
 ai_store_classification(TEXT,UUID,JSONB), ai_store_anomalies(UUID,JSONB), ai_store_duplicates(UUID,JSONB),
 ai_store_match_candidates(UUID,JSONB,JSONB), connection_purge_content(UUID,UUID,TEXT),
 docflow_doc_type_for_label(TEXT) TO docflow_app;

-- migrate:down

REVOKE ALL ON FUNCTION docflow_doc_type_for_label(TEXT) FROM docflow_app;
DROP FUNCTION connection_purge_content(UUID,UUID,TEXT);
DROP VIEW v_document_ai_fields;
DROP VIEW v_extraction_quality;
CREATE VIEW v_extraction_quality WITH (security_invoker=true) AS
SELECT e.company_id,e.field_name,d.language,e.method,
 count(*)::bigint AS extracted_count,
 count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM field_corrections f WHERE f.company_id=e.company_id
  AND f.document_id=e.document_id AND f.field_name=e.field_name
 ))::bigint AS corrected_count,
 avg(e.confidence)::numeric(4,3) AS mean_confidence
FROM extraction_evidence e JOIN documents d ON d.company_id=e.company_id AND d.id=e.document_id
GROUP BY e.company_id,e.field_name,d.language,e.method;
GRANT SELECT ON v_extraction_quality TO docflow_app,docflow_readonly;
DROP VIEW v_po_lifecycle_status;
DROP VIEW v_invoice_payment_status;
ALTER TABLE invoices DROP CONSTRAINT ck_invoices_due_date, DROP COLUMN due_date;
CREATE OR REPLACE FUNCTION docflow_payment_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE invoice_currency TEXT;
BEGIN
 SELECT currency INTO invoice_currency FROM invoices
 WHERE company_id=NEW.company_id AND id=NEW.invoice_id;
 IF invoice_currency IS DISTINCT FROM NEW.currency THEN
  RAISE EXCEPTION 'Payment currency does not match invoice currency' USING ERRCODE='23514';
 END IF;
 IF btrim(NEW.verified_evidence_ref)='' THEN
  RAISE EXCEPTION 'Verified payment evidence required' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END;
$$;
DROP TRIGGER trg_ledger_adjustment_guard ON reconciliation_events;
DROP FUNCTION docflow_ledger_adjustment_guard();
DROP INDEX ux_ledger_one_reversal_per_allocation;
DROP INDEX ux_ledger_one_posting_per_allocation;
CREATE OR REPLACE FUNCTION docflow_allocation_post_guard() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE v_currency TEXT;
    v_effective BOOLEAN;
    v_decision TEXT;
    v_invoice UUID;
    v_decision_invoice UUID;
    v_decision_po_version UUID;
    v_source_currency TEXT;
BEGIN
 IF NEW.state='POSTED' THEN
  SELECT v.currency,v.is_effective INTO v_currency,v_effective
  FROM po_version_lines l JOIN po_versions v ON v.company_id=l.company_id AND v.id=l.po_version_id
  WHERE l.company_id=NEW.company_id AND l.id=NEW.po_version_line_id FOR UPDATE OF v;
  IF NOT FOUND OR NOT v_effective OR v_currency<>NEW.currency THEN
   RAISE EXCEPTION 'Allocation requires active PO version and matching currency' USING ERRCODE='23514';
  END IF;
  IF NEW.invoice_item_id IS NOT NULL THEN
   SELECT i.id,i.currency INTO v_invoice,v_source_currency FROM invoice_items l
    JOIN invoices i ON i.company_id=l.company_id AND i.id=l.invoice_id
    WHERE l.company_id=NEW.company_id AND l.id=NEW.invoice_item_id;
  ELSE
   SELECT cn.source_invoice_id,cn.currency INTO v_invoice,v_source_currency
   FROM credit_note_lines cl JOIN credit_notes cn ON cn.company_id=cl.company_id AND cn.id=cl.credit_note_id
   WHERE cl.company_id=NEW.company_id AND cl.id=NEW.credit_note_line_id;
  END IF;
  IF v_source_currency IS DISTINCT FROM NEW.currency THEN
   RAISE EXCEPTION 'Source line currency mismatch' USING ERRCODE='23514';
  END IF;
  SELECT decision,invoice_id,po_version_id INTO v_decision,v_decision_invoice,v_decision_po_version
   FROM matching_decisions WHERE company_id=NEW.company_id AND id=NEW.matching_decision_id;
  IF v_decision NOT IN ('CONFIRM','MANUAL') OR v_decision IS NULL
     OR v_decision_invoice IS DISTINCT FROM v_invoice
     OR v_decision_po_version IS DISTINCT FROM
      (SELECT po_version_id FROM po_version_lines WHERE id=NEW.po_version_line_id AND company_id=NEW.company_id) THEN
   RAISE EXCEPTION 'Human matching decision must match source invoice and current PO version' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$$;
DROP FUNCTION ai_store_match_candidates(UUID,JSONB,JSONB);
DROP TRIGGER trg_candidates_immutable ON matching_candidates;
DROP FUNCTION docflow_candidate_immutable();
DROP INDEX ix_candidates_invoice;
ALTER TABLE matching_candidates DROP COLUMN ai_recommendation, DROP COLUMN candidate_rank,
 DROP COLUMN proposed_line_links, DROP COLUMN anchors, DROP COLUMN reasons, DROP COLUMN raw_score;
DROP FUNCTION ai_store_duplicates(UUID,JSONB);
DROP FUNCTION ai_store_anomalies(UUID,JSONB);
ALTER TABLE anomaly_flags DROP CONSTRAINT ck_anomaly_resolution_note;
DROP FUNCTION ai_store_classification(TEXT,UUID,JSONB);
DROP TABLE ai_classifications;
DROP FUNCTION docflow_classification_subject_guard();
DROP VIEW v_current_approval_steps;
DROP VIEW v_ai_correction_feed;
DROP TRIGGER trg_po_items_revision ON po_items;
DROP TRIGGER trg_purchase_orders_revision ON purchase_orders;
DROP TRIGGER trg_invoice_items_revision ON invoice_items;
DROP TRIGGER trg_invoices_revision ON invoices;
DROP FUNCTION docflow_bump_document_revision();
DROP FUNCTION ai_record_correction(UUID,TEXT,TEXT,UUID);
DROP FUNCTION docflow_same_value(TEXT,TEXT);
DROP TRIGGER trg_field_corrections_immutable ON field_corrections;
GRANT UPDATE,DELETE ON field_corrections TO docflow_app;
ALTER TABLE field_corrections DROP CONSTRAINT fk_corrections_run, DROP COLUMN document_revision,
 DROP COLUMN ai_had_evidence, DROP COLUMN ai_method, DROP COLUMN run_id;
DROP FUNCTION ai_store_extraction(UUID,JSONB,UUID);
DROP FUNCTION docflow_evidence_box_ok(JSONB);
DROP INDEX ix_evidence_run;
ALTER TABLE extraction_evidence DROP CONSTRAINT fk_evidence_run, DROP COLUMN line_no, DROP COLUMN run_id;
DROP TABLE extraction_field_results;
DROP TABLE extraction_runs;
DROP FUNCTION docflow_extraction_history_immutable();
DROP FUNCTION jobs_fail(UUID,TEXT);
DROP FUNCTION jobs_complete(UUID);
CREATE OR REPLACE FUNCTION jobs_claim_next(p_worker_id TEXT)
RETURNS TABLE(job_id UUID,company_id UUID,document_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF btrim(p_worker_id)='' THEN RAISE EXCEPTION 'worker required'; END IF;
 RETURN QUERY WITH candidate AS (
 SELECT j.id FROM public.processing_jobs j
 WHERE j.company_id = NULLIF(current_setting('app.company_id',true),'')::uuid
 AND j.status='QUEUED' AND j.run_after<=now() AND j.attempts<j.max_attempts
 ORDER BY j.run_after,j.created_at FOR UPDATE SKIP LOCKED LIMIT 1
 )
 UPDATE public.processing_jobs j SET status='RUNNING', attempts=attempts+1,
 locked_by=p_worker_id,locked_at=now() FROM candidate c WHERE j.id=c.id
 RETURNING j.id,j.company_id,j.document_id;
END;
$$;
CREATE OR REPLACE FUNCTION jobs_requeue_stuck(p_older_than INTERVAL) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE changed BIGINT;
BEGIN
 IF p_older_than <= INTERVAL '0 second' THEN RAISE EXCEPTION 'Positive interval required'; END IF;
 UPDATE public.processing_jobs j SET
   status=CASE WHEN attempts>=max_attempts THEN 'DEAD' ELSE 'QUEUED' END,
   locked_by=NULL,locked_at=NULL,run_after=now(),
   finished_at=CASE WHEN attempts>=max_attempts THEN now() ELSE NULL END
 WHERE j.company_id=NULLIF(current_setting('app.company_id',true),'')::uuid
   AND j.status='RUNNING' AND j.locked_at < now()-p_older_than;
 GET DIAGNOSTICS changed=ROW_COUNT;
 RETURN changed;
END;
$$;
ALTER FUNCTION jobs_claim_next(TEXT) OWNER TO docflow_owner;
ALTER FUNCTION jobs_requeue_stuck(INTERVAL) OWNER TO docflow_owner;
DROP FUNCTION docflow_doc_type_for_label(TEXT);
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM documents WHERE doc_type='UNKNOWN') THEN
  RAISE EXCEPTION 'Reclassify UNKNOWN documents before rolling back migration 138';
 END IF;
END $$;
ALTER TABLE documents DROP CONSTRAINT ck_documents_type;
ALTER TABLE documents ADD CONSTRAINT ck_documents_type CHECK(doc_type IN (
 'INVOICE','PO','CREDIT_NOTE','CONTRACT','QUOTATION','DELIVERY_NOTE','PO_AMENDMENT',
 'PO_CANCELLATION','PAYMENT_CONFIRMATION','OTHER'
));
ALTER TABLE company_settings
  ALTER COLUMN dual_approval_threshold SET DEFAULT 100000.00,
  ALTER COLUMN duplicate_window_days SET DEFAULT 90;
