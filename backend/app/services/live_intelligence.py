"""Persistent intelligence analysis for PostgreSQL workspaces."""

import json

from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import sys

from fastapi import HTTPException
from sqlalchemy import text


READY_STATES = {
    "PENDING_REVIEW",
    "REVIEWED",
    "APPROVED",
}

EDITABLE_STATES = {
    "PENDING_REVIEW",
    "REVIEWED",
}


def ai_packages():

    root = str(
        Path(__file__).resolve().parents[3]
    )

    if root not in sys.path:
        sys.path.insert(0, root)

    try:

        from ai.intelligence import (
            anomalies,
            duplicates,
            hybrid_matching,
            suppliers,
        )

    except ImportError:

        raise HTTPException(
            503,
            "AI intelligence dependencies are unavailable.",
        ) from None

    return (
        anomalies,
        duplicates,
        hybrid_matching,
        suppliers,
    )


def json_value(value):

    return json.dumps(
        value,
        default=str,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
    )


def query_rows(session, sql, params):

    return [
        dict(row)
        for row in session.execute(
            text(sql),
            params,
        ).mappings()
    ]


def get_document(
    session,
    company_id,
    document_id,
    lock=False,
):

    suffix = " FOR UPDATE" if lock else ""

    row = session.execute(
        text("""
            SELECT
                id,
                company_id,
                uploaded_by,
                doc_type,
                status,
                updated_at,
                archived_at,
                risk_score,
                risk_level

            FROM documents

            WHERE company_id=:company
              AND id=:document
        """ + suffix),

        {
            "company": company_id,
            "document": document_id,
        },

    ).mappings().one_or_none()

    if row is None:

        raise HTTPException(
            404,
            "Document not found.",
        )

    return dict(row)


def require_editable(document):

    if (
        document["archived_at"] is not None
        or document["status"] not in EDITABLE_STATES
    ):

        raise HTTPException(
            409,
            "This document is not editable.",
        )


def check_revision(document, revision):

    if document["updated_at"] != revision:

        raise HTTPException(
            409,
            "Document changed. Refresh the workspace.",
        )


RECORDS_SQL = """
SELECT

    d.id::text AS id,

    d.original_filename AS name,

    d.doc_type AS kind,

    d.status,

    d.sha256,

    CASE
        WHEN length(d.ocr_text) <= 100000
        THEN d.ocr_text
        ELSE NULL
    END AS text,

    d.created_at::text AS uploaded_at,

    d.updated_at AS revision,

    coalesce(
        i.invoice_number,
        p.po_number
    ) AS number,

    coalesce(
        i.invoice_date,
        p.order_date
    )::text AS date,

    coalesce(
        i.supplier_name,
        p.supplier_name
    ) AS supplier_name,

    coalesce(
        i.currency,
        p.currency
    ) AS currency,

    coalesce(
        i.total_amount,
        p.total_amount
    ) AS total_amount,

    i.subtotal,

    i.tax_amount,

    i.discount_amount,

    i.po_reference,

    CASE

        WHEN d.doc_type='INVOICE' THEN (

            SELECT coalesce(

                jsonb_agg(

                    jsonb_build_object(
                        'description', li.description,
                        'quantity', li.quantity::text,
                        'unit_price', li.unit_price::text,
                        'line_total', li.line_total::text
                    )

                    ORDER BY li.line_no

                ),

                '[]'::jsonb

            )

            FROM invoice_items li

            WHERE li.company_id=d.company_id
              AND li.invoice_id=i.id

        )

        ELSE (

            SELECT coalesce(

                jsonb_agg(

                    jsonb_build_object(
                        'description', li.description,
                        'quantity', li.quantity::text,
                        'unit_price', li.unit_price::text,
                        'line_total', li.line_total::text
                    )

                    ORDER BY li.line_no

                ),

                '[]'::jsonb

            )

            FROM po_items li

            WHERE li.company_id=d.company_id
              AND li.purchase_order_id=p.id
        )

    END AS items

FROM documents d

LEFT JOIN invoices i
  ON i.company_id=d.company_id
 AND i.document_id=d.id

LEFT JOIN purchase_orders p
  ON p.company_id=d.company_id
 AND p.document_id=d.id

WHERE d.company_id=:company

  AND d.archived_at IS NULL

  AND d.status IN (
      'PENDING_REVIEW',
      'REVIEWED',
      'APPROVED'
  )

  AND (
      i.id IS NOT NULL
      OR p.id IS NOT NULL
  )
"""


def canonical_record(
    session,
    company_id,
    document_id,
):

    records = query_rows(
        session,
        RECORDS_SQL + """
            AND d.id=:document
        """,
        {
            "company": company_id,
            "document": document_id,
        },
    )

    if not records:

        raise HTTPException(
            409,
            "Structured extraction is required before analysis.",
        )

    return records[0]


def candidate_records(
    session,
    company_id,
    document_id,
    kind,
):

    limit = 500 if kind == "INVOICE" else 100

    result = query_rows(
        session,
        RECORDS_SQL + """
            AND d.id<>:document

            AND d.doc_type=:kind

            AND (
                :kind='PO'

                OR d.created_at >=
                   now() - INTERVAL '365 days'
            )

            ORDER BY d.created_at DESC,d.id

            LIMIT :limit
        """,
        {
            "company": company_id,
            "document": document_id,
            "kind": kind,
            "limit": limit + 1,
        },
    )

    if len(result) > limit:

        raise HTTPException(
            422,
            "Analysis candidate limit exceeded. "
            "Indexed candidate selection is required.",
        )

    return result


def resolve_supplier(
    session,
    company_id,
    current,
    supplier_module,
):

    name = (
        current.get("supplier_name") or ""
    ).strip()

    table = (
        "invoices"
        if current["kind"] == "INVOICE"
        else "purchase_orders"
    )

    supplier_id = None

    if name:

        key = name.lower()

        existing = query_rows(
            session,
            """
            SELECT
                id,
                display_name AS name

            FROM suppliers

            WHERE company_id=:company
              AND normalized_key=:key
            """,
            {
                "company": company_id,
                "key": key,
            },
        )

        resolution = supplier_module.resolve_supplier(
            name,
            existing,
        )

        supplier_id = resolution.supplier_id

        if supplier_id is None:

            supplier_id = session.execute(
                text("""
                    INSERT INTO suppliers(
                        company_id,
                        display_name,
                        normalized_key
                    )

                    VALUES (
                        :company,
                        :name,
                        :key
                    )

                    ON CONFLICT(
                        company_id,
                        normalized_key
                    )

                    DO UPDATE SET
                        normalized_key=
                            EXCLUDED.normalized_key

                    RETURNING id
                """),
                {
                    "company": company_id,
                    "name": name,
                    "key": key,
                },
            ).scalar_one()

    session.execute(
        text(f"""
            UPDATE {table}

            SET supplier_id=:supplier

            WHERE company_id=:company
              AND document_id=:document
        """),
        {
            "company": company_id,
            "document": UUID(current["id"]),
            "supplier": supplier_id,
        },
    )

    return supplier_id


def correction_context(
    session,
    company_id,
    document_id,
):

    result = query_rows(
        session,
        """
        SELECT

            c.field_name AS field,

            c.ai_value AS old_value,

            c.human_value AS new_value,

            c.ai_confidence AS confidence,

            EXISTS (

                SELECT 1

                FROM extraction_evidence e

                WHERE e.company_id=c.company_id
                  AND e.document_id=c.document_id
                  AND e.field_name=c.field_name
                  AND e.created_at<=c.corrected_at

            ) AS has_evidence

        FROM field_corrections c

        WHERE c.company_id=:company
          AND c.document_id=:document

        ORDER BY c.corrected_at DESC

        LIMIT 100
        """,
        {
            "company": company_id,
            "document": document_id,
        },
    )

    for item in result:

        if item["confidence"] is not None:

            item["confidence"] = float(
                item["confidence"]
            )

    return result


def history_context(
    session,
    company_id,
    current,
    candidates,
    anomaly_module,
    supplier_module,
):

    supplier_key = supplier_module.supplier_key(
        current.get("supplier_name")
    )

    current_date = current.get("date")
    currency = current.get("currency")

    prior = [
        candidate

        for candidate in candidates

        if current_date

        and candidate.get("date")

        and candidate["date"] < current_date
    ]

    approved = [

        candidate

        for candidate in prior

        if candidate["status"] == "APPROVED"

        and currency

        and candidate["currency"] == currency

    ]

    same = [

        candidate

        for candidate in prior

        if supplier_key

        and supplier_module.supplier_key(
            candidate.get("supplier_name")
        ) == supplier_key

    ]

    supplier_history = [

        candidate

        for candidate in approved

        if candidate in same

    ]

    supplier_history.sort(
        key=lambda row: row["date"]
    )

    prices = {}
    tax_rates = []

    for candidate in supplier_history:

        for item in candidate["items"]:

            price = item.get("unit_price")

            if price is not None:

                prices[
                    anomaly_module.item_key(item)
                ] = price

        subtotal = candidate.get("subtotal")
        tax = candidate.get("tax_amount")

        if subtotal and subtotal > 0 and tax is not None:

            discount = (
                candidate.get("discount_amount")
                or Decimal("0")
            )

            base = subtotal - discount

            if base <= 0:
                base = subtotal

            tax_rates.append(
                float(tax / base)
            )

    settings = session.execute(
        text("""
            SELECT
                default_currency,
                dual_approval_threshold

            FROM company_settings

            WHERE company_id=:company
        """),
        {"company": company_id},
    ).mappings().one_or_none()

    threshold = None

    if (
        settings
        and currency == settings["default_currency"]
    ):

        threshold = settings[
            "dual_approval_threshold"
        ]

    context = {
        "supplier_totals": [

            candidate["total_amount"]

            for candidate in supplier_history

            if candidate["total_amount"] is not None

        ],

        "company_totals": [

            candidate["total_amount"]

            for candidate in approved

            if candidate["total_amount"] is not None

        ],

        "supplier_document_count": (

            len(same)
            if supplier_key and current_date
            else None

        ),

        "supplier_tax_rates": tax_rates,

        "last_prices": prices,

        "recent_invoices": [

            candidate

            for candidate in candidates

            if currency

            and candidate["currency"] == currency

        ] if supplier_key else [],

        "approver_limit": threshold,

        "today": date.today().isoformat(),
    }

    return context


def notify(
    session,
    company_id,
    document_id,
    event,
):

    if event == "N7":

        title = "Potential duplicate detected"

        body = (
            "A document has a potential duplicate. "
            "Human verification is required."
        )

    else:

        title = "High-risk document"

        body = (
            "An invoice has high-risk anomaly signals. "
            "Review its evidence before approval."
        )

    session.execute(
        text("""
            INSERT INTO notifications(

                company_id,
                user_id,
                event_code,
                title,
                body,
                entity_type,
                entity_id

            )

            SELECT

                u.company_id,
                u.id,
                :event,
                :title,
                :body,
                'document',
                d.id

            FROM users u

            JOIN documents d
              ON d.company_id=u.company_id
             AND d.id=:document

            LEFT JOIN user_notification_preferences pref
              ON pref.company_id=u.company_id
             AND pref.user_id=u.id
             AND pref.event_code=:event

            WHERE u.company_id=:company

              AND u.is_active=TRUE

              AND coalesce(
                  pref.in_app_enabled,
                  TRUE
              )=TRUE

              AND (

                  (
                      :event='N7'

                      AND (
                          u.id=d.uploaded_by

                          OR u.role='MANAGER'
                      )
                  )

                  OR (

                      :event='N8'

                      AND u.role IN (
                          'ADMIN',
                          'OWNER'
                      )
                  )

              )
        """),
        {
            "company": company_id,
            "document": document_id,
            "event": event,
            "title": title,
            "body": body,
        },
    )


def persist_duplicates(
    session,
    company_id,
    document_id,
    matches,
):

    params = {
        "company": company_id,
        "document": document_id,
    }

    active = set()

    inserted = 0

    for match in matches:

        candidate = UUID(
            str(match["candidate_id"])
        )

        active.add(candidate)

        explanation = {
            "engine": "AI_DUPLICATES_V2",
            "details": match["explanation"],
        }

        values = {
            **params,
            "candidate": candidate,
            "basis": match["basis"],
            "score": match["similarity_score"],
            "explanation": json_value(explanation),
        }

        new_id = session.execute(
            text("""
                INSERT INTO duplicate_flags(

                    company_id,
                    document_id,
                    matched_document_id,
                    basis,
                    similarity_score,
                    explanation,
                    resolution,
                    workspace_managed

                )

                VALUES (

                    :company,
                    :document,
                    :candidate,
                    :basis,
                    :score,
                    CAST(:explanation AS jsonb),
                    'UNRESOLVED',
                    FALSE

                )

                ON CONFLICT DO NOTHING

                RETURNING id
            """),
            values,
        ).scalar_one_or_none()

        if new_id is not None:

            inserted += 1

        else:

            # Preserve existing baseline decisions.
            # Reopen changed advanced evidence only.

            session.execute(
                text("""
                    UPDATE duplicate_flags

                    SET

                        similarity_score=:score,

                        explanation=
                            CAST(:explanation AS jsonb),

                        basis=CASE

                            WHEN workspace_managed=FALSE

                            THEN :basis

                            ELSE basis

                        END,

                        resolution=CASE

                            WHEN workspace_managed=FALSE

                             AND resolution='DISMISSED'

                             AND explanation IS DISTINCT FROM
                                 CAST(:explanation AS jsonb)

                            THEN 'UNRESOLVED'

                            ELSE resolution

                        END,

                        resolved_by=CASE

                            WHEN workspace_managed=FALSE

                             AND resolution='DISMISSED'

                             AND explanation IS DISTINCT FROM
                                 CAST(:explanation AS jsonb)

                            THEN NULL

                            ELSE resolved_by

                        END,

                        resolved_at=CASE

                            WHEN workspace_managed=FALSE

                             AND resolution='DISMISSED'

                             AND explanation IS DISTINCT FROM
                                 CAST(:explanation AS jsonb)

                            THEN NULL

                            ELSE resolved_at

                        END,

                        resolution_note=CASE

                            WHEN workspace_managed=FALSE

                             AND resolution='DISMISSED'

                             AND explanation IS DISTINCT FROM
                                 CAST(:explanation AS jsonb)

                            THEN NULL

                            ELSE resolution_note

                        END

                    WHERE company_id=:company

                      AND document_id=:document

                      AND matched_document_id=:candidate

                      AND resolution<>'CONFIRMED'
                """),
                values,
            )

    previous = query_rows(
        session,
        """
        SELECT
            id,
            matched_document_id

        FROM duplicate_flags

        WHERE company_id=:company
          AND document_id=:document
          AND workspace_managed=FALSE
          AND resolution='UNRESOLVED'

          AND explanation->>'engine'=
              'AI_DUPLICATES_V2'
        """,
        params,
    )

    for flag in previous:

        if flag["matched_document_id"] not in active:

            session.execute(
                text("""
                    DELETE FROM duplicate_flags

                    WHERE company_id=:company
                      AND id=:flag

                      AND resolution='UNRESOLVED'
                """),
                {
                    **params,
                    "flag": flag["id"],
                },
            )

    if inserted:

        notify(
            session,
            company_id,
            document_id,
            "N7",
        )


def recalculate_risk(
    session,
    company_id,
    document_id,
):

    params = {
        "company": company_id,
        "document": document_id,
    }

    flags = query_rows(
        session,
        """
        SELECT severity

        FROM anomaly_flags

        WHERE company_id=:company
          AND document_id=:document
          AND status='OPEN'
        """,
        params,
    )

    points = {
        "LOW": 10,
        "MEDIUM": 20,
        "HIGH": 40,
        "CRITICAL": 100,
    }

    score = min(
        100,
        sum(
            points[flag["severity"]]
            for flag in flags
        ),
    )

    level = (
        "HIGH"
        if score >= 60
        else "MEDIUM"
        if score >= 25
        else "LOW"
    )

    session.execute(
        text("""
            UPDATE documents

            SET risk_score=:score,

                risk_level=:level

            WHERE company_id=:company
              AND id=:document
        """),
        {
            **params,
            "score": score,
            "level": level,
        },
    )

    return score, level


def persist_anomalies(
    session,
    company_id,
    document_id,
    actor_id,
    signals,
):

    params = {
        "company": company_id,
        "document": document_id,
        "actor": actor_id,
    }

    # DB permits one OPEN flag per document/code.
    # Group multiple signals of the same type.

    grouped = {}

    for signal in signals:

        grouped.setdefault(
            signal["code"],
            [],
        ).append(signal)

    previous = query_rows(
        session,
        """
        SELECT *

        FROM anomaly_flags

        WHERE company_id=:company
          AND document_id=:document

        ORDER BY detected_at DESC,id DESC
        """,
        params,
    )

    open_flags = {

        row["code"]: row

        for row in previous

        if row["status"] == "OPEN"

    }

    for code, old in open_flags.items():

        if code not in grouped:

            session.execute(
                text("""
                    UPDATE anomaly_flags

                    SET status='RESOLVED',

                        resolved_by=:actor,

                        resolved_at=now(),

                        resolution_note=
                            'Signal no longer detected during reanalysis.'

                    WHERE company_id=:company
                      AND id=:flag
                      AND status='OPEN'
                """),
                {
                    **params,
                    "flag": old["id"],
                },
            )

    for code, items in grouped.items():

        evidence = {
            "engine": "AI_ANOMALIES_V2",
            "signals": items,
        }

        previous_same = next(
            (
                row

                for row in previous

                if row["code"] == code

                and row["evidence"] == evidence
            ),
            None,
        )

        if (
            code not in open_flags
            and previous_same is not None
            and previous_same["status"] == "DISMISSED"
        ):

            # A human already dismissed identical evidence.

            continue

        values = {
            **params,
            "code": code,
            "severity": items[0]["severity"],
            "explanation": "\n".join(
                item["explanation"]
                for item in items
            ),
            "evidence": json_value(evidence),
        }

        session.execute(
            text("""
                INSERT INTO anomaly_flags(

                    company_id,
                    document_id,
                    code,
                    severity,
                    explanation,
                    evidence,
                    status

                )

                VALUES (

                    :company,
                    :document,
                    :code,
                    :severity,
                    :explanation,
                    CAST(:evidence AS jsonb),
                    'OPEN'

                )

                ON CONFLICT(document_id,code)

                WHERE status='OPEN'

                DO UPDATE SET

                    severity=EXCLUDED.severity,

                    explanation=EXCLUDED.explanation,

                    evidence=EXCLUDED.evidence
            """),
            values,
        )

    return recalculate_risk(
        session,
        company_id,
        document_id,
    )


def persist_suggestions(
    session,
    company_id,
    document_id,
    current_revision,
    candidates,
    po_records,
):

    params = {
        "company": company_id,
        "document": document_id,
    }

    # Refresh active suggestions while retaining
    # previously dismissed records.

    session.execute(
        text("""
            DELETE FROM po_match_suggestions

            WHERE company_id=:company

              AND invoice_document_id=:document

              AND dismissed_at IS NULL
        """),
        params,
    )

    po_index = {
        item["id"]: item
        for item in po_records
    }

    for rank, candidate in enumerate(
        candidates,
        1,
    ):

        data = candidate.as_dict()

        po = po_index[
            str(candidate.po_id)
        ]

        data["invoice_revision"] = (
            current_revision.isoformat()
        )

        data["po_revision"] = (
            po["revision"].isoformat()
        )

        data["po_number"] = po["number"]

        data["po_supplier"] = po["supplier_name"]

        data["po_currency"] = po["currency"]

        data["po_total"] = po["total_amount"]

        session.execute(
            text("""
                INSERT INTO po_match_suggestions(

                    company_id,
                    invoice_document_id,
                    po_document_id,
                    rank,
                    score,
                    breakdown

                )

                VALUES (

                    :company,
                    :document,
                    :po,
                    :rank,
                    :score,
                    CAST(:breakdown AS jsonb)

                )

                ON CONFLICT(
                    invoice_document_id,
                    po_document_id,
                    rank
                )

                DO NOTHING
            """),
            {
                **params,
                "po": UUID(
                    str(candidate.po_id)
                ),
                "rank": rank,
                "score": round(
                    candidate.calibrated_confidence,
                    3,
                ),
                "breakdown": json_value(data),
            },
        )


def analyze_document(
    session,
    company_id,
    document_id,
    actor_id,
):

    (
        anomaly_module,
        duplicate_module,
        matching_module,
        supplier_module,
    ) = ai_packages()

    document = get_document(
        session,
        company_id,
        document_id,
        lock=True,
    )

    require_editable(document)

    current = canonical_record(
        session,
        company_id,
        document_id,
    )

    if len(current["items"]) > 100:

        raise HTTPException(
            422,
            "Analysis supports up to 100 items per document.",
        )

    supplier_id = resolve_supplier(
        session,
        company_id,
        current,
        supplier_module,
    )

    if current["kind"] != "INVOICE":

        return {
            "supplier_id": supplier_id,
            "invoice_analysis": False,
        }

    invoices = candidate_records(
        session,
        company_id,
        document_id,
        "INVOICE",
    )

    purchase_orders = candidate_records(
        session,
        company_id,
        document_id,
        "PO",
    )

    current["corrections"] = correction_context(
        session,
        company_id,
        document_id,
    )

    context = history_context(
        session,
        company_id,
        current,
        invoices,
        anomaly_module,
        supplier_module,
    )

    duplicate_candidates = [

        candidate

        for candidate in invoices

        if (

            candidate["sha256"] == current["sha256"]

            or (

                current["currency"]

                and candidate["currency"] ==
                    current["currency"]

            )

        )

    ]

    duplicate_matches = duplicate_module.find_duplicates(
        current,
        duplicate_candidates,
    )

    risk = anomaly_module.detect(
        current,
        context,
    )

    eligible_pos = [

        candidate

        for candidate in purchase_orders

        if len(candidate["items"]) <= 100

        and current["currency"]

        and candidate["currency"] == current["currency"]

    ]

    # The ranking is advisory.
    # It cannot create financial allocations.

    candidates = matching_module.rank(
        current,
        eligible_pos,
        top=3,
    )

    persist_duplicates(
        session,
        company_id,
        document_id,
        duplicate_matches,
    )

    score, level = persist_anomalies(
        session,
        company_id,
        document_id,
        actor_id,
        risk["signals"],
    )

    if (
        level == "HIGH"
        and document["risk_level"] != "HIGH"
    ):

        notify(
            session,
            company_id,
            document_id,
            "N8",
        )

    revision = session.execute(
        text("""
            UPDATE documents

            SET updated_at=clock_timestamp()

            WHERE company_id=:company
              AND id=:document

            RETURNING updated_at
        """),
        {
            "company": company_id,
            "document": document_id,
        },
    ).scalar_one()

    persist_suggestions(
        session,
        company_id,
        document_id,
        revision,
        candidates,
        eligible_pos,
    )

    return {
        "document_id": document_id,
        "supplier_id": supplier_id,
        "invoice_analysis": True,
        "risk_score": score,
        "risk_level": level,
        "duplicate_candidates": len(
            duplicate_matches
        ),
        "anomaly_signals": len(
            risk["signals"]
        ),
        "po_suggestions": len(candidates),
        "revision": revision,
    }