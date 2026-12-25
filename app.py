from flask import Flask, request, render_template_string, redirect, abort, Response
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

HOME = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Bhurungamari Bhaiya</title>
</head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
  <h2>Bhurungamari Bhaiya</h2>
  <form method="get">
    <input name="q" value="{{ q }}" placeholder="Search: BUET, Medical..."
           style="width: 70%; padding: 8px;">
    <button style="padding: 8px;">Search</button>
  </form>
  <p><a href="/register">Are you a mentor? Add yourself</a></p>
  <h3>{{ heading }}</h3>
  {% for s in seniors %}
    <a href="/senior/{{ s[0] }}" style="text-decoration: none; color: black;">
      <div style="border: 1px solid #ccc; padding: 10px; margin: 8px 0; display: flex; align-items: center; gap: 12px;">
        {% if s[3] %}
          <img src="/photo/{{ s[0] }}" alt="{{ s[1] }}" style="width: 56px; height: 56px; object-fit: cover; border-radius: 50%;">
        {% else %}
          <div style="width: 56px; height: 56px; border-radius: 50%; background: #e0e0e0; display: flex; align-items: center; justify-content: center; font-weight: bold;">
            {{ s[1][0] }}
          </div>
        {% endif %}
        <div>
          <b>{{ s[1] }}</b><br>{{ s[2] }}
        </div>
      </div>
    </a>
  {% else %}
    <p>No one found.</p>
  {% endfor %}
</body>
</html>
"""

DETAIL = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ s[1] }}</title>
</head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
  <a href="/">&larr; Back</a>
  <div style="margin-top: 16px;">
    {% if s[6] %}
      <img src="/photo/{{ s[0] }}" alt="{{ s[1] }}" style="width: 120px; height: 120px; object-fit: cover; border-radius: 50%; border: 2px solid #ccc;">
    {% endif %}
  </div>
  <h2>{{ s[1] }}</h2>
  <p><b>University:</b> {{ s[2] }}</p>
  <p><b>HSC year:</b> {{ s[3] }}</p>
  <p><b>Phone:</b> {{ s[4] }}</p>
  <p><b>Facebook:</b> <a href="{{ s[5] }}" target="_blank">Open profile</a></p>
  <p><a href="/edit/{{ s[0] }}">Edit profile / Add photo</a></p>
</body>
</html>
"""

EDIT = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Edit profile</title>
</head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
  <a href="/senior/{{ s[0] }}">&larr; Back</a>
  <h2>Edit profile</h2>
  {% if error %}<p style="color: red;">{{ error }}</p>{% endif %}
  <form method="post" enctype="multipart/form-data">
    <p><input name="name" value="{{ s[1] }}" placeholder="Your name" required style="width: 100%; padding: 8px;"></p>
    <p><input name="hsc" type="number" value="{{ s[3] }}" placeholder="HSC year" required style="width: 100%; padding: 8px;"></p>
    <p><input name="uni" value="{{ s[2] }}" placeholder="University / Medical" required style="width: 100%; padding: 8px;"></p>
    <p><input name="phone" value="{{ s[4] }}" placeholder="Phone number" required style="width: 100%; padding: 8px;"></p>
    <p><input name="fb" value="{{ s[5] }}" placeholder="Facebook profile link" required style="width: 100%; padding: 8px;"></p>
    <p>
      <label>New photo (JPG, PNG, WEBP — max 2 MB, optional):</label><br>
      <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" style="margin-top: 6px;">
    </p>
    <p><input name="pin" type="password" placeholder="Enter your Secret PIN" required style="width: 100%; padding: 8px;"></p>
    <button style="padding: 10px;">Save changes</button>
  </form>
</body>
</html>
"""

REGISTER = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Add yourself</title>
</head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
  <a href="/">&larr; Back</a>
  <h2>Add yourself</h2>
  {% if error %}<p style="color: red;">{{ error }}</p>{% endif %}
  <form method="post" enctype="multipart/form-data">
    <p><input name="name" placeholder="Your name" required style="width: 100%; padding: 8px;"></p>
    <p><input name="hsc" type="number" placeholder="HSC year" required style="width: 100%; padding: 8px;"></p>
    <p><input name="uni" placeholder="University / Medical" required style="width: 100%; padding: 8px;"></p>
    <p><input name="phone" placeholder="Phone number" required style="width: 100%; padding: 8px;"></p>
    <p><input name="fb" placeholder="Facebook profile link (https://...)" required style="width: 100%; padding: 8px;"></p>
    <p>
      <label>Your photo (JPG, PNG, WEBP — max 2 MB, optional):</label><br>
      <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" style="margin-top: 6px;">
    </p>
    <p><input name="pin" type="password" placeholder="Secret PIN (to edit later)" required minlength="4" style="width: 100%; padding: 8px;"></p>
    <p><label><input type="checkbox" name="ok" required> I agree to show my number and Facebook link on this site.</label></p>
    <button style="padding: 10px;">Submit</button>
  </form>
</body>
</html>
"""

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            if q:
                like = "%" + q + "%"
                cur.execute(
                    "SELECT id, name, uni, (photo_data IS NOT NULL) FROM seniors WHERE uni ILIKE %s OR name ILIKE %s",
                    (like, like)
                )
                heading = "Results"
            else:
                cur.execute("SELECT id, name, uni, (photo_data IS NOT NULL) FROM seniors ORDER BY random() LIMIT 4")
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
