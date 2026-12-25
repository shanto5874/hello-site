from flask import Flask, request, render_template_string, redirect, abort
from werkzeug.security import generate_password_hash
import os
import psycopg2

app = Flask(__name__)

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
                    photo TEXT
                )
            """)
            # পুরোনো টেবিলে photo কলাম না থাকলে যোগ করবে
            cur.execute("ALTER TABLE seniors ADD COLUMN IF NOT EXISTS photo TEXT")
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
          <img src="{{ s[3] }}" alt="{{ s[1] }}" style="width: 56px; height: 56px; object-fit: cover; border-radius: 50%;">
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
      <img src="{{ s[6] }}" alt="{{ s[1] }}" style="width: 120px; height: 120px; object-fit: cover; border-radius: 50%; border: 2px solid #ccc;">
    {% endif %}
  </div>
  <h2>{{ s[1] }}</h2>
  <p><b>University:</b> {{ s[2] }}</p>
  <p><b>HSC year:</b> {{ s[3] }}</p>
  <p><b>Phone:</b> {{ s[4] }}</p>
  <p><b>Facebook:</b> <a href="{{ s[5] }}" target="_blank">Open profile</a></p>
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
  <form method="post">
    <p><input name="name" placeholder="Your name" required style="width: 100%; padding: 8px;"></p>
    <p><input name="hsc" type="number" placeholder="HSC year" required style="width: 100%; padding: 8px;"></p>
    <p><input name="uni" placeholder="University / Medical" required style="width: 100%; padding: 8px;"></p>
    <p><input name="phone" placeholder="Phone number" required style="width: 100%; padding: 8px;"></p>
    <p><input name="fb" placeholder="Facebook profile link (https://...)" required style="width: 100%; padding: 8px;"></p>
    <p><input name="photo" placeholder="Photo link (optional, https://...)" style="width: 100%; padding: 8px;"></p>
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
                    "SELECT id, name, uni, photo FROM seniors WHERE uni ILIKE %s OR name ILIKE %s",
                    (like, like)
                )
                heading = "Results"
            else:
                cur.execute("SELECT id, name, uni, photo FROM seniors ORDER BY random() LIMIT 4")
                heading = "Some of our seniors"
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template_string(HOME, seniors=rows, q=q, heading=heading)

@app.route("/senior/<int:sid>")
def senior(sid):
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, uni, hsc, phone, fb, photo FROM seniors WHERE id = %s",
                (sid,)
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        abort(404)
    return render_template_string(DETAIL, s=row)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template_string(REGISTER, error=None)
    f = request.form
    fb = f.get("fb", "").strip()
    if not (fb.startswith("https://") or fb.startswith("http://")):
        return render_template_string(REGISTER, error="Facebook link must start with https://")
    photo = f.get("photo", "").strip()
    if photo and not (photo.startswith("https://") or photo.startswith("http://")):
        return render_template_string(REGISTER, error="Photo link must start with https://")
    try:
        hsc = int(f.get("hsc", ""))
    except ValueError:
        return render_template_string(REGISTER, error="HSC year must be a number")
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO seniors (name, uni, hsc, phone, fb, pin_hash, photo) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (f.get("name", "").strip(), f.get("uni", "").strip(), hsc, f.get("phone", "").strip(), fb,
                 generate_password_hash(f.get("pin", "")), photo or None),
            )
    finally:
        conn.close()
    return redirect("/")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
