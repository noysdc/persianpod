-- PersianPod admin operations suite (additive, merge-safe).
ALTER TABLE registration_submissions ADD COLUMN source TEXT NOT NULL DEFAULT 'website';
ALTER TABLE registration_submissions ADD COLUMN duplicate_key TEXT NOT NULL DEFAULT '';
ALTER TABLE registration_submissions ADD COLUMN notes TEXT NOT NULL DEFAULT '';
ALTER TABLE registration_submissions ADD COLUMN updated_at INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_registration_duplicate_key ON registration_submissions(duplicate_key);
CREATE INDEX IF NOT EXISTS idx_registration_source ON registration_submissions(source, received_at DESC);
CREATE TABLE IF NOT EXISTS podcast_revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,slug TEXT NOT NULL,path TEXT NOT NULL,action TEXT NOT NULL,previous_content TEXT NOT NULL,created_at INTEGER NOT NULL,restored_at INTEGER,commit_sha TEXT);
CREATE INDEX IF NOT EXISTS idx_podcast_revisions_slug ON podcast_revisions(slug,created_at DESC);
CREATE TABLE IF NOT EXISTS rss_health_checks(id INTEGER PRIMARY KEY AUTOINCREMENT,slug TEXT NOT NULL,rss TEXT NOT NULL DEFAULT '',health TEXT NOT NULL,http_status INTEGER,message TEXT NOT NULL DEFAULT '',checked_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_rss_health_slug ON rss_health_checks(slug,checked_at DESC);
CREATE TABLE IF NOT EXISTS rss_monitor_state(id INTEGER PRIMARY KEY CHECK(id=1),cursor INTEGER NOT NULL DEFAULT 0,last_run INTEGER);
INSERT OR IGNORE INTO rss_monitor_state(id,cursor,last_run) VALUES(1,0,NULL);
CREATE TABLE IF NOT EXISTS telegram_queue(id INTEGER PRIMARY KEY AUTOINCREMENT,slug TEXT NOT NULL UNIQUE,status TEXT NOT NULL DEFAULT 'queued',note TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,last_attempt_at INTEGER,scheduled_at INTEGER);
CREATE INDEX IF NOT EXISTS idx_telegram_queue_status ON telegram_queue(status,scheduled_at);
CREATE TABLE IF NOT EXISTS admin_sessions(nonce TEXT PRIMARY KEY,created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,user_agent_hash TEXT NOT NULL DEFAULT '',role TEXT NOT NULL DEFAULT 'admin',username TEXT NOT NULL DEFAULT 'owner',revoked_at INTEGER);
CREATE INDEX IF NOT EXISTS idx_admin_sessions_expiry ON admin_sessions(expires_at);
CREATE TABLE IF NOT EXISTS admin_security(id INTEGER PRIMARY KEY CHECK(id=1),totp_secret TEXT NOT NULL DEFAULT '',totp_enabled INTEGER NOT NULL DEFAULT 0,updated_at INTEGER NOT NULL);
INSERT OR IGNORE INTO admin_security(id,totp_secret,totp_enabled,updated_at) VALUES(1,'',0,0);

CREATE TABLE IF NOT EXISTS admin_users (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 username TEXT NOT NULL UNIQUE,
 password_salt TEXT NOT NULL,
 password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','editor','analyst')),
 active INTEGER NOT NULL DEFAULT 1,
 created_at INTEGER NOT NULL,
 updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_admin_users_active ON admin_users(active,role);
