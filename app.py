from flask import Flask, request, render_template_string, abort
import os
import random

app = Flask(__name__)

SENIORS = [
    {"id": 1, "name": "Rahim Uddin", "uni": "BUET", "hsc": 2022,
     "phone": "01700000001", "fb": "https://facebook.com/example1"},
    {"id": 2, "name": "Karim Hasan", "uni": "BUET", "hsc": 2021,
     "phone": "01700000002", "fb": "https://facebook.com/example2"},
    {"id": 3, "name": "Nusrat Jahan", "uni": "Dhaka Medical College", "hsc": 2022,
     "phone": "01700000003", "fb": "https://facebook.com/example3"},
    {"id": 4, "name": "Sabbir Ahmed", "uni": "RUET", "hsc": 2020,
     "phone": "01700000004", "fb": "https://facebook.com/example4"},
    {"id": 5, "name": "Tania Akter", "uni": "Rajshahi Medical College", "hsc": 2021,
     "phone": "01700000005", "fb": "https://facebook.com/example5"},
    {"id": 6, "name": "Mehedi Hasan", "uni": "Dhaka University", "hsc": 2022,
     "phone": "01700000006", "fb": "https://facebook.com/example6"},
]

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
  <h3>{{ heading }}</h3>
  {% for s in seniors %}
    <a href="/senior/{{ s.id }}" style="text-decoration: none; color: black;">
      <div style="border: 1px solid #ccc; padding: 10px; margin: 8px 0;">
        <b>{{ s.name }}</b><br>
        {{ s.uni }}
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
  <title>{{ s.name }}</title>
</head>
<body style="font-family: sans-serif; max-width: 600px; margin: auto; padding: 16px;">
  <a href="/">&larr; Back</a>
  <h2>{{ s.name }}</h2>
  <p><b>University:</b> {{ s.uni }}</p>
  <p><b>HSC year:</b> {{ s.hsc }}</p>
  <p><b>Phone:</b> {{ s.phone }}</p>
  <p><b>Facebook:</b> <a href="{{ s.fb }}" target="_blank">Open profile</a></p>
</body>
</html>
"""

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    if q:
        found = [s for s in SENIORS
                 if q.lower() in s["uni"].lower() or q.lower() in s["name"].lower()]
        heading = "Results"
    else:
        found = random.sample(SENIORS, min(4, len(SENIORS)))
        heading = "Some of our seniors"
    return render_template_string(HOME, seniors=found, q=q, heading=heading)

@app.route("/senior/<int:sid>")
def senior(sid):
    for s in SENIORS:
        if s["id"] == sid:
            return render_template_string(DETAIL, s=s)
    abort(404)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
