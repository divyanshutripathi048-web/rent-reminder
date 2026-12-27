import os, re, secrets, sqlite3, threading, time, calendar
from datetime import date, datetime
from flask import Flask, request, redirect, session, render_template_string, abort, g

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
PASSWORD = os.environ.get("APP_PASSWORD", "papa123")  # ise badlo
DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "rent.db"))

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.executescript("""
        CREATE TABLE IF NOT EXISTS tenants(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
            rent INTEGER NOT NULL, start_month TEXT NOT NULL, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS payments(
            tenant_id INTEGER, month TEXT, paid_on TEXT, PRIMARY KEY(tenant_id, month));
        """)
        cols = {r["name"] for r in g.db.execute("PRAGMA table_info(tenants)")}
        if "due_day" not in cols:  # purana rent.db bhi chalega
            g.db.execute("ALTER TABLE tenants ADD COLUMN due_day INTEGER DEFAULT 1")
        if "last_sent" not in cols:
            g.db.execute("ALTER TABLE tenants ADD COLUMN last_sent TEXT")
        g.db.commit()
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()

def next_month(m):
    y, mo = map(int, m.split("-"))
    return f"{y + mo // 12}-{mo % 12 + 1:02d}"

def pending(t):
    """start_month se is mahine tak ke unpaid mahine"""
    paid = {r["month"] for r in db().execute("SELECT month FROM payments WHERE tenant_id=?", (t["id"],))}
    m, now, out = t["start_month"], date.today().strftime("%Y-%m"), []
    while m <= now:
        if m not in paid:
            out.append(m)
        m = next_month(m)
    return out

TEST = False # testing: 1 minute. Asli use mein False karo (3 din)
GAP_SECONDS = 60 if TEST else 3 * 24 * 3600
CHECK_SECONDS = 10 if TEST else 3600

def due_date(month, day):
    y, m = map(int, month.split("-"))
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))

def send_message(phone, text):
    # TEST MODE: abhi sirf terminal mein print. Step 3 mein yahan WhatsApp aayega.
    print(f"[TEST] {phone}: {text}", flush=True)

def send_reminders(today=None):
    today = today or date.today()
    sent = 0
    for t in db().execute("SELECT * FROM tenants WHERE active=1").fetchall():
        due = [m for m in pending(t) if due_date(m, t["due_day"]) <= today]
        if not due:
            continue
        if t["last_sent"] and (datetime.now() - datetime.fromisoformat(t["last_sent"])).total_seconds() < GAP_SECONDS:
            continue
        send_message(t["phone"], f"Namaste {t['name']}, {', '.join(due)} ka rent "
                     f"Rs {t['rent'] * len(due)} pending hai. Kripya jama karein.")
        db().execute("UPDATE tenants SET last_sent=? WHERE id=?", (datetime.now().isoformat(timespec="seconds"), t["id"]))
        db().commit()
        sent += 1
    return sent

def scheduler():
    while True:
        try:
            with app.app_context():
                send_reminders()
        except Exception as e:
            print("Reminder error:", e, flush=True)
        time.sleep(CHECK_SECONDS)

@app.before_request
def guard():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)
    if request.endpoint != "login" and not session.get("ok"):
        return redirect("/login")

STYLE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<style>body{font-family:sans-serif;max-width:600px;margin:auto;padding:16px}
input,button{padding:8px;margin:4px 0;font-size:16px}.card{border:1px solid #ccc;border-radius:8px;padding:12px;margin:10px 0}
form{display:inline}</style>"""

LOGIN = STYLE + """<h2>Rent Login</h2><form method=post><input type=hidden name=csrf value="{{session.csrf}}">
<input type=password name=password placeholder=Password required><button>Login</button></form><p>{{error}}</p>"""

HOME = STYLE + """<h2>Naya tenant</h2>
<form method=post action=/add><input type=hidden name=csrf value="{{session.csrf}}">
<input name=name placeholder=Naam required> <input name=phone placeholder="WhatsApp (10 digit)" required>
<input name=rent type=number min=1 placeholder=Rent required>
<input name=due_day type=number min=1 max=31 placeholder="Rent date (1-31)" required><br>
Reminder kis mahine se: <input type=month name=start value="{{default}}" required> <button>Add</button></form>
<p>{{error}}</p>
<form method=post action=/check><input type=hidden name=csrf value="{{session.csrf}}"><button>Reminder abhi check karo</button></form>
<h2>Tenants</h2>
{% for t, due in rows %}<div class=card><b>{{t.name}}</b> | {{t.phone}} | Rs {{t.rent}}<br>
{% if due %}Pending:{% for m in due %} <form method=post action="/paid/{{t.id}}/{{m}}">
<input type=hidden name=csrf value="{{session.csrf}}"><button>{{m}} Paid</button></form>{% endfor %}
{% else %}Kuch pending nahi{% endif %}<br>
<form method=post action="/due/{{t.id}}"><input type=hidden name=csrf value="{{session.csrf}}">
Rent date: <input name=due_day type=number min=1 max=31 value="{{t.due_day}}" required style="width:70px"><button>Save</button></form>
<small>Last message: {{t.last_sent or "nahi gaya"}}</small><br>
<form method=post action="/remove/{{t.id}}" onsubmit="return confirm('Remove karein?')">
<input type=hidden name=csrf value="{{session.csrf}}"><button>Remove</button></form></div>
{% else %}<p>Abhi koi tenant nahi.</p>{% endfor %}"""

@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        if secrets.compare_digest(request.form.get("password", "").encode(), PASSWORD.encode()):
            session["ok"] = True
            return redirect("/")
        error = "Galat password"
    return render_template_string(LOGIN, error=error)

@app.route("/")
def home():
    tenants = db().execute("SELECT * FROM tenants WHERE active=1 ORDER BY name").fetchall()
    return render_template_string(HOME, rows=[(t, pending(t)) for t in tenants],
        default=next_month(date.today().strftime("%Y-%m")), error=request.args.get("error", ""))

def valid_day(d):
    return d.isdigit() and 1 <= int(d) <= 31

@app.post("/due/<int:tid>")
def set_due(tid):
    day = request.form.get("due_day", "")
    if valid_day(day):
        db().execute("UPDATE tenants SET due_day=? WHERE id=?", (int(day), tid))
        db().commit()
    return redirect("/")

@app.post("/check")
def check():
    send_reminders()
    return redirect("/")

@app.post("/add")
def add():
    f = request.form
    name, phone, rent, start = (f.get(k, "").strip() for k in ("name", "phone", "rent", "start"))
    day = f.get("due_day", "")
    if not (valid_day(day) and name and re.fullmatch(r"\d{10}", phone) and rent.isdigit() and int(rent) > 0
            and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", start)):
        return redirect("/?error=Details sahi bharo")
    db().execute("INSERT INTO tenants(name,phone,rent,start_month,due_day) VALUES(?,?,?,?,?)",
                 (name, phone, int(rent), start, int(day)))
    db().commit()
    return redirect("/")

@app.post("/paid/<int:tid>/<month>")
def paid(tid, month):
    db().execute("INSERT OR IGNORE INTO payments VALUES(?,?,?)", (tid, month, date.today().isoformat()))
    db().commit()
    return redirect("/")

@app.post("/remove/<int:tid>")
def remove(tid):
    db().execute("UPDATE tenants SET active=0 WHERE id=?", (tid,))
    db().commit()
    return redirect("/")

if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    app.run(host="0.0.0.0", port=5000)