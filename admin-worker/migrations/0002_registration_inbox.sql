CREATE TABLE IF NOT EXISTS registration_submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received_at INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  title TEXT NOT NULL DEFAULT '',
  rss TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  markdown TEXT NOT NULL,
  logo BLOB,
  logo_mime TEXT NOT NULL DEFAULT '',
  email_status TEXT NOT NULL DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS idx_registration_received ON registration_submissions(received_at DESC);
CREATE INDEX IF NOT EXISTS idx_registration_status ON registration_submissions(status, received_at DESC);
