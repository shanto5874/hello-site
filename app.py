from datetime import date
from flask import Flask, request, render_template_string, redirect, abort, Response, send_from_directory, session
from werkzeug.security import generate_password_hash, check_password_hash
import hmac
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
  .menu-wrap {
    position: relative;
  }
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

DETAIL = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ s[1] }} — Our Seniors</title>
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
          <div class="avatar-fallback" style="width:116px;height:116px;font-size:40px;">{{ s[1][0]|upper }}</div>
        {% endif %}
        <div>
          <span class="badge">HSC {{ s[3] }}</span>
          <span class="verified-badge" style="font-size:13px;padding:4px 10px;">Verified</span>
          <h2 style="margin-top: 8px; font-size: 28px;">{{ s[1] }}</h2>
          <p class="subtitle">{{ s[2] }}</p>
        </div>
      </div>

      {% if s[7] %}
        <div class="bio-box">
          <b>How I can help:</b>
          {{ s[7] }}
        </div>
      {% endif %}

      <div class="info-list">
        <p><b>Status:</b> Verified Mentor</p>
        <p><b>Institution:</b> {{ s[2] }}</p>
        <p><b>HSC Batch:</b> {{ s[3] }}</p>
        <p><b>Phone:</b> <a href="tel:{{ s[4] }}">{{ s[4] }}</a></p>
      </div>

      <div class="actions">
        <a href="{{ s[5] }}" target="_blank" rel="noopener" class="btn btn-primary">Facebook Profile</a>
        <a href="tel:{{ s[4] }}" class="btn btn-ghost">Call Now</a>
        <a href="/edit/{{ s[0] }}" class="btn btn-warm">Edit Profile / Photo</a>
      </div>
    </div>
  </div>
</body>
</html>
"""

EDIT = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Edit Profile — Our Seniors</title>
  """ + BASE_HEAD + """
  <script>bindWordCounter("bioField", "bioCounter", "editForm", """ + str(MAX_BIO_WORDS) + """);</script>
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <a href="/senior/{{ s[0] }}" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <h2>Edit Profile</h2>
      <p class="subtitle">Enter your Secret PIN to update your details, bio, and profile photo</p>
      {% if error %}<div class="error">{{ error }}</div>{% endif %}
      <form method="post" enctype="multipart/form-data" id="editForm">
        <p><input name="name" value="{{ s[1] }}" placeholder="Full name" required class="field"></p>
        <p><input name="hsc" type="number" value="{{ s[3] }}" placeholder="HSC year" required class="field"></p>
        <p><input name="uni" value="{{ s[2] }}" placeholder="University / Medical College" required class="field"></p>
        <p><input name="phone" value="{{ s[4] }}" placeholder="Phone number" required class="field"></p>
        <p><input name="fb" value="{{ s[5] }}" placeholder="Facebook profile URL" required class="field"></p>
        <p>
          <label class="subtitle" style="display:block;margin-bottom:6px;">Mentor Bio (how you help juniors — max 100 words):</label>
          <textarea id="bioField" name="bio" placeholder="Share what subjects, exams, or guidance you can offer..." class="field">{{ s[7] or '' }}</textarea>
          <span class="word-meta"><span id="bioCounter">0 / 100 words</span><span>Max 100 words</span></span>
        </p>
        <p>
          <label class="subtitle" style="display:block;margin-bottom:6px;">Profile Photo (JPG, PNG, WEBP — max 2 MB, optional):</label>
          <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" class="field">
        </p>
        <p><input name="pin" type="password" placeholder="Enter your Secret PIN" required class="field"></p>
        <button class="btn btn-primary" type="submit">Save Changes</button>
      </form>
    </div>
  </div>
</body>
</html>
"""

REGISTER = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Become a Mentor — Our Seniors</title>
  """ + BASE_HEAD + """
  <script>bindWordCounter("bioField", "bioCounter", "registerForm", """ + str(MAX_BIO_WORDS) + """);</script>
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <a href="/" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Back</a>
      <h2>Become a Mentor</h2>
      <p class="subtitle">Create your profile to guide junior students from Bhurungamari</p>
      {% if error %}<div class="error">{{ error }}</div>{% endif %}
      {% if submitted %}
        <div class="success">
          <b>Request Submitted!</b><br>
          Your profile is pending admin verification. Once approved, it will go live on the main directory.
        </div>
        <a href="/" class="btn btn-primary">Back to Directory</a>
      {% else %}
        <form method="post" enctype="multipart/form-data" id="registerForm">
          <p><input name="name" value="{{ form.get('name', '') }}" placeholder="Full name" required class="field"></p>
          <p><input name="hsc" type="number" value="{{ form.get('hsc', '') }}" placeholder="HSC year" required class="field"></p>
          <p><input name="uni" value="{{ form.get('uni', '') }}" placeholder="University / Medical College" required class="field"></p>
          <p><input name="phone" value="{{ form.get('phone', '') }}" placeholder="Phone number" required class="field"></p>
          <p><input name="fb" value="{{ form.get('fb', '') }}" placeholder="Facebook profile URL (https://...)" required class="field"></p>
          <p>
            <label class="subtitle" style="display:block;margin-bottom:6px;">Mentor Bio (how you help juniors — max 100 words):</label>
            <textarea id="bioField" name="bio" placeholder="Write a short note so students know how helpful and approachable you are..." class="field">{{ form.get('bio', '') }}</textarea>
            <span class="word-meta"><span id="bioCounter">0 / 100 words</span><span>Max 100 words</span></span>
          </p>
          <p>
            <label class="subtitle" style="display:block;margin-bottom:6px;">Profile Photo (JPG, PNG, WEBP — max 2 MB, optional):</label>
            <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" class="field">
          </p>
          <p><input name="pin" type="password" placeholder="Secret PIN (to edit later)" required minlength="4" class="field"></p>
          <p><label style="display:flex;gap:8px;align-items:center;"><input type="checkbox" name="ok" required> I agree to display my phone number and Facebook link on this site.</label></p>
          <button class="btn btn-warm" type="submit">Submit for Verification</button>
        </form>
      {% endif %}
    </div>
  </div>
</body>
</html>
"""

ADMIN_LOGIN = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sign in for Admin — Our Seniors</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap" style="max-width:440px;">
    <div class="glass">
      <a href="/" class="btn btn-ghost" style="margin-bottom: 16px;">&larr; Home</a>
      <h2>Sign in for Admin</h2>
      <p class="subtitle">Enter your admin password to start the admin dashboard</p>
      {% if error %}<div class="error">{{ error }}</div>{% endif %}
      <form method="post" style="margin-top:14px;">
        <p><input name="password" type="password" placeholder="Admin Password" required class="field"></p>
        <button class="btn btn-primary" type="submit" style="width:100%;">Sign In</button>
      </form>
    </div>
  </div>
</body>
</html>
"""

ADMIN_PANEL = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Admin Panel — Our Seniors</title>
  """ + BASE_HEAD + """
</head>
<body>
  <div class="wrap">
    <div class="glass">
      <div class="hero">
        <div>
          <span class="badge">Admin Dashboard</span>
          <h2 style="margin-top: 8px;">Mentor Management &amp; Visits</h2>
          <p class="subtitle">Approve requests, remove mentors, and check daily site visitors</p>
        </div>
        <div style="display:flex; gap:8px;">
          <a href="/" class="btn btn-ghost btn-sm">View Site</a>
          <a href="/admin/logout" class="btn btn-danger btn-sm">Logout</a>
        </div>
      </div>

      <div class="stats-bar">
        <div class="stat-box">
          <div class="stat-num">{{ today_views }}</div>
          <div class="stat-label">Today's Visits</div>
        </div>
        <div class="stat-box">
          <div class="stat-num">{{ total_views }}</div>
          <div class="stat-label">Total Visits</div>
        </div>
        <div class="stat-box">
          <div class="stat-num">{{ pending|length }}</div>
          <div class="stat-label">Pending Requests</div>
        </div>
        <div class="stat-box">
          <div class="stat-num">{{ approved|length }}</div>
          <div class="stat-label">Approved Mentors</div>
        </div>
      </div>

      <div class="section-head">
        <h3>Daily Visits (Last 7 Days)</h3>
        <span class="pill">Admin Only</span>
      </div>

      <table class="visit-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Visits</th>
          </tr>
        </thead>
        <tbody>
          {% for v in recent_visits %}
            <tr>
              <td>{{ v[0] }}</td>
              <td><b>{{ v[1] }}</b></td>
            </tr>
          {% else %}
            <tr>
              <td colspan="2" class="subtitle">No visits recorded yet.</td>
            </tr>
          {% endfor %}
        </tbody>
      </table>

      <div class="section-head">
        <h3>Pending Mentor Requests</h3>
        <span class="pill">{{ pending|length }} pending</span>
      </div>

      {% for p in pending %}
        <div class="admin-card">
          <div style="display:flex; align-items:flex-start; gap:14px; max-width:580px;">
            {% if p[6] %}
              <img src="/photo/{{ p[0] }}" alt="{{ p[1] }}" class="avatar">
            {% else %}
              <div class="avatar-fallback">{{ p[1][0]|upper }}</div>
            {% endif %}
            <div>
              <div style="font-weight:700; font-size:16px;">
                {{ p[1] }} <span class="pending-badge">Pending</span>
              </div>
              <div class="meta-uni">{{ p[2] }} &bull; HSC {{ p[3] }}</div>
              {% if p[7] %}
                <div class="card-bio" style="-webkit-line-clamp:5;"><b>Bio:</b> {{ p[7] }}</div>
              {% endif %}
              <div style="font-size:13px; color:#334155; margin-top:4px;">
                Phone: <a href="tel:{{ p[4] }}">{{ p[4] }}</a> |
                <a href="{{ p[5] }}" target="_blank" rel="noopener">Facebook Profile</a>
              </div>
            </div>
          </div>
          <div style="display:flex; gap:8px;">
            <form method="post" action="/admin/approve/{{ p[0] }}" style="margin:0;">
              <button class="btn btn-primary btn-sm" type="submit">Confirm</button>
            </form>
            <form method="post" action="/admin/reject/{{ p[0] }}" style="margin:0;" onsubmit="return confirm('Reject and delete this request?');">
              <button class="btn btn-danger btn-sm" type="submit">Reject</button>
            </form>
          </div>
        </div>
      {% else %}
        <p class="subtitle" style="margin-top:12px;">No pending requests right now.</p>
      {% endfor %}

      <div class="section-head">
        <h3>Approved Mentors</h3>
        <span class="pill">{{ approved|length }} active</span>
      </div>

      {% for m in approved %}
        <div class="admin-card">
          <div style="display:flex; align-items:flex-start; gap:14px; max-width:580px;">
            {% if m[6] %}
              <img src="/photo/{{ m[0] }}" alt="{{ m[1] }}" class="avatar">
            {% else %}
              <div class="avatar-fallback">{{ m[1][0]|upper }}</div>
            {% endif %}
            <div>
              <div style="font-weight:700; font-size:16px;">
                {{ m[1] }} <span class="verified-badge">Verified</span>
              </div>
              <div class="meta-uni">{{ m[2] }} &bull; HSC {{ m[3] }}</div>
              {% if m[7] %}
                <div class="card-bio" style="-webkit-line-clamp:5;"><b>Bio:</b> {{ m[7] }}</div>
              {% endif %}
              <div style="font-size:13px; color:#334155; margin-top:4px;">
                Phone: <a href="tel:{{ m[4] }}">{{ m[4] }}</a> |
                <a href="{{ m[5] }}" target="_blank" rel="noopener">Facebook Profile</a>
              </div>
            </div>
          </div>
          <div style="display:flex; gap:8px;">
            <a href="/senior/{{ m[0] }}" class="btn btn-ghost btn-sm">Profile</a>
            <form method="post" action="/admin/delete/{{ m[0] }}" style="margin:0;" data-name="{{ m[1] }}" onsubmit="return confirm('Permanently delete ' + this.dataset.name + ' and all their data?');">
              <button class="btn btn-danger btn-sm" type="submit">Delete</button>
            </form>
          </div>
        </div>
      {% else %}
        <p class="subtitle" style="margin-top:12px;">No approved mentors yet.</p>
      {% endfor %}
    </div>
  </div>
</body>
</html>
"""

@app.route("/bg.jpg")
def bg_img():
    return send_from_directory(".", "bg.jpg")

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
                heading = "Search Results"
            else:
                cur.execute(
                    """
                    SELECT id, name, uni, hsc, (photo_data IS NOT NULL), COALESCE(bio, '')
                    FROM seniors
                    WHERE status = 'approved'
                    ORDER BY id DESC
                    """,
                )
                heading = "Verified Mentors"
            seniors = cur.fetchall()
    finally:
        conn.close()

    return render_template_string(HOME, seniors=seniors, q=q, heading=heading)

@app.route("/photo/<int:senior_id>")
def photo(senior_id: int):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT photo_mime, photo_data, status FROM seniors WHERE id = %s",
                (senior_id,),
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row[0] or not row[1]:
        abort(404)
    mime, data, status = row
    if status != "approved" and not is_admin():
        abort(404)
    return Response(bytes(data), mimetype=mime)

@app.route("/senior/<int:senior_id>")
def senior_detail(senior_id: int):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, uni, hsc, phone, fb, (photo_data IS NOT NULL), COALESCE(bio, ''), status
                FROM seniors
                WHERE id = %s
                """,
                (senior_id,),
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if not row or (row[8] != "approved" and not is_admin()):
        abort(404)
    return render_template_string(DETAIL, s=row)

@app.route("/edit/<int:senior_id>", methods=["GET", "POST"])
def edit_senior(senior_id: int):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, uni, hsc, phone, fb, (photo_data IS NOT NULL), COALESCE(bio, ''), pin_hash
                FROM seniors
                WHERE id = %s
                """,
                (senior_id,),
            )
            row = cur.fetchone()
        if not row:
            abort(404)

        error = None
        if request.method == "POST":
            pin = request.form.get("pin", "")
            if not check_password_hash(row[8], pin):
                error = "Invalid Secret PIN."
            else:
                name = request.form.get("name", "").strip()
                uni = request.form.get("uni", "").strip()
                phone = request.form.get("phone", "").strip()
                fb = safe_fb_url(request.form.get("fb", ""))
                bio = request.form.get("bio", "").strip()
                try:
                    hsc = int(request.form.get("hsc", "0"))
                except ValueError:
                    hsc = 0

                if not (name and uni and phone and fb and hsc):
                    error = "Please fill in all required fields with a valid http(s) Facebook URL."
                elif count_words(bio) > MAX_BIO_WORDS:
                    error = f"Bio must be {MAX_BIO_WORDS} words or fewer."

                photo_file = request.files.get("photo")
                photo_mime = None
                photo_data = None
                if not error and photo_file and photo_file.filename:
                    mime = (photo_file.mimetype or "").lower()
                    if mime not in ALLOWED_MIMES:
                        error = "Photo must be JPG, PNG, or WEBP."
                    else:
                        photo_data = photo_file.read()
                        photo_mime = mime

                if not error:
                    with conn, conn.cursor() as cur:
                        if photo_data is not None:
                            cur.execute(
                                """
                                UPDATE seniors
                                SET name=%s, uni=%s, hsc=%s, phone=%s, fb=%s, bio=%s, photo_mime=%s, photo_data=%s
                                WHERE id=%s
                                """,
                                (name, uni, hsc, phone, fb, bio, photo_mime, psycopg2.Binary(photo_data), senior_id),
                            )
                        else:
                            cur.execute(
                                """
                                UPDATE seniors
                                SET name=%s, uni=%s, hsc=%s, phone=%s, fb=%s, bio=%s
                                WHERE id=%s
                                """,
                                (name, uni, hsc, phone, fb, bio, senior_id),
                            )
                    return redirect(f"/senior/{senior_id}")
    finally:
        conn.close()

    return render_template_string(EDIT, s=row, error=error)

@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    submitted = False
    form_data = {}

    if request.method == "POST":
        form_data = {
            "name": request.form.get("name", "").strip(),
            "hsc": request.form.get("hsc", "").strip(),
            "uni": request.form.get("uni", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "fb": safe_fb_url(request.form.get("fb", "")),
            "bio": request.form.get("bio", "").strip(),
        }
        pin = request.form.get("pin", "")
        agreed = request.form.get("ok") == "on"

        try:
            hsc = int(form_data["hsc"])
        except ValueError:
            hsc = 0

        photo_file = request.files.get("photo")
        photo_mime = None
        photo_data = None
        if photo_file and photo_file.filename:
            mime = (photo_file.mimetype or "").lower()
            if mime not in ALLOWED_MIMES:
                error = "Photo must be JPG, PNG, or WEBP."
            else:
                photo_data = photo_file.read()
                photo_mime = mime

        if not error and not (form_data["name"] and form_data["uni"] and form_data["phone"] and form_data["fb"] and hsc):
            error = "Please complete all required fields and enter a valid http(s) Facebook URL."
        elif not error and len(pin) < 4:
            error = "Secret PIN must be at least 4 characters."
        elif not error and not agreed:
            error = "Please confirm consent to display your contact details."
        elif not error and count_words(form_data["bio"]) > MAX_BIO_WORDS:
            error = f"Bio must be {MAX_BIO_WORDS} words or fewer."

        if not error:
            conn = db()
            try:
                with conn, conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO seniors (name, uni, hsc, phone, fb, pin_hash, photo_mime, photo_data, status, bio)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
                        """,
                        (
                            form_data["name"],
                            form_data["uni"],
                            hsc,
                            form_data["phone"],
                            form_data["fb"],
                            generate_password_hash(pin),
                            photo_mime,
                            psycopg2.Binary(photo_data) if photo_data is not None else None,
                            form_data["bio"],
                        ),
                    )
                submitted = True
            finally:
                conn.close()

    return render_template_string(REGISTER, error=error, submitted=submitted, form=form_data)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if not is_admin():
        error = None
        if request.method == "POST":
            pw = request.form.get("password", "")
            if ADMIN_PASSWORD != "PUT_YOUR_ADMIN_PASSWORD_HERE" and hmac.compare_digest(pw, ADMIN_PASSWORD):
                session["is_admin"] = True
                return redirect("/admin")
            error = "Invalid admin password (or ADMIN_PASSWORD is not configured)."
        return render_template_string(ADMIN_LOGIN, error=error)

    today = date.today()
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, uni, hsc, phone, fb, (photo_data IS NOT NULL), COALESCE(bio, '')
                FROM seniors
                WHERE status = 'pending'
                ORDER BY id DESC
                """
            )
            pending = cur.fetchall()

            cur.execute(
                """
                SELECT id, name, uni, hsc, phone, fb, (photo_data IS NOT NULL), COALESCE(bio, '')
                FROM seniors
                WHERE status = 'approved'
                ORDER BY id DESC
                """
            )
            approved = cur.fetchall()

            cur.execute("SELECT COALESCE(views, 0) FROM daily_visits WHERE visit_date = %s", (today,))
            row_today = cur.fetchone()
            today_views = row_today[0] if row_today else 0

            cur.execute("SELECT COALESCE(SUM(views), 0) FROM daily_visits")
            total_views = cur.fetchone()[0]

            cur.execute(
                """
                SELECT visit_date, views
                FROM daily_visits
                ORDER BY visit_date DESC
                LIMIT 7
                """
            )
            recent_visits = cur.fetchall()
    finally:
        conn.close()

    return render_template_string(
        ADMIN_PANEL,
        pending=pending,
        approved=approved,
        today_views=today_views,
        total_views=total_views,
        recent_visits=recent_visits,
    )

@app.post("/admin/approve/<int:senior_id>")
def admin_approve(senior_id: int):
    if not is_admin():
        abort(403)
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("UPDATE seniors SET status = 'approved' WHERE id = %s", (senior_id,))
    finally:
        conn.close()
    return redirect("/admin")

@app.post("/admin/reject/<int:senior_id>")
def admin_reject(senior_id: int):
    if not is_admin():
        abort(403)
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM seniors WHERE id = %s AND status = 'pending'", (senior_id,))
    finally:
        conn.close()
    return redirect("/admin")

@app.post("/admin/delete/<int:senior_id>")
def admin_delete(senior_id: int):
    if not is_admin():
        abort(403)
    conn = db()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("DELETE FROM seniors WHERE id = %s", (senior_id,))
    finally:
        conn.close()
    return redirect("/admin")

@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
