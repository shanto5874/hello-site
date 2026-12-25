from datetime import date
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
<link rel="apple-touch-icon" href="/icon.png">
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
