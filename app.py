from flask import Flask, request, render_template_string, redirect, abort, Response, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
import os
import psycopg2

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # সর্বোচ্চ 2 MB ছবি

ALLOWED_MIMES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

def db():
    return psycopg2.connect(os.environ["DATABASE_URL"])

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
                    photo_data BYTEA
                )
            """)
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_mime TEXT")
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo_data BYTEA")
    finally:
        conn.close()

setup()

BASE_HEAD = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hind+Siliguri:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap" rel="stylesheet">
<style>
  :root {
    --card: rgba(255, 255, 255, 0.92);
    --text: #0f172a;
    --muted: #475569;
    --border: rgba(255, 255, 255, 0.5);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    font-family: "Plus Jakarta Sans", "Hind Siliguri", sans-serif;
    font-size: 16px;
    line-height: 1.65;
    color: var(--text);
    background:
      linear-gradient(135deg, rgba(2, 6, 23, 0.74), rgba(15, 118, 110, 0.62)),
      url("/bg.jpg") center / cover fixed no-repeat;
    padding: 28px 16px 56px;
  }
  .wrap { max-width: 820px; margin: 0 auto; }
  .glass {
    background: var(--card);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid var(--border);
    border-radius: 22px;
    box-shadow: 0 20px 50px rgba(2, 6, 23, 0.35);
    padding: 24px;
  }
  .hero {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    margin-bottom: 18px;
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: linear-gradient(90deg, #0d9488, #2563eb);
    color: #fff;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
  }
  h1, h2, h3 {
    margin: 0;
    font-family: "Hind Siliguri", "Plus Jakarta Sans", sans-serif;
    font-weight: 700;
    line-height: 1.3;
    letter-spacing: -0.02em;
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
    border-color: #0d9488;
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
  .btn-ghost { background: rgba(15, 23, 42, 0.07); color: var(--text); }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 14px;
    margin-top: 14px;
  }
  .card {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 14px;
    border-radius: 18px;
    background: #fff;
    border: 1px solid #e2e8f0;
    text-decoration: none;
    color: var(--text);
    transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
  }
  .card:hover {
    transform: translateY(-4px);
    border-color: #0d9488;
    box-shadow: 0 14px 28px rgba(15, 23, 42, 0.12);
  }
  .avatar, .avatar-fallback {
    width: 60px;
    height: 60px;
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
  .field:focus { outline: none; border-color: #0d9488; box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.16); }
  .error {
    background: #fef2f2;
    color: #b91c1c;
    border: 1px solid #fecaca;
    padding: 12px 14px;
    border-radius: 12px;
    margin-bottom: 14px;
  }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; }
  .detail-top { display: flex; flex-wrap: wrap; gap: 18px; align-items: center; margin-bottom: 18px; }
  .detail-img { width: 112px; height: 112px; border-radius: 50%; object-fit: cover; border: 4px solid #14b8a6; }
  .info-list p { margin: 8px 0; font-size: 15px; }
</style>
"""

HOME = """
<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Bhurungamari Bhaiya</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <div class="hero">
        <div>
          <span class="badge">✨ ভুরুঙ্গামারী মেন্টর নেটওয়ার্ক</span>
          <h1 style="margin-top: 10px;">Bhurungamari Bhaiya</h1>
          <p class="subtitle">বিশ্ববিদ্যালয় ও মেডিকেল ভর্তি গাইডলাইনের জন্য বিশ্বস্ত সিনিয়রদের খুঁজুন</p>
        </div>
        <a href="/register" class="btn btn-warm">Are you a mentor? Add yourself</a>
      </div>

      <form method="get" class="search-row">
        <input name="q" value="{{ q }}" placeholder="Search: BUET, Medical, DU, নাম বা HSC...">
        <button class="btn btn-primary" type="submit">Search</button>
        {% if q %}<a href="/" class="btn btn-ghost">Reset</a>{% endif %}
      </form>

      <div style="display:flex; justify-content:space-between; align-items:center; margin-top: 22px;">
        <h3>{{ heading }}</h3>
        <span class="pill">{{ seniors|length }} shown</span>
      </div>

      <div class="grid">
        {% for s in seniors %}
          <a href="/senior/{{ s[0] }}" class="card">
            {% if s[4] %}
              <img src="/photo/{{ s[0] }}" alt="{{ s[1] }}" class="avatar">
            {% else %}
              <div class="avatar-fallback">{{ s[1][0]|upper }}</div>
            {% endif %}
            <div>
              <div style="font-weight: 700; font-size: 16px;">{{ s[1] }}</div>
              <div class="meta-uni">{{ s[2] }}</div>
              <span class="pill">HSC {{ s[3] }}</span>
            </div>
          </a>
        {% else %}
          <p class="subtitle">No one found.</p>
        {% endfor %}
      </div>
    </div>
  </div>
</body>
</html>
"""

DETAIL = """
<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ s[1] }} — Bhurungamari Bhaiya</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <a href="/" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <div class="detail-top">
        {% if s[6] %}
          <img src="/photo/{{ s[0] }}" alt="{{ s[1] }}" class="detail-img">
        {% else %}
          <div class="avatar-fallback" style="width:112px;height:112px;font-size:40px;">{{ s[1][0]|upper }}</div>
        {% endif %}
        <div>
          <span class="badge">HSC {{ s[3] }}</span>
          <h2 style="margin-top: 8px; font-size: 28px;">{{ s[1] }}</h2>
          <p class="subtitle">{{ s[2] }}</p>
        </div>
      </div>

      <div class="info-list">
        <p><b>University:</b> {{ s[2] }}</p>
        <p><b>HSC year:</b> {{ s[3] }}</p>
        <p><b>Phone:</b> <a href="tel:{{ s[4] }}">{{ s[4] }}</a></p>
      </div>

      <div class="actions">
        <a href="{{ s[5] }}" target="_blank" rel="noopener" class="btn btn-primary">Facebook Profile</a>
        <a href="tel:{{ s[4] }}" class="btn btn-ghost">Call Now</a>
        <a href="/edit/{{ s[0] }}" class="btn btn-warm">Edit profile / Add photo</a>
      </div>
    </div>
  </div>
</body>
</html>
"""

EDIT = """
<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Edit profile</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <a href="/senior/{{ s[0] }}" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <h2>Edit profile</h2>
      <p class="subtitle">তোমার Secret PIN দিয়ে তথ্য ও ছবি আপডেট করো</p>
      {% if error %}<div class="error">{{ error }}</div>{% endif %}
      <form method="post" enctype="multipart/form-data">
        <p><input name="name" value="{{ s[1] }}" placeholder="Your name" required class="field"></p>
        <p><input name="hsc" type="number" value="{{ s[3] }}" placeholder="HSC year" required class="field"></p>
        <p><input name="uni" value="{{ s[2] }}" placeholder="University / Medical" required class="field"></p>
        <p><input name="phone" value="{{ s[4] }}" placeholder="Phone number" required class="field"></p>
        <p><input name="fb" value="{{ s[5] }}" placeholder="Facebook profile link" required class="field"></p>
        <p>
          <label class="subtitle" style="display:block;margin-bottom:6px;">New photo (JPG, PNG, WEBP — max 2 MB, optional):</label>
          <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" class="field">
        </p>
        <p><input name="pin" type="password" placeholder="Enter your Secret PIN" required class="field"></p>
        <button class="btn btn-primary" type="submit">Save changes</button>
      </form>
    </div>
  </div>
</body>
</html>
"""

REGISTER = """
<!doctype html>
<html lang="bn">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Add yourself</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <a href="/" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <h2>Add yourself</h2>
      <p class="subtitle">জুনিয়রদের সাহায্য করতে নিজের প্রোফাইল যুক্ত করো</p>
      {% if error %}<div class="error">{{ error }}</div>{% endif %}
      <form method="post" enctype="multipart/form-data">
        <p><input name="name" placeholder="Your name" required class="field"></p>
        <p><input name="hsc" type="number" placeholder="HSC year" required class="field"></p>
        <p><input name="uni" placeholder="University / Medical" required class="field"></p>
        <p><input name="phone" placeholder="Phone number" required class="field"></p>
        <p><input name="fb" placeholder="Facebook profile link (https://...)" required class="field"></p>
        <p>
          <label class="subtitle" style="display:block;margin-bottom:6px;">Your photo (JPG, PNG, WEBP — max 2 MB, optional):</label>
          <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" class="field">
        </p>
        <p><input name="pin" type="password" placeholder="Secret PIN (to edit later)" required minlength="4" class="field"></p>
        <p><label style="display:flex;gap:8px;align-items:center;"><input type="checkbox" name="ok" required> I agree to show my number and Facebook link on this site.</label></p>
        <button class="btn btn-warm" type="submit">Submit</button>
      </form>
    </div>
  </div>
</body>
</html>
"""

@app.route("/bg.jpg")
def bg_img():
    return send_from_directory(".", "bg.jpg")

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            if q:
                like = "%" + q + "%"
                cur.execute(
                    """
                    SELECT id, name, uni, hsc, (photo_data IS NOT NULL)
                    FROM seniors
                    WHERE uni ILIKE %s OR name ILIKE %s OR CAST(hsc AS TEXT) ILIKE %s
                    ORDER BY id DESC
                    """,
                    (like, like, like)
                )
                heading = "Results"
            else:
                cur.execute(
                    "SELECT id, name, uni, hsc, (photo_data IS NOT NULL) FROM seniors ORDER BY random() LIMIT 6"
                )
                heading = "Some of our seniors"
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template_string(HOME, seniors=rows, q=q, heading=heading)

@app.route("/photo/<int:sid>")
def photo(sid):
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT photo_mime, photo_data FROM seniors WHERE id = %s", (sid,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row or not row[1]:
        abort(404)
    return Response(bytes(row[1]), mimetype=row[0] or "image/jpeg")

@app.route("/senior/<int:sid>")
def senior(sid):
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, uni, hsc, phone, fb, (photo_data IS NOT NULL) FROM seniors WHERE id = %s",
                (sid,)
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        abort(404)
    return render_template_string(DETAIL, s=row)

@app.route("/edit/<int:sid>", methods=["GET", "POST"])
def edit(sid):
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, uni, hsc, phone, fb, pin_hash FROM seniors WHERE id = %s",
                (sid,)
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        abort(404)

    if request.method == "GET":
        return render_template_string(EDIT, s=row, error=None)

    f = request.form
    if not check_password_hash(row[6], f.get("pin", "")):
        return render_template_string(EDIT, s=row, error="Wrong Secret PIN")

    fb = f.get("fb", "").strip()
    if not (fb.startswith("https://") or fb.startswith("http://")):
        return render_template_string(EDIT, s=row, error="Facebook link must start with https://")

    try:
        hsc = int(f.get("hsc", ""))
    except ValueError:
        return render_template_string(EDIT, s=row, error="HSC year must be a number")

    file = request.files.get("photo")
    update_photo = False
    photo_mime = None
    photo_data = None

    if file and file.filename:
        raw = file.read()
        if len(raw) > 2 * 1024 * 1024:
            return render_template_string(EDIT, s=row, error="Photo must be 2 MB or smaller")
        mime = (file.mimetype or "").lower()
        if mime not in ALLOWED_MIMES:
            return render_template_string(EDIT, s=row, error="Only JPG, PNG, or WEBP photos are allowed")
        update_photo = True
        photo_mime = mime
        photo_data = psycopg2.Binary(raw)

    conn = db()
    try:
        with conn, conn.cursor() as cur:
            if update_photo:
                cur.execute(
                    """
                    UPDATE seniors
                    SET name=%s, uni=%s, hsc=%s, phone=%s, fb=%s, photo_mime=%s, photo_data=%s
                    WHERE id=%s
                    """,
                    (f.get("name", "").strip(), f.get("uni", "").strip(), hsc,
                     f.get("phone", "").strip(), fb, photo_mime, photo_data, sid),
                )
            else:
                cur.execute(
                    """
                    UPDATE seniors
                    SET name=%s, uni=%s, hsc=%s, phone=%s, fb=%s
                    WHERE id=%s
                    """,
                    (f.get("name", "").strip(), f.get("uni", "").strip(), hsc,
                     f.get("phone", "").strip(), fb, sid),
                )
    finally:
        conn.close()
    return redirect(f"/senior/{sid}")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template_string(REGISTER, error=None)

    f = request.form
    fb = f.get("fb", "").strip()
    if not (fb.startswith("https://") or fb.startswith("http://")):
        return render_template_string(REGISTER, error="Facebook link must start with https://")

    try:
        hsc = int(f.get("hsc", ""))
    except ValueError:
        return render_template_string(REGISTER, error="HSC year must be a number")

    file = request.files.get("photo")
    photo_mime = None
    photo_data = None

    if file and file.filename:
        raw = file.read()
        if len(raw) > 2 * 1024 * 1024:
            return render_template_string(REGISTER, error="Photo must be 2 MB or smaller")
        mime = (file.mimetype or "").lower()
        if mime not in ALLOWED_MIMES:
            return render_template_string(REGISTER, error="Only JPG, PNG, or WEBP photos are allowed")
        photo_mime = mime
        photo_data = psycopg2.Binary(raw)

    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO seniors (name, uni, hsc, phone, fb, pin_hash, photo_mime, photo_data)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    f.get("name", "").strip(),
                    f.get("uni", "").strip(),
                    hsc,
                    f.get("phone", "").strip(),
                    fb,
                    generate_password_hash(f.get("pin", "")),
                    photo_mime,
                    photo_data,
                ),
            )
    finally:
        conn.close()
    return redirect("/")

@app.errorhandler(413)
def too_large(e):
    return render_template_string(REGISTER, error="Photo must be 2 MB or smaller"), 413

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
