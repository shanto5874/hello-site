from flask import Flask, request, render_template_string
import os
import random

app = Flask(__name__)

SENIORS = [
    {"name": "Rahim Uddin", "uni": "BUET", "hsc": 2022},
    {"name": "Karim Hasan", "uni": "BUET", "hsc": 2021},
    {"name": "Nusrat Jahan", "uni": "Dhaka Medical College", "hsc": 2022},
    {"name": "Sabbir Ahmed", "uni": "RUET", "hsc": 2020},
    {"name": "Tania Akter", "uni": "Rajshahi Medical College", "hsc": 2021},
    {"name": "Mehedi Hasan", "uni": "Dhaka University", "hsc": 2022},
]

PAGE = """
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
    <div style="border: 1px solid #ccc; padding: 10px; margin: 8px 0;">
      <b>{{ s.name }}</b><br>
      {{ s.uni }} | HSC {{ s.hsc }}
    </div>
  {% else %}
    <p>No one found.</p>
  {% endfor %}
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
    return render_template_string(PAGE, seniors=found, q=q, heading=heading)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
