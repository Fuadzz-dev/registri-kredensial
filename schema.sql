CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signing_keys (
  key_id TEXT PRIMARY KEY,
  public_key_pem TEXT NOT NULL,
  fingerprint_sha256 TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'aktif' CHECK(status IN ('aktif','nonaktif')),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credentials (
  credential_id TEXT PRIMARY KEY,
  nama TEXT NOT NULL,
  nim TEXT NOT NULL,
  program_studi TEXT NOT NULL,
  nilai_gelar TEXT,
  nilai_akhir TEXT,
  gelar TEXT,
  tanggal_terbit TEXT NOT NULL,
  canonical_json TEXT NOT NULL,
  doc_hash TEXT NOT NULL,
  signature TEXT NOT NULL,
  key_id TEXT NOT NULL REFERENCES signing_keys(key_id),
  issued_by INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'aktif' CHECK(status IN ('aktif','revoked')),
  revoked_at TEXT,
  revoke_reason TEXT,
  status_signature TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  waktu TEXT NOT NULL,
  aksi TEXT NOT NULL CHECK(aksi IN ('ISSUE','VERIFY','REVOKE')),
  credential_id TEXT,
  petugas_id INTEGER,
  hasil TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_credential ON audit_log(credential_id);
