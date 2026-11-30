import base64, hmac, io, json, os, re, sqlite3, textwrap, uuid
from datetime import datetime
from functools import wraps
from pathlib import Path

import qrcode
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Signature import pss
from flask import (Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image as PdfImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from werkzeug.security import check_password_hash, generate_password_hash
from xml.sax.saxutils import escape

BASE = Path(__file__).parent
DB_PATH = BASE / os.environ.get("SQLITE_DB", "registri_kredensial.db")
TRUSTED_ISSUER_FINGERPRINT = os.environ.get("TRUSTED_ISSUER_FINGERPRINT", "").replace(":", "").strip().lower()
# Kunci privat sengaja disimpan di luar folder proyek (lihat desain kunci).
KEYDIR = Path(os.environ.get("KEY_DIR", Path.home() / ".registri-kredensial"))
FIELDS = ["nama", "nim", "program_studi", "nilai_akhir", "gelar", "tanggal_terbit"]
LEGACY_FIELDS = ["nama", "nim", "program_studi", "nilai_gelar", "tanggal_terbit"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]

app = Flask(__name__)


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@app.template_filter("tgl")
def tgl(s):
    try:
        d = datetime.strptime(str(s)[:10], "%Y-%m-%d")
        return f"{d.day} {BULAN[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return str(s) if s else "-"


# ---------- kunci ----------
def load_keys():
    KEYDIR.mkdir(parents=True, exist_ok=True)
    priv, pub = KEYDIR / "private_key.pem", KEYDIR / "public_key.pem"
    if not priv.exists():
        k = RSA.generate(3072)
        priv.write_bytes(k.export_key())
        os.chmod(priv, 0o600)
        pub.write_bytes(k.publickey().export_key())
    private = RSA.import_key(priv.read_bytes())
    public = RSA.import_key(pub.read_bytes())  # kunci publik "tepercaya" yang dipin
    fp = SHA256.new(public.export_key("DER")).hexdigest()
    return private, public, fp


PRIV, PUB, FP = load_keys()
KEY_ID = FP[:16]
if TRUSTED_ISSUER_FINGERPRINT and not re.fullmatch(r"[0-9a-f]{64}", TRUSTED_ISSUER_FINGERPRINT):
    raise ValueError("TRUSTED_ISSUER_FINGERPRINT harus berisi 64 digit heksadesimal SHA-256.")
app.secret_key = (KEYDIR / "private_key.pem").read_bytes()[-64:]


# ---------- database ----------
def dict_factory(cursor, row):
    """Row factory yang mengembalikan dict agar kompatibel dengan akses .get()."""
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


class Conn:
    """Pembungkus tipis sqlite3 agar kueri memakai placeholder ? dan hasilnya berupa dict."""

    def __init__(self, path=DB_PATH):
        self.c = sqlite3.connect(str(path))
        self.c.row_factory = dict_factory
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA foreign_keys=ON")

    def execute(self, sql, args=()):
        return self.c.execute(sql, args)

    def commit(self):
        self.c.commit()

    def close(self):
        self.c.close()


def db():
    if "db" not in g:
        g.db = Conn()
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()


def init_db():
    con = Conn()
    schema = (BASE / "schema.sql").read_text(encoding="utf8")
    con.c.executescript(schema)
    con.execute("INSERT OR IGNORE INTO signing_keys VALUES(?,?,?,?,?)",
                (KEY_ID, PUB.export_key().decode(), FP, "aktif", now()))
    if not con.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        pw = os.environ.get("PETUGAS_PASSWORD", "petugas123")
        con.execute("INSERT INTO users(username,password_hash,created_at) VALUES(?,?,?)",
                    ("petugas", generate_password_hash(pw), now()))
        print(f"Akun awal dibuat -> petugas / {pw}")
    issuer = con.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
    for index, record in enumerate(DEMO_CREDENTIALS, start=1):
        cid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"registri-kredensial-demo-{index}"))
        if con.execute("SELECT 1 FROM credentials WHERE credential_id=?", (cid,)).fetchone():
            continue
        signed = sign_credential(cid, record)
        con.execute(
            "INSERT INTO credentials(credential_id,nama,nim,program_studi,nilai_akhir,gelar,"
            "tanggal_terbit,canonical_json,doc_hash,signature,key_id,issued_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, *[record[k] for k in FIELDS], signed["canonical_json"],
             signed["doc_hash"], signed["signature"], KEY_ID, issuer["id"], now()))
    con.commit()
    con.close()


def log(aksi, cid, hasil):
    db().execute("INSERT INTO audit_log(waktu,aksi,credential_id,petugas_id,hasil) VALUES(?,?,?,?,?)",
                 (now(), aksi, cid, session.get("uid"), hasil))
    db().commit()


# ---------- kriptografi ----------
DEMO_CREDENTIALS = [
    {"nama": "Andi Pratama", "nim": "DEMO-2022-001", "program_studi": "Informatika",
     "nilai_akhir": "3.72", "gelar": "S.Kom.", "tanggal_terbit": "2026-01-15"},
    {"nama": "Siti Rahmawati", "nim": "DEMO-2022-002", "program_studi": "Sistem Informasi",
     "nilai_akhir": "3.88", "gelar": "S.Kom.", "tanggal_terbit": "2026-01-16"},
    {"nama": "Budi Santoso", "nim": "DEMO-2022-003", "program_studi": "Teknik Elektro",
     "nilai_akhir": "3.54", "gelar": "S.T.", "tanggal_terbit": "2026-01-17"},
    {"nama": "Dewi Anggraini", "nim": "DEMO-2022-004", "program_studi": "Manajemen",
     "nilai_akhir": "3.91", "gelar": "S.M.", "tanggal_terbit": "2026-01-18"},
    {"nama": "Rizky Maulana", "nim": "DEMO-2022-005", "program_studi": "Akuntansi",
     "nilai_akhir": "3.67", "gelar": "S.Ak.", "tanggal_terbit": "2026-01-19"},
]


def canon(cid, r):
    fields = FIELDS if r.get("nilai_akhir") is not None and r.get("gelar") is not None else LEGACY_FIELDS
    data = {"credential_id": cid, **{k: str(r[k]) for k in fields}}
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_credential(cid, record):
    canonical = canon(cid, record)
    digest = SHA256.new(canonical)
    return {
        "canonical_json": canonical.decode("utf-8"),
        "doc_hash": digest.hexdigest(),
        "signature": base64.b64encode(pss.new(PRIV).sign(digest)).decode("ascii"),
    }


def check(c):
    """Serialisasi ulang -> hash -> bandingkan -> verifikasi signature -> status."""
    h = SHA256.new(canon(c["credential_id"], c))
    hash_ok = h.hexdigest() == c["doc_hash"]
    sig_ok = False
    if c["key_id"] == KEY_ID:
        try:
            pss.new(PUB).verify(h, base64.b64decode(c["signature"]))
            sig_ok = True
        except (ValueError, TypeError):
            pass
    if not (hash_ok and sig_ok):
        state = "gagal"
    else:
        state = "revoked" if c["status"] == "revoked" else "valid"
    issuer_trusted = bool(TRUSTED_ISSUER_FINGERPRINT) and hmac.compare_digest(
        TRUSTED_ISSUER_FINGERPRINT, FP)
    return {
        "state": state,
        "hash_ok": hash_ok,
        "sig_ok": sig_ok,
        "issuer_trusted": issuer_trusted,
    }


def credential_pdf(c):
    verification_url = url_for("verifikasi", cid=c["credential_id"], _external=True)
    verification = check(c)
    qr_buffer = io.BytesIO()
    qrcode.make(verification_url, box_size=6, border=2).save(qr_buffer, format="PNG")
    qr_buffer.seek(0)

    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    normal.fontName = "Helvetica"
    small = styles["BodyText"]
    pdf_buffer = io.BytesIO()
    document = SimpleDocTemplate(pdf_buffer, pagesize=A4, title="Kredensial Akademik")
    rows = [
        ["Nama", c["nama"]],
        ["NIM", c["nim"]],
        ["Program studi", c["program_studi"]],
        ["Nilai akhir", c.get("nilai_akhir") or c.get("nilai_gelar") or "-"],
        ["Gelar", c.get("gelar") or "-"],
        ["Tanggal terbit", str(c["tanggal_terbit"])[:10]],
        ["ID kredensial", c["credential_id"]],
        ["Status registri", c["status"]],
        ["Status signature/hash", verification["state"]],
        ["Trust anchor", "cocok" if verification["issuer_trusted"] else "belum terkonfirmasi"],
        ["SHA-256 dokumen", c["doc_hash"]],
        ["Sidik jari kunci penerbit", FP],
        ["Signature RSA-PSS (Base64)", c["signature"]],
    ]
    rows = [
        [
            Paragraph(escape(str(label)), normal),
            Paragraph(
                "<br/>".join(textwrap.wrap(escape(str(value)), 32))
                if label in {"ID kredensial", "SHA-256 dokumen",
                             "Sidik jari kunci penerbit", "Signature RSA-PSS (Base64)"}
                else escape(str(value)),
                normal,
            ),
        ]
        for label, value in rows
    ]
    table = Table(rows, colWidths=[135, 315], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story = [
        Paragraph("Kredensial Akademik", styles["Title"]),
        Paragraph("Salinan untuk verifikasi melalui registri penerbit.", normal),
        Spacer(1, 14),
        table,
        Spacer(1, 14),
        Paragraph(
            "Pindai QR untuk melihat status terkini. Keabsahan signature tidak "
            "membuktikan identitas penerbit kecuali sidik jari kunci cocok dengan "
            "trust anchor yang diumumkan melalui kanal resmi terpisah.",
            small,
        ),
        Spacer(1, 10),
        PdfImage(qr_buffer, width=105, height=105),
    ]
    document.build(story)
    return pdf_buffer.getvalue()


def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if not session.get("uid"):
            return redirect(url_for("masuk", next=request.path))
        return f(*a, **kw)
    return w


# ---------- publik ----------
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        cid = request.form.get("id", "").strip()
        if cid:
            return redirect(url_for("verifikasi", cid=cid))
        flash("Masukkan ID kredensial yang tertera di dokumen.", "err")
    return render_template("index.html")


@app.route("/verifikasi/<cid>")
def verifikasi(cid):
    c = db().execute("SELECT * FROM credentials WHERE credential_id=?", (cid,)).fetchone()
    if not c:
        log("VERIFY", cid, "TIDAK_TERDAFTAR")
        return render_template("hasil.html", c=None, r={"state": "tidak"}, fp=FP, cid=cid)
    r = check(c)
    log("VERIFY", cid, r["state"].upper())
    return render_template("hasil.html", c=c, r=r, fp=FP, cid=cid)


@app.route("/qr/<cid>.png")
def qr(cid):
    img = qrcode.make(url_for("verifikasi", cid=cid, _external=True), box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@app.route("/dokumen/<cid>.pdf")
def unduh_pdf(cid):
    c = db().execute("SELECT * FROM credentials WHERE credential_id=?", (cid,)).fetchone()
    if not c:
        abort(404)
    return send_file(
        io.BytesIO(credential_pdf(c)),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"kredensial-{cid}.pdf",
    )


# ---------- petugas ----------
@app.route("/masuk", methods=["GET", "POST"])
def masuk():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE username=?",
                         (request.form.get("username", "").strip(),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
            session["uid"], session["nama"] = u["id"], u["username"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/petugas") else url_for("daftar"))
        flash("Nama pengguna atau kata sandi salah.", "err")
    return render_template("masuk.html")


@app.route("/keluar")
def keluar():
    session.clear()
    return redirect(url_for("index"))


@app.route("/petugas", methods=["GET", "POST"])
@login_required
def daftar():
    form = {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in FIELDS}
        err = None
        if not all(form.values()):
            err = "Semua kolom wajib diisi."
        elif (len(form["nim"]) > 20 or len(form["nama"]) > 100
              or len(form["program_studi"]) > 100 or len(form["nilai_akhir"]) > 100
              or len(form["gelar"]) > 100):
            err = "Panjang isian melebihi batas: NIM 20 karakter, kolom lainnya 100 karakter."
        else:
            try:
                datetime.strptime(form["tanggal_terbit"], "%Y-%m-%d")
            except ValueError:
                err = "Tanggal terbit tidak valid."
        if err:
            flash(err, "err")
        else:
            cid = str(uuid.uuid4())
            signed = sign_credential(cid, form)
            db().execute(
                "INSERT INTO credentials(credential_id,nama,nim,program_studi,nilai_akhir,gelar,"
                "tanggal_terbit,canonical_json,doc_hash,signature,key_id,issued_by,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cid, *[form[k] for k in FIELDS], signed["canonical_json"],
                 signed["doc_hash"], signed["signature"], KEY_ID,
                 session["uid"], now()))
            db().commit()
            log("ISSUE", cid, "OK")
            flash("Kredensial diterbitkan. QR siap dibagikan ke pemilik dokumen.", "ok")
            return redirect(url_for("detail", cid=cid))
    q = request.args.get("q", "").strip()
    rows = db().execute(
        "SELECT * FROM credentials WHERE nama LIKE ? OR nim LIKE ? ORDER BY created_at DESC LIMIT 100",
        (f"%{q}%", f"%{q}%")).fetchall()
    return render_template("daftar.html", rows=rows, q=q, form=form)


@app.route("/petugas/<cid>")
@login_required
def detail(cid):
    c = db().execute("SELECT * FROM credentials WHERE credential_id=?", (cid,)).fetchone() or abort(404)
    jejak = db().execute("SELECT * FROM audit_log WHERE credential_id=? ORDER BY id DESC LIMIT 15", (cid,)).fetchall()
    return render_template("detail.html", c=c, jejak=jejak, r=check(c))


@app.route("/petugas/<cid>/cabut", methods=["POST"])
@login_required
def cabut(cid):
    c = db().execute("SELECT * FROM credentials WHERE credential_id=?", (cid,)).fetchone() or abort(404)
    alasan = request.form.get("alasan", "").strip()
    if c["status"] == "revoked":
        flash("Kredensial ini sudah dicabut sebelumnya. Tidak ada perubahan.", "err")
    elif not alasan:
        flash("Tulis alasan pencabutan.", "err")
    else:
        db().execute("UPDATE credentials SET status='revoked', revoked_at=?, revoke_reason=? WHERE credential_id=?",(now(), alasan[:255], cid))
        db().commit()
        log("REVOKE", cid, "OK")
        flash("Kredensial dicabut. Pemeriksaan berikutnya akan menampilkan REVOKED.", "ok")
    return redirect(url_for("detail", cid=cid))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
