-- migrate:up

CREATE TABLE notifications (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 company_id UUID NOT NULL REFERENCES companies(id),
 user_id UUID NOT NULL,
 event_code TEXT NOT NULL CHECK(btrim(event_code)<>''),
 title TEXT NOT NULL,
 body TEXT NOT NULL,
 entity_type TEXT,
 entity_id UUID,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 read_at TIMESTAMPTZ,
 FOREIGN KEY(company_id,user_id) REFERENCES users(company_id,id),
 UNIQUE(company_id,id)
);
CREATE INDEX ix_notifications_unread ON notifications(user_id,read_at,created_at DESC);
CREATE TABLE user_notification_preferences (
 company_id UUID NOT NULL REFERENCES companies(id),
 user_id UUID NOT NULL,
 event_code TEXT NOT NULL,
 in_app_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 PRIMARY KEY(company_id,user_id,event_code),
 FOREIGN KEY(company_id,user_id) REFERENCES users(company_id,id)
);
SELECT docflow_secure_tenant_table('public.notifications'::regclass);
SELECT docflow_secure_tenant_table('public.user_notification_preferences'::regclass);

-- migrate:down

DROP TABLE user_notification_preferences;
DROP TABLE notifications;
