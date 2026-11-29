-- Fictional, deterministic seed data. Never use test-only password placeholders to log in.
-- Apply AFTER dbmate up (on an empty dev or dedicated test database).
-- Intentionally invalid financial values are allowed for later application validation.
BEGIN;

INSERT INTO companies (id, name, default_currency) VALUES
('525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'Nile Trading (Demo)', 'EGP'),
('8a50a340-cda6-562c-9754-1f1b4c4d37fd', 'Delta Supplies (Demo)', 'EGP')
ON CONFLICT (id) DO NOTHING;

INSERT INTO users (id, company_id, email, full_name, password_hash, role, is_active) VALUES
('f99a290f-a883-5df6-8bda-bf7360528ce4', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'admin@nile.example.invalid', 'Nile Demo Admin', 'DISABLED_DEMO_ACCOUNT_NOT_A_REAL_HASH', 'ADMIN', FALSE),
('f88f6dac-fd54-521f-888e-805957fe41c8', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'employee@nile.example.invalid', 'Nile Demo Employee', 'DISABLED_DEMO_ACCOUNT_NOT_A_REAL_HASH', 'EMPLOYEE', FALSE),
('5708af15-4fb9-51ec-b28c-c854e9f08e4c', '8a50a340-cda6-562c-9754-1f1b4c4d37fd', 'admin@delta.example.invalid', 'Delta Demo Admin', 'DISABLED_DEMO_ACCOUNT_NOT_A_REAL_HASH', 'ADMIN', FALSE)
ON CONFLICT (id) DO NOTHING;

INSERT INTO documents (id, company_id, uploaded_by, doc_type, status, extraction_outcome, original_filename, mime_type, size_bytes, sha256, file_data, ocr_text, ai_raw, error_message, reviewed_by, reviewed_at, approved_by, approved_at) VALUES
('2d163c36-2e11-51a1-84e0-077118baef1c', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f99a290f-a883-5df6-8bda-bf7360528ce4', 'INVOICE', 'PENDING_REVIEW', 'SUCCESS', 'inv_valid.pdf', 'application/pdf', 69, 'b9bcd98887a61c3106050917d64d88155dc8f81643f8240da8ca2a4ab3031b8f', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a696e765f76616c69640a2525454f46','hex'), 'Sample extracted content for inv_valid', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL),
('0d1d8d78-8b84-57d5-b296-51c2cb8a0710', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f88f6dac-fd54-521f-888e-805957fe41c8', 'INVOICE', 'PENDING_REVIEW', 'SUCCESS', 'inv_invalid_total.pdf', 'application/pdf', 77, 'b547d09f87fbd9df89c0171274c126192af3dfe8ac4f0449993054a3e1ce9c7d', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a696e765f696e76616c69645f746f74616c0a2525454f46','hex'), 'Sample extracted content for inv_invalid_total', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL),
('70f8eadd-7e16-5083-8ed3-ad005993f62f', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f99a290f-a883-5df6-8bda-bf7360528ce4', 'INVOICE', 'PENDING_REVIEW', 'SUCCESS', 'inv_duplicate.pdf', 'application/pdf', 69, 'b9bcd98887a61c3106050917d64d88155dc8f81643f8240da8ca2a4ab3031b8f', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a696e765f76616c69640a2525454f46','hex'), 'Sample extracted content for inv_duplicate', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL),
('87c4b7ba-641c-5b81-b99b-33aae6d99c47', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f99a290f-a883-5df6-8bda-bf7360528ce4', 'PO', 'REVIEWED', 'SUCCESS', 'po_100x50.pdf', 'application/pdf', 69, '6fa0c77d2719072de2aeb29ab1f4873069235fa702ab4b179aa1fbac7e3a20af', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a706f5f3130307835300a2525454f46','hex'), 'Sample extracted content for po_100x50', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL),
('3dea80d0-a09e-5fd1-9beb-d9c2985704c4', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f88f6dac-fd54-521f-888e-805957fe41c8', 'INVOICE', 'REVIEWED', 'SUCCESS', 'inv_100x55.pdf', 'application/pdf', 70, 'cd3d5393175c1da53b0c71229a9b670cc782cab858399d1f5fa59d845fe5c06d', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a696e765f3130307835350a2525454f46','hex'), 'Sample extracted content for inv_100x55', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL),
('078175c3-60c7-5bf4-92cb-84517e3fbf3f', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f99a290f-a883-5df6-8bda-bf7360528ce4', 'INVOICE', 'APPROVED', 'SUCCESS', 'inv_approved.pdf', 'application/pdf', 72, '82855663e0562745820557ab2ef30288fc0216054eea3fb6da611d5544f1dbd3', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a696e765f617070726f7665640a2525454f46','hex'), 'Sample extracted content for inv_approved', '{"source":"seed"}'::jsonb, NULL, 'f99a290f-a883-5df6-8bda-bf7360528ce4', '2026-10-29 09:00:00+02'::timestamptz, 'f99a290f-a883-5df6-8bda-bf7360528ce4', '2026-10-29 11:00:00+02'::timestamptz),
('01a91765-77ec-5051-8ff1-ec9d2cb4f03d', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f88f6dac-fd54-521f-888e-805957fe41c8', 'PO', 'PROCESSING', NULL, 'processing_doc.pdf', 'application/pdf', 74, '8bfe4a60ba95f0ced15a0876d1d3bd42ebc8a073fb4a50cf2625b87a62cd5eff', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a70726f63657373696e675f646f630a2525454f46','hex'), NULL, NULL, NULL, NULL, NULL, NULL, NULL),
('135a418d-5aec-5f3b-b438-4423f42fb605', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'f88f6dac-fd54-521f-888e-805957fe41c8', 'INVOICE', 'UPLOADED', NULL, 'uploaded_doc.pdf', 'application/pdf', 72, '0d5395d5c31ab7308107569c3f0aa6f2154a7007b395d89fe479e5c393ce9d92', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a75706c6f616465645f646f630a2525454f46','hex'), NULL, NULL, NULL, NULL, NULL, NULL, NULL),
('b8196e7c-a965-5ca6-89fd-6ad016517846', '8a50a340-cda6-562c-9754-1f1b4c4d37fd', '5708af15-4fb9-51ec-b28c-c854e9f08e4c', 'INVOICE', 'PENDING_REVIEW', 'SUCCESS', 'b_invoice.pdf', 'application/pdf', 69, '6826aaa279b8c368acc166f579682834062b641b0beae3b3455dc66f58e89956', decode('255044462d312e340a25446f63466c6f772066696374696f6e616c20666978747572650a312030206f626a3c3c3e3e656e646f626a0a625f696e766f6963650a2525454f46','hex'), 'Sample extracted content for b_invoice', '{"source":"seed"}'::jsonb, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT (id) DO NOTHING;

INSERT INTO invoices (id, company_id, document_id, invoice_number, supplier_name, invoice_date, currency, subtotal, tax_amount, discount_amount, total_amount, field_confidence, normalized_number, normalized_supplier) VALUES
('8df5f0ab-4fac-5faa-ba79-8d4178939e20', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '2d163c36-2e11-51a1-84e0-077118baef1c', 'INV-2026-105', 'ABC Supplies', '2026-10-20', 'EGP', 3000, 420, 0, 3420, '{"header.total_amount":0.98}'::jsonb, 'INV2026105', 'abc supplies'),
('c5c7a140-2124-5430-a624-4bcc98992f0e', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '0d1d8d78-8b84-57d5-b296-51c2cb8a0710', 'INV-2026-106', 'Demo Material Co', '2026-10-21', 'EGP', 600, 84, 0, 999, '{"header.total_amount":0.63}'::jsonb, 'INV2026106', 'demo material co'),
('d1a50490-5621-547c-9b9c-631f3ca2c691', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '70f8eadd-7e16-5083-8ed3-ad005993f62f', 'INV-2026-105', 'ABC Supplies', '2026-10-20', 'EGP', 3000, 420, 0, 3420, NULL, 'INV2026105', 'abc supplies'),
('fade40b8-e0c2-56d1-9733-d324009bb63a', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '3dea80d0-a09e-5fd1-9beb-d9c2985704c4', 'INV-2026-107', 'Wholesale Outlet', '2026-10-22', 'EGP', 5500, 0, 0, 5500, NULL, 'INV2026107', 'wholesale outlet'),
('2592af05-fec5-5f69-ae5b-37153aec8a7a', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '078175c3-60c7-5bf4-92cb-84517e3fbf3f', 'INV-2026-108', 'Fast Office', '2026-10-23', 'EGP', 250, 0, 0, 250, NULL, 'INV2026108', 'fast office'),
('2a41ec41-8f8d-52e5-aa0b-9cdb0650d213', '8a50a340-cda6-562c-9754-1f1b4c4d37fd', 'b8196e7c-a965-5ca6-89fd-6ad016517846', 'INV-2026-105', 'ABC Supplies', '2026-10-24', 'EGP', 700, 0, 0, 700, NULL, 'INV2026105', 'abc supplies')
ON CONFLICT (id) DO NOTHING;

INSERT INTO invoice_items (id, company_id, invoice_id, line_no, description, quantity, unit_price, line_total) VALUES
('11ac1f94-28b4-5403-a2b6-41072ba9fc13', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '8df5f0ab-4fac-5faa-ba79-8d4178939e20', 1, 'Office equipment 1', 1, 1000, 1000),
('8e12e688-77ff-5b25-aea7-e0378af9afcc', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '8df5f0ab-4fac-5faa-ba79-8d4178939e20', 2, 'Office equipment 2', 1, 1000, 1000),
('6180e36c-a505-595b-9ec5-d092ec71e5cc', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '8df5f0ab-4fac-5faa-ba79-8d4178939e20', 3, 'Office equipment 3', 1, 1000, 1000),
('99d4c827-cb22-52b4-a349-dc666f353779', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'c5c7a140-2124-5430-a624-4bcc98992f0e', 1, 'Catalog supplies', 3, 200, 600),
('d3d20ba9-958c-5440-919c-05eadf431069', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'fade40b8-e0c2-56d1-9733-d324009bb63a', 1, 'Widgets', 100, 55, 5500),
('f6be9b63-3b49-5b2e-bea0-257b8f706226', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '2592af05-fec5-5f69-ae5b-37153aec8a7a', 1, 'Paper reams', 5, 50, 250),
('33a93a8d-aead-5b37-b423-7abeb92adc17', '8a50a340-cda6-562c-9754-1f1b4c4d37fd', '2a41ec41-8f8d-52e5-aa0b-9cdb0650d213', 1, 'Cables', 7, 100, 700)
ON CONFLICT (id) DO NOTHING;

INSERT INTO purchase_orders (id, company_id, document_id, po_number, supplier_name, order_date, currency, total_amount, field_confidence, normalized_number, normalized_supplier) VALUES
('27c466e1-49e4-56ef-8a1b-f94aabce88d6', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '87c4b7ba-641c-5b81-b99b-33aae6d99c47', 'PO-2026-500', 'Wholesale Outlet', '2026-10-19', 'EGP', 5000, '{"header.total_amount":0.97}'::jsonb, 'PO2026500', 'wholesale outlet')
ON CONFLICT (id) DO NOTHING;

INSERT INTO po_items (id, company_id, purchase_order_id, line_no, description, quantity, unit_price, line_total) VALUES
('469f2e6d-b731-5d76-8adf-1273dd2f93bf', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '27c466e1-49e4-56ef-8a1b-f94aabce88d6', 1, 'Widgets', 100, 50, 5000)
ON CONFLICT (id) DO NOTHING;

INSERT INTO po_matches (id, company_id, invoice_id, purchase_order_id, result, differences, created_by, created_at) VALUES
('bd52ece4-6d3a-5420-afdb-710fcf07086e', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', 'fade40b8-e0c2-56d1-9733-d324009bb63a', '27c466e1-49e4-56ef-8a1b-f94aabce88d6', 'HAS_DIFFERENCES', '{"unit_price":{"invoice":55,"po":50},"quantity":100,"total_difference":500}'::jsonb, 'f88f6dac-fd54-521f-888e-805957fe41c8', '2026-10-27 10:00:00+02'::timestamptz)
ON CONFLICT (id) DO NOTHING;

INSERT INTO validation_issues (id, company_id, document_id, rule_code, severity, field_key, line_no, message, is_acknowledged, acknowledged_by, acknowledged_at, note) VALUES
('6089bb3b-b49a-5597-bb95-9be3bbf6bf1a', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '0d1d8d78-8b84-57d5-b296-51c2cb8a0710', 'TOTAL_MISMATCH', 'ERROR', 'total_amount', NULL, 'Expected 684 EGP but invoice declares 999 EGP', FALSE, NULL, NULL, NULL),
('59f982a2-8774-5563-be51-2eab42f113fa', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '3dea80d0-a09e-5fd1-9beb-d9c2985704c4', 'PRICE_DIFFERENCE', 'WARNING', 'unit_price', 1, 'Invoice unit price 55 differs from PO price 50', FALSE, NULL, NULL, NULL),
('5862b278-9b68-517b-bf8a-0fb134677f58', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '3dea80d0-a09e-5fd1-9beb-d9c2985704c4', 'PRICE_REVIEW', 'WARNING', 'line_total', 1, 'Manual approval required for difference of 500 EGP', TRUE, 'f99a290f-a883-5df6-8bda-bf7360528ce4', '2026-10-28 10:00:00+02'::timestamptz, 'Reviewed in demo')
ON CONFLICT (id) DO NOTHING;

INSERT INTO duplicate_flags (id, company_id, document_id, matched_document_id, basis, resolution, resolved_by, resolved_at) VALUES
('f610d4d1-3338-594c-aa7b-51045c10fe02', '525a9d7c-9d45-51df-acc3-4f924c36cdf9', '70f8eadd-7e16-5083-8ed3-ad005993f62f', '2d163c36-2e11-51a1-84e0-077118baef1c', 'SAME_SUPPLIER_AND_NUMBER', 'UNRESOLVED', NULL, NULL)
ON CONFLICT (id) DO NOTHING;

COMMIT;
