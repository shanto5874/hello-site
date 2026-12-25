from datetime import date
from flask import Flask, request, render_template_string, redirect, abort, Response, send_from_directory, session
from werkzeug.security import generate_password_hash, check_password_hash
import hmacfrom datetime import date
from functools import wraps
from flask import Flask, request, render_template_string, redirect, abort, Response, send_from_directory, session
from werkzeug.security import generate_password_hash, check_password_hash
import hmac
import json
import os
import secrets
import psycopg2

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.secret_key = os.environ["SECRET_KEY"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]


def query(sql, args=(), fetch=None):
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, args)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
    finally:
        conn.close()


def setup():
    query("""CREATE TABLE IF NOT EXISTS seniors (
        id SERIAL PRIMARY KEY, name TEXT NOT NULL, uni TEXT NOT NULL, hsc INTEGER NOT NULL,
        phone TEXT NOT NULL, fb TEXT NOT NULL, pin_hash TEXT NOT NULL)""")
    query("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_mime TEXT")
    query("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_data BYTEA")
    query("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'approved'")
    query("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT ''")
    query("CREATE TABLE IF NOT EXISTS daily_visits (visit_date DATE PRIMARY KEY, views INT NOT NULL DEFAULT 0)")


setup()

TOP = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Our Seniors</title>
<meta name="theme-color" content="#0d9488">
<link rel="manifest" href="/manifest.json">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;800&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:28px 14px;font-family:"Plus Jakarta Sans",sans-serif;line-height:1.6;color:#0f172a;
 background:linear-gradient(135deg,rgba(2,6,23,.76),rgba(15,118,110,.62)),url("/bg.jpg") center/cover fixed}
.glass{max-width:900px;margin:auto;padding:26px;border-radius:24px;background:rgba(255,255,255,.94);box-shadow:0 24px 56px rgba(2,6,23,.36)}
h1,h2,h3{line-height:1.25;margin:8px 0}
.badge{display:inline-block;background:linear-gradient(90deg,#0d9488,#2563eb);color:#fff;padding:5px 13px;border-radius:99px;font-size:13px;font-weight:600}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}
.between{justify-content:space-between}
.btn{display:inline-block;border:0;border-radius:14px;padding:12px 18px;font:600 15px inherit;font-family:inherit;text-decoration:none;cursor:pointer;color:#fff;background:linear-gradient(135deg,#0d9488,#0284c7)}
.warm{background:linear-gradient(135deg,#f59e0b,#ea580c)}
.red{background:#dc2626}
.ghost{background:#e2e8f0;color:#0f172a}
input,textarea{width:100%;padding:12px 14px;border:1px solid #cbd5e1;border-radius:12px;font:15px inherit;font-family:inherit;margin-bottom:10px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.card{display:flex;gap:14px;padding:16px;background:#fff;border:1px solid #e2e8f0;border-radius:18px;text-decoration:none;color:inherit}
.card:hover{border-color:#0d9488}
.avatar{width:62px;height:62px;flex-shrink:0;border-radius:50%;object-fit:cover;border:3px solid #99f6e4;display:flex;align-items:center;justify-content:center;background:#0d9488;color:#fff;font-weight:800}
.big{width:116px;height:116px;font-size:40px}
.note{padding:12px 14px;border-radius:12px;background:#fef3c7;margin:10px 0}
.pre{white-space:pre-line}
</style></head><body><div class="glass">
"""
END = "</div></body></html>"


def page(body, **ctx):
    return render_template_string(TOP + body + END, **ctx)


@app.context_processor
def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf": session["csrf"]}


@app.before_request
def check_csrf():
    if request.method == "POST":
        token = session.get("csrf")
        if not token or request.form.get("csrf") != token:
            abort(400)


def admin_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect("/admin/login")
        return view(*args, **kwargs)
    return wrapped


def read_photo():
    f = request.files.get("photo")
    if not f or not f.filename:
        return None, None
    data = f.read()
    if data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"\x89PNG"):
        mime = "image/png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("Photo must be JPG, PNG or WEBP.")
    return mime, psycopg2.Binary(data)


def read_form():
    v = {k: request.form.get(k, "").strip() for k in ("name", "uni", "hsc", "phone", "fb", "bio")}
    if not all(v[k] for k in ("name", "uni", "hsc", "phone", "fb")):
        raise ValueError("Please fill in all required fields.")
    if not v["hsc"].isdigit() or not 1980 <= int(v["hsc"]) <= date.today().year:
        raise ValueError("Enter a valid HSC year.")
    if not v["fb"].startswith(("https://", "http://")):
        raise ValueError("Facebook link must start with https://")
    if len(v["bio"].split()) > 100:
        raise ValueError("Bio must be 100 words or fewer.")
    return [v["name"], v["uni"], int(v["hsc"]), v["phone"], v["fb"], v["bio"]]


AVATAR = """{% if s[1] %}<img class="avatar" src="/photo/{{ s[0] }}" alt="">
{% else %}<div class="avatar">{{ s[2][0]|upper }}</div>{% endif %}"""


@app.route("/")
def home():
    today = str(date.today())
    if session.get("counted") != today:
        query("""INSERT INTO daily_visits VALUES (%s, 1) ON CONFLICT (visit_date)
                 DO UPDATE SET views = daily_visits.views + 1""", (today,))
        session["counted"] = today
    q = request.args.get("q", "").strip()
    like = "%" + q + "%"
    rows = query("""SELECT id, photo_data IS NOT NULL, name, uni, hsc FROM seniors
        WHERE status='approved' AND (name ILIKE %s OR uni ILIKE %s OR COALESCE(bio,'') ILIKE %s OR hsc::text ILIKE %s)
        ORDER BY random()""", (like,) * 4, "all")
    return page("""<span class="badge">Bhurungamari Mentor Network</span>
<div class="row between"><h1>Our Seniors</h1>
<div><a class="btn warm" href="/register">Become a Mentor</a></div></div>
<form class="row"><input name="q" value="{{ q }}" placeholder="University, medical, name or HSC year" style="flex:1;margin:0">
<button class="btn">Search</button></form>
<h3>Verified Mentors ({{ rows|length }})</h3>
<div class="grid">{% for s in rows %}<a class="card" href="/senior/{{ s[0] }}">""" + AVATAR + """
<div><b>{{ s[2] }}</b><div>{{ s[3] }}</div><small>HSC {{ s[4] }}</small></div></a>
{% else %}<p>No mentors found.</p>{% endfor %}</div>
<p><a href="/admin">Admin</a> | <a href="/author">Author</a></p>""", rows=rows, q=q)


@app.route("/senior/<int:sid>")
def senior(sid):
    s = query("""SELECT id, photo_data IS NOT NULL, name, uni, hsc, phone, fb, bio, status
                 FROM seniors WHERE id=%s""", (sid,), "one")
    if not s or (s[8] != "approved" and not session.get("is_admin")):
        abort(404)
    fb = s[6] if s[6].startswith(("https://", "http://")) else "#"
    return page('<a class="btn ghost" href="/">Back</a><div class="row">'
                + AVATAR.replace('class="avatar"', 'class="avatar big"') + """
<div><h2>{{ s[2] }}</h2>{{ s[3] }}</div></div>
<p><b>HSC:</b> {{ s[4] }}</p><p><b>Phone:</b> <a href="tel:{{ s[5] }}">{{ s[5] }}</a></p>
<p><b>Facebook:</b> <a href="{{ fb }}" target="_blank" rel="noopener">Open profile</a></p>
{% if s[7] %}<p class="pre">{{ s[7] }}</p>{% endif %}
<a class="btn ghost" href="/edit/{{ s[0] }}">Edit my info</a>""", s=s, fb=fb)


@app.route("/photo/<int:sid>")
def photo(sid):
    row = query("SELECT photo_mime, photo_data, status FROM seniors WHERE id=%s", (sid,), "one")
    if not row or not row[1] or (row[2] != "approved" and not session.get("is_admin")):
        abort(404)
    return Response(bytes(row[1]), mimetype=row[0], headers={"X-Content-Type-Options": "nosniff"})


FORM = """<a class="btn ghost" href="/">Back</a><h2>{{ title }}</h2>
{% if msg %}<div class="note">{{ msg }}</div>{% endif %}
<form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{ csrf }}">
<input name="name" placeholder="Name" value="{{ v.name }}" required>
<input name="uni" placeholder="University / Medical" value="{{ v.uni }}" required>
<input name="hsc" type="number" placeholder="HSC year" value="{{ v.hsc }}" required>
<input name="phone" placeholder="Phone number" value="{{ v.phone }}" required>
<input name="fb" placeholder="Facebook link (https://...)" value="{{ v.fb }}" required>
<textarea name="bio" placeholder="Short bio (max 100 words)">{{ v.bio }}</textarea>
<label>Photo (optional, max 2 MB)<input type="file" name="photo" accept="image/jpeg,image/png,image/webp"></label>
<input type="password" name="pin" placeholder="{{ pin_hint }}" minlength="6" required>
<p><label><input type="checkbox" required style="width:auto"> I agree to show this information publicly.</label></p>
<button class="btn">Save</button></form>"""


@app.route("/register", methods=["GET", "POST"])
def register():
    msg = ""
    if request.method == "POST":
        try:
            values = read_form()
            pin = request.form.get("pin", "")
            if len(pin) < 6:
                raise ValueError("PIN must be at least 6 characters.")
            mime, data = read_photo()
            query("""INSERT INTO seniors (name,uni,hsc,phone,fb,bio,pin_hash,photo_mime,photo_data,status)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending')""",
                  values + [generate_password_hash(pin), mime, data])
            return page('<h2>Submitted</h2><p>Your profile will show after admin approval.</p><a class="btn" href="/">Home</a>')
        except ValueError as e:
            msg = str(e)
    return page(FORM, title="Become a Mentor", msg=msg, v=request.form, pin_hint="Secret PIN (6+ characters)")


@app.route("/edit/<int:sid>", methods=["GET", "POST"])
def edit(sid):
    row = query("SELECT name,uni,hsc,phone,fb,bio,pin_hash FROM seniors WHERE id=%s", (sid,), "one")
    if not row:
        abort(404)
    v = dict(zip(("name", "uni", "hsc", "phone", "fb", "bio"), row))
    msg = ""
    if request.method == "POST":
        v = request.form
        try:
            if not check_password_hash(row[6], request.form.get("pin", "")):
                raise ValueError("Wrong PIN.")
            values = read_form()
            mime, data = read_photo()
            query("""UPDATE seniors SET name=%s,uni=%s,hsc=%s,phone=%s,fb=%s,bio=%s,
                     photo_mime=COALESCE(%s,photo_mime), photo_data=COALESCE(%s,photo_data),
                     status='pending' WHERE id=%s""", values + [mime, data, sid])
            return page('<h2>Saved</h2><p>Changes will show after admin approval.</p><a class="btn" href="/">Home</a>')
        except ValueError as e:
            msg = str(e)
    return page(FORM, title="Edit my info", msg=msg, v=v, pin_hint="Your PIN")


@app.route("/admin/login", methods=["GET", "POST"])
def login():
    msg = ""
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", "").encode(), ADMIN_PASSWORD.encode()):
            session["is_admin"] = True
            return redirect("/admin")
        msg = "Wrong password."
    return page("""<h2>Admin sign in</h2>{% if msg %}<div class="note">{{ msg }}</div>{% endif %}
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
<input type="password" name="password" placeholder="Admin password" required><button class="btn">Sign in</button></form>""", msg=msg)


@app.route("/admin")
@admin_only
def admin():
    rows = query("SELECT id, name, uni, hsc, phone, status FROM seniors ORDER BY status DESC, id DESC", fetch="all")
    views = query("SELECT views FROM daily_visits WHERE visit_date=%s", (str(date.today()),), "one")
    return page("""<a class="btn ghost" href="/">Home</a><h2>Admin</h2><p>Visits today: {{ views }}</p>
{% for s in rows %}<div class="card row between">
<div><a href="/senior/{{ s[0] }}"><b>{{ s[1] }}</b></a> ({{ s[5] }})<br>{{ s[2] }}, HSC {{ s[3] }}, {{ s[4] }}</div>
<form method="post" action="/admin/action/{{ s[0] }}"><input type="hidden" name="csrf" value="{{ csrf }}">
{% if s[5] != 'approved' %}<button class="btn" name="do" value="approve">Approve</button>{% endif %}
<button class="btn red" name="do" value="delete" onclick="return confirm('Delete?')">Delete</button></form></div>
{% endfor %}<form method="post" action="/admin/logout"><input type="hidden" name="csrf" value="{{ csrf }}">
<p><button class="btn ghost">Sign out</button></p></form>""", rows=rows, views=views[0] if views else 0)


@app.route("/admin/action/<int:sid>", methods=["POST"])
@admin_only
def action(sid):
    if request.form.get("do") == "approve":
        query("UPDATE seniors SET status='approved' WHERE id=%s", (sid,))
    elif request.form.get("do") == "delete":
        query("DELETE FROM seniors WHERE id=%s", (sid,))
    return redirect("/admin")


@app.route("/admin/logout", methods=["POST"])
def logout():
    session.pop("is_admin", None)
    return redirect("/")


@app.route("/author")
def author():
    return page("""<a class="btn ghost" href="/">Back</a><h2>Md. Shakil Babu</h2><p>Nickname: Shanto Islam</p>
<p>Undergraduate engineering student at RUET, originally from Bhurungamari. Built this free directory
to help junior students connect with verified seniors for university and medical admission guidance.</p>""")


@app.route("/bg.jpg")
def bg_img():
    return send_from_directory(app.root_path, "bg.jpg")


@app.route("/icon.png")
def app_icon():
    return send_from_directory(app.root_path, "icon.png")


@app.route("/manifest.json")
def manifest():
    data = {"name": "Our Seniors Bhurungamari", "short_name": "Our Seniors", "start_url": "/",
            "display": "standalone", "background_color": "#0f172a", "theme_color": "#0d9488",
            "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}]}
    return Response(json.dumps(data), mimetype="application/manifest+json")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
import json
import os
import psycopg2

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # Max 2 MB photo
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-in-production")

# Replace the default below with the admin password you share, or set ADMIN_PASSWORD in hosting env
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "2408051shanto")
MAX_BIO_WORDS = 100

ALLOWED_MIMES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

def db():
    return psycopg2.connect(os.environ["DATABASE_URL"])

def count_words(text: str) -> int:
    return len((text or "").strip().split())

def is_admin() -> bool:
    return bool(session.get("is_admin"))

def safe_fb_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith(("https://", "http://")):
        return url
    return ""

def setup():
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS seniors (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    uni TEXT NOT NULL,
                    hsc INTEGER NOT NULL,
                    phone TEXT NOT NULL,
                    fb TEXT NOT NULL,
                    pin_hash TEXT NOT NULL,
                    photo_mime TEXT,
                    photo_data BYTEA,
                    status TEXT NOT NULL DEFAULT 'pending',
                    bio TEXT DEFAULT ''
                )
            """)
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_mime TEXT")
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_data BYTEA")
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'approved'")
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT ''")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS daily_visits (
                    visit_date DATE PRIMARY KEY,
                    views INT NOT NULL DEFAULT 0
                )
            """)
    finally:
        conn.close()

setup()

BASE_HEAD = """
<meta name="theme-color" content="#0d9488">
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/icon.png">
<script>
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }
</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --card: rgba(255, 255, 255, 0.93);
    --text: #0f172a;
    --muted: #475569;
    --border: rgba(255, 255, 255, 0.55);
    --accent: #0d9488;
  }
  *, *::before, *::after { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    font-family: "Plus Jakarta Sans", sans-serif;
    font-size: 16px;
    line-height: 1.65;
    color: var(--text);
    background:
      linear-gradient(135deg, rgba(2, 6, 23, 0.76), rgba(15, 118, 110, 0.62)),
      url("/bg.jpg") center / cover fixed no-repeat;
    padding: 28px 16px 56px;
  }
  .wrap { max-width: 900px; margin: 0 auto; }
  .glass {
    position: relative;
    background: var(--card);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    border: 1px solid var(--border);
    border-radius: 24px;
    box-shadow: 0 24px 56px rgba(2, 6, 23, 0.36);
    padding: 26px;
  }
  .hero {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    margin-bottom: 18px;
  }
  .hero-right {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .menu-wrap { position: relative; }
  .dots-btn {
    width: 44px;
    height: 44px;
    border-radius: 14px;
    border: 1px solid #cbd5e1;
    background: #fff;
    color: var(--text);
    font-size: 22px;
    font-weight: 800;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .dots-btn:hover { border-color: var(--accent); background: #f8fafc; }
  .menu-dropdown {
    display: none;
    position: absolute;
    right: 0;
    top: 52px;
    min-width: 215px;
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    box-shadow: 0 18px 36px rgba(2, 6, 23, 0.22);
    padding: 6px;
    z-index: 40;
  }
  .menu-dropdown.open { display: block; }
  .menu-item {
    display: block;
    width: 100%;
    text-align: left;
    padding: 11px 14px;
    border-radius: 12px;
    text-decoration: none;
    color: var(--text);
    font-size: 14.5px;
    font-weight: 600;
  }
  .menu-item:hover { background: #f1f5f9; color: #0f766e; }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: linear-gradient(90deg, #0d9488, #2563eb);
    color: #fff;
    padding: 6px 13px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
  }
  .live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #86efac;
    box-shadow: 0 0 0 4px rgba(134, 239, 172, 0.28);
    animation: pulse 1.8s infinite;
  }
  @keyframes pulse {
    0%, 100% { transform: scale(1); opacity: 1; }
    50% { transform: scale(1.25); opacity: 0.75; }
  }
  .stats-bar {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px;
    margin: 14px 0 6px;
  }
  .stat-box {
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    padding: 12px 16px;
  }
  .stat-num { font-size: 22px; font-weight: 800; color: #0f172a; }
  .stat-label { font-size: 12.5px; color: var(--muted); font-weight: 600; }
  .verified-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    margin-top: 6px;
    margin-left: 6px;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: #dcfce7;
    color: #166534;
    border: 1px solid #86efac;
  }
  .pending-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: #fef3c7;
    color: #92400e;
    border: 1px solid #fcd34d;
  }
  h1, h2, h3 {
    margin: 0;
    font-family: "Plus Jakarta Sans", sans-serif;
    font-weight: 800;
    line-height: 1.25;
    letter-spacing: -0.025em;
  }
  .subtitle { color: var(--muted); margin: 6px 0 0; font-size: 15px; }
  .search-row {
    display: flex;
    gap: 10px;
    margin: 18px 0 14px;
    flex-wrap: wrap;
  }
  .search-row input {
    flex: 1 1 240px;
    padding: 13px 16px;
    border-radius: 14px;
    border: 1px solid #cbd5e1;
    font-size: 15px;
    font-family: inherit;
    background: #fff;
    outline: none;
  }
  .search-row input:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.18);
  }
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 12px 18px;
    border-radius: 14px;
    border: 0;
    font-size: 15px;
    font-weight: 600;
    font-family: inherit;
    text-decoration: none;
    cursor: pointer;
    transition: transform 0.18s ease, box-shadow 0.18s ease;
  }
  .btn:hover { transform: translateY(-2px); box-shadow: 0 10px 22px rgba(15, 23, 42, 0.18); }
  .btn-primary { background: linear-gradient(135deg, #0d9488, #0284c7); color: #fff; }
  .btn-warm { background: linear-gradient(135deg, #f59e0b, #ea580c); color: #fff; }
  .btn-danger { background: linear-gradient(135deg, #ef4444, #b91c1c); color: #fff; }
  .btn-ghost { background: rgba(15, 23, 42, 0.07); color: var(--text); }
  .btn-sm { padding: 8px 14px; font-size: 13px; border-radius: 10px; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(255px, 1fr));
    gap: 14px;
    margin-top: 14px;
  }
  .card {
    display: flex;
    align-items: flex-start;
    gap: 14px;
    padding: 16px;
    border-radius: 18px;
    background: #fff;
    border: 1px solid #e2e8f0;
    text-decoration: none;
    color: var(--text);
    transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
  }
  .card:hover {
    transform: translateY(-4px);
    border-color: var(--accent);
    box-shadow: 0 14px 28px rgba(15, 23, 42, 0.12);
  }
  .card-bio {
    margin-top: 6px;
    font-size: 13px;
    line-height: 1.5;
    color: #334155;
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .bio-box {
    margin: 14px 0 18px;
    padding: 15px 18px;
    border-radius: 14px;
    background: #f8fafc;
    border-left: 4px solid #0d9488;
    color: #1e293b;
    font-size: 15px;
    white-space: pre-line;
  }
  .word-meta {
    display: flex;
    justify-content: space-between;
    font-size: 12.5px;
    color: var(--muted);
    margin-top: 6px;
  }
  .word-meta.over { color: #b91c1c; font-weight: 700; }
  .admin-card {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 16px;
    border-radius: 18px;
    background: #fff;
    border: 1px solid #e2e8f0;
    margin-top: 12px;
  }
  .section-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 26px;
    padding-bottom: 8px;
    border-bottom: 1px solid #e2e8f0;
  }
  .visit-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 12px;
    background: #fff;
    border-radius: 14px;
    overflow: hidden;
    border: 1px solid #e2e8f0;
  }
  .visit-table th, .visit-table td {
    padding: 10px 14px;
    text-align: left;
    border-bottom: 1px solid #e2e8f0;
    font-size: 14px;
  }
  .visit-table tr:last-child td { border-bottom: 0; }
  .avatar, .avatar-fallback {
    width: 62px;
    height: 62px;
    border-radius: 50%;
    flex-shrink: 0;
    object-fit: cover;
    border: 3px solid #99f6e4;
  }
  .avatar-fallback {
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 22px;
    font-weight: 700;
    color: #fff;
    background: linear-gradient(135deg, #0d9488, #2563eb);
  }
  .meta-uni { color: var(--muted); font-size: 14px; margin-top: 3px; }
  .pill {
    display: inline-block;
    margin-top: 6px;
    font-size: 12px;
    padding: 2px 8px;
    border-radius: 999px;
    background: #f1f5f9;
    color: #334155;
  }
  .field {
    width: 100%;
    padding: 12px 14px;
    border-radius: 12px;
    border: 1px solid #cbd5e1;
    font-size: 15px;
    font-family: inherit;
    background: #fff;
  }
  textarea.field { min-height: 112px; resize: vertical; }
  .field:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.16); }
  .error {
    background: #fef2f2;
    color: #b91c1c;
    border: 1px solid #fecaca;
    padding: 12px 14px;
    border-radius: 12px;
    margin-bottom: 14px;
  }
  .success {
    background: #f0fdf4;
    color: #166534;
    border: 1px solid #86efac;
    padding: 14px 16px;
    border-radius: 12px;
    margin-bottom: 14px;
  }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; }
  .detail-top { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; margin-bottom: 18px; }
  .detail-img { width: 116px; height: 116px; border-radius: 50%; object-fit: cover; border: 4px solid #14b8a6; }
  .info-list p { margin: 8px 0; font-size: 15px; }
</style>
<script>
  function bindWordCounter(textareaId, counterId, formId, maxWords) {
    document.addEventListener("DOMContentLoaded", function () {
      const ta = document.getElementById(textareaId);
      const meta = document.getElementById(counterId);
      const form = document.getElementById(formId);
      if (!ta || !meta) return;

      function update() {
        const words = ta.value.trim() ? ta.value.trim().split(/\\s+/).length : 0;
        meta.textContent = words + " / " + maxWords + " words";
        meta.classList.toggle("over", words > maxWords);
      }

      ta.addEventListener("input", update);
      update();

      if (form) {
        form.addEventListener("submit", function (e) {
          const words = ta.value.trim() ? ta.value.trim().split(/\\s+/).length : 0;
          if (words > maxWords) {
            e.preventDefault();
            alert("Bio must be " + maxWords + " words or fewer.");
            ta.focus();
          }
        });
      }
    });
  }

  document.addEventListener("click", function (e) {
    const menus = document.querySelectorAll(".menu-dropdown.open");
    menus.forEach(function (menu) {
      if (!menu.parentElement.contains(e.target)) {
        menu.classList.remove("open");
      }
    });
  });

  function toggleMenu(id) {
    const menu = document.getElementById(id);
    if (menu) menu.classList.toggle("open");
  }
</script>
"""

HOME = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Our Seniors</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <div class="hero">
        <div>
          <span class="badge"><span class="live-dot"></span> Bhurungamari Mentor Network</span>
          <h1 style="margin-top: 10px;">Our Seniors</h1>
          <p class="subtitle">Connect with verified seniors for university, medical, and admission guidance</p>
        </div>
        <div class="hero-right">
          <a href="/register" class="btn btn-warm">Become a Mentor</a>
          <div class="menu-wrap">
            <button type="button" class="dots-btn" aria-label="More options" onclick="toggleMenu('homeMenu')">&#8942;</button>
            <div id="homeMenu" class="menu-dropdown">
              <a href="/admin" class="menu-item">Sign in for Admin</a>
              <a href="/author" class="menu-item">Author</a>
            </div>
          </div>
        </div>
      </div>

      <form method="get" class="search-row">
        <input id="liveSearch" name="q" value="{{ q }}" placeholder="Search by university, medical, name, bio, or HSC year...">
        <button class="btn btn-primary" type="submit">Search</button>
        {% if q %}<a href="/" class="btn btn-ghost">Reset</a>{% endif %}
      </form>

      <div style="display:flex; justify-content:space-between; align-items:center; margin-top: 22px;">
        <h3>{{ heading }}</h3>
        <span class="pill" id="shownCount">{{ seniors|length }} shown</span>
      </div>

      <div class="grid" id="mentorGrid">
        {% for s in seniors %}
          <a href="/senior/{{ s[0] }}" class="card" data-search="{{ (s[1] ~ ' ' ~ s[2] ~ ' ' ~ s[3] ~ ' ' ~ s[5])|lower }}">
            {% if s[4] %}
              <img src="/photo/{{ s[0] }}" alt="{{ s[1] }}" class="avatar">
            {% else %}
              <div class="avatar-fallback">{{ s[1][0]|upper }}</div>
            {% endif %}
            <div>
              <div style="font-weight: 700; font-size: 16px;">{{ s[1] }}</div>
              <div class="meta-uni">{{ s[2] }}</div>
              {% if s[5] %}
                <div class="card-bio">{{ s[5] }}</div>
              {% endif %}
              <span class="pill">HSC {{ s[3] }}</span>
              <span class="verified-badge">Verified</span>
            </div>
          </a>
        {% else %}
          <p class="subtitle">No mentors found.</p>
        {% endfor %}
      </div>
    </div>
  </div>
  <script>
    (function () {
      const input = document.getElementById("liveSearch");
      const cards = Array.from(document.querySelectorAll("#mentorGrid .card"));
      const count = document.getElementById("shownCount");
      if (!input || !cards.length) return;
      input.addEventListener("input", function () {
        const term = input.value.trim().toLowerCase();
        let visible = 0;
        cards.forEach(function (card) {
          const match = !term || (card.dataset.search || "").includes(term);
          card.style.display = match ? "" : "none";
          if (match) visible++;
        });
        if (count) count.textContent = visible + " shown";
      });
    })();
  </script>
</body>
</html>
"""

AUTHOR = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Author — Our Seniors</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap" style="max-width:620px;">
    <div class="glass">
      <a href="/" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <span class="badge">Author</span>
      <h2 style="margin-top: 10px; font-size: 28px;">Md. Shakil Babu</h2>
      <p class="subtitle" style="margin-top: 4px; font-weight: 600;">Nickname: Shanto Islam</p>
      <p class="subtitle">Creator &amp; Maintainer of Bhurungamari Mentor Network (Our Seniors)</p>
      <div class="bio-box">
        Undergraduate engineering student at RUET, originally from Bhurungamari. Built this free directory to help junior students connect with verified seniors for university and medical admission guidance.
      </div>
    </div>
  </div>
</body>
</html>
"""

@app.route("/bg.jpg")
def bg_img():
    return send_from_directory(".", "bg.jpg")

@app.route("/icon.png")
def app_icon():
    return send_from_directory(".", "icon.png", mimetype="image/png")

@app.route("/manifest.json")
def manifest():
    data = {
        "name": "Our Seniors Bhurungamari",
        "short_name": "Our Seniors",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0d9488",
        "icons": [
            {
                "src": "/icon.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable",
            }
        ],
    }
    return Response(json.dumps(data), mimetype="application/manifest+json")

@app.route("/sw.js")
def service_worker():
    js = """
    self.addEventListener("install", (e) => self.skipWaiting());
    self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
    self.addEventListener("fetch", (e) => {
      if (e.request.method !== "GET") return;
      e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
    });
    """
    return Response(js, mimetype="application/javascript")

@app.route("/author")
def author():
    return render_template_string(AUTHOR)

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    today = date.today()
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            if session.get("counted_today") != str(today):
                cur.execute(
                    """
                    INSERT INTO daily_visits (visit_date, views)
                    VALUES (%s, 1)
                    ON CONFLICT (visit_date)
                    DO UPDATE SET views = daily_visits.views + 1
                    """,
                    (today,),
                )
                session["counted_today"] = str(today)

            if q:
                like = "%" + q + "%"
                cur.execute(
                    """
                    SELECT id, name, uni, hsc, (photo_data IS NOT NULL), COALESCE(bio, '')
                    FROM seniors
                    WHERE status = 'approved'
                      AND (uni ILIKE %s OR name ILIKE %s OR COALESCE(bio, '') ILIKE %s OR CAST(hsc AS TEXT) ILIKE %s)
                    ORDER BY id DESC
                    """,
                    (like, like, like, like),
                )
                heading = f'Results for "{q}"'
            else:
                cur.execute(
                    """
                    SELECT id, name, uni, hsc, (photo_data IS NOT NULL), COALESCE(bio, '')
                    FROM seniors
                    WHERE status = 'approved'
                    ORDER BY id DESC
                    """
                )
                heading = "Verified Mentors"
            seniors = cur.fetchall()
    finally:
        conn.close()
    return render_template_string(HOME, seniors=seniors, q=q, heading=heading)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
