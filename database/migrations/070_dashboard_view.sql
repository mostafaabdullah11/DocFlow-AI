-- migrate:up
CREATE VIEW v_dashboard_counts AS
SELECT
    c.id AS company_id,
    COUNT(d.id)::BIGINT AS total_uploaded_documents,
    COUNT(d.id) FILTER (
        WHERE d.status IN ('PENDING_REVIEW','REVIEWED','APPROVED','DUPLICATE')
    )::BIGINT AS total_processed_documents,
    COUNT(d.id) FILTER (WHERE d.status = 'PENDING_REVIEW')::BIGINT AS awaiting_review_documents,
    COUNT(d.id) FILTER (WHERE d.status = 'APPROVED')::BIGINT AS approved_documents,
    COUNT(d.id) FILTER (
        WHERE d.status = 'DUPLICATE'
           OR EXISTS (
                SELECT 1 FROM duplicate_flags f
                WHERE f.company_id = d.company_id
                  AND f.document_id = d.id
                  AND f.resolution = 'UNRESOLVED'
           )
    )::BIGINT AS potential_duplicate_documents,
    COUNT(d.id) FILTER (
        WHERE EXISTS (
             SELECT 1 FROM validation_issues v
             WHERE v.company_id = d.company_id
               AND v.document_id = d.id
               AND v.severity = 'WARNING'
        )
    )::BIGINT AS documents_with_validation_warnings
FROM companies c
LEFT JOIN documents d ON d.company_id = c.id
GROUP BY c.id;

-- migrate:down
DROP VIEW v_dashboard_counts;
