import asyncio
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from functools import wraps

import discord
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template_string, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("DATABASE_PATH", os.path.join(BASE_DIR, "moderation.db"))
BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "")
SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "")

if not BOT_TOKEN:
    raise RuntimeError("Set DISCORD_BOT_TOKEN in your .env file.")
if not DASHBOARD_PASSWORD:
    raise RuntimeError("Set DASHBOARD_PASSWORD in your .env file.")
if len(SECRET_KEY) < 32:
    raise RuntimeError("Set FLASK_SECRET_KEY to a random string of at least 32 characters.")

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=3600,
)

def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS targets (
                user_id TEXT PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 1,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                guild_name TEXT NOT NULL,
                channel_name TEXT NOT NULL,
                result TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

def now_iso():
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

def add_log(user_id, guild_name, channel_name, result, detail):
    with db() as conn:
        conn.execute(
            "INSERT INTO logs (user_id, guild_name, channel_name, result, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(user_id), guild_name, channel_name, result, detail, now_iso()),
        )

def get_targets():
    with db() as conn:
        return conn.execute("SELECT * FROM targets ORDER BY created_at DESC").fetchall()

def target_is_enabled(user_id):
    with db() as conn:
        row = conn.execute("SELECT enabled FROM targets WHERE user_id = ?", (str(user_id),)).fetchone()
        return bool(row and row["enabled"])

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]

app.jinja_env.globals["csrf_token"] = csrf_token

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("authenticated"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def csrf_protect():
    submitted = request.form.get("_csrf", "")
    expected = session.get("_csrf", "")
    if not expected or not secrets.compare_digest(submitted, expected):
        return False
    return True

LOGIN_TEMPLATE = """
<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · Voice Moderator</title><style>
:root{color-scheme:dark}body{font:16px system-ui;background:#10131a;color:#eef2f7;display:grid;place-items:center;min-height:100vh;margin:0}
.card{width:min(390px,calc(100% - 40px));background:#1b2230;padding:28px;border:1px solid #30394a;border-radius:16px;box-sizing:border-box}
h1{font-size:22px;margin:0 0 8px}p{color:#aab5c5}input{width:100%;box-sizing:border-box;padding:12px;border-radius:9px;border:1px solid #455168;background:#111722;color:white;margin:8px 0 16px}
button{width:100%;padding:12px;border:0;border-radius:9px;background:#5865f2;color:white;font-weight:700;cursor:pointer}.error{color:#ff9b9b}
</style></head><body><div class="card"><h1>Voice Moderator</h1><p>Sign in to manage this server's moderation rules.</p>
{% for message in get_flashed_messages() %}<p class="error">{{message}}</p>{% endfor %}
<form method="post"><input type="hidden" name="_csrf" value="{{csrf_token()}}">
<label for="password">Dashboard password</label><input id="password" name="password" type="password" required autofocus>
<button>Sign in</button></form></div></body></html>
"""

DASHBOARD_TEMPLATE = """
<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voice Moderator Dashboard</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{font:15px system-ui;background:#10131a;color:#eef2f7;margin:0}
main{max-width:1050px;margin:36px auto;padding:0 18px}.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
h1{font-size:25px;margin:0}h2{font-size:18px;margin:0 0 16px}.muted{color:#aab5c5}.panel{background:#1b2230;border:1px solid #30394a;border-radius:14px;padding:20px;margin:18px 0}
input{padding:11px;border-radius:8px;border:1px solid #455168;background:#111722;color:white;min-width:0}
button,.btn{display:inline-block;padding:10px 14px;border:0;border-radius:8px;background:#5865f2;color:white;text-decoration:none;font-weight:650;cursor:pointer}
button.secondary,.btn.secondary{background:#394456}button.danger{background:#a83b49}button.green{background:#247b58}
form.inline{display:inline-flex;gap:8px;align-items:center;flex-wrap:wrap}.addform input[type=text]{width:min(280px,100%)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:11px 8px;border-bottom:1px solid #30394a;vertical-align:middle}th{color:#aab5c5;font-weight:600}
.pill{display:inline-block;border-radius:20px;padding:3px 9px;background:#263c34;color:#9ce0bf;font-size:12px}.pill.off{background:#453039;color:#ffb3bd}
.flash{padding:10px 12px;background:#28354a;border-radius:8px;margin:10px 0}.actions{display:flex;gap:7px;flex-wrap:wrap}.small{font-size:13px}
@media(max-width:650px){table,tbody,tr,td{display:block}thead{display:none}tr{border-bottom:1px solid #30394a;padding:8px 0}td{border:0;padding:5px 0}td:before{content:attr(data-label) ": ";color:#aab5c5;font-weight:600}}
</style></head><body><main>
<div class="top"><div><h1>Voice Moderator</h1><div class="muted">Single-server moderation dashboard</div></div>
<form method="post" action="{{url_for('logout')}}"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><button class="secondary">Log out</button></form></div>
{% for message in get_flashed_messages() %}<div class="flash">{{message}}</div>{% endfor %}
<section class="panel"><h2>Add a user to the moderation list</h2>
<form class="inline addform" method="post" action="{{url_for('add_target')}}"><input type="hidden" name="_csrf" value="{{csrf_token()}}">
<input type="text" name="user_id" placeholder="Discord user ID" inputmode="numeric" pattern="[0-9]{17,20}" required>
<input type="text" name="note" placeholder="Optional note (e.g. moderator action)">
<button>Add user</button></form><p class="muted small">Only add accounts you are authorized to moderate in the server you manage.</p></section>
<section class="panel"><h2>Moderation rules</h2>
{% if targets %}<table><thead><tr><th>User ID</th><th>Note</th><th>Status</th><th>Controls</th></tr></thead><tbody>
{% for t in targets %}<tr><td data-label="User ID"><code>{{t.user_id}}</code></td><td data-label="Note">{{t.note or "—"}}</td>
<td data-label="Status"><span class="pill {{'off' if not t.enabled else ''}}">{{'Enabled' if t.enabled else 'Disabled'}}</span></td>
<td data-label="Controls"><div class="actions">
<form method="post" action="{{url_for('toggle_target', user_id=t.user_id)}}"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><button class="{{'secondary' if t.enabled else 'green'}}">{{'Disable' if t.enabled else 'Enable'}}</button></form>
<form method="post" action="{{url_for('delete_target', user_id=t.user_id)}}" onsubmit="return confirm('Remove this user from the list?')"><input type="hidden" name="_csrf" value="{{csrf_token()}}"><button class="danger">Remove</button></form>
</div></td></tr>{% endfor %}</tbody></table>{% else %}<p class="muted">No users have been added.</p>{% endif %}
</section>
<section class="panel"><h2>Recent activity</h2>
{% if logs %}<table><thead><tr><th>Time</th><th>User ID</th><th>Voice channel</th><th>Result</th><th>Details</th></tr></thead><tbody>
{% for log in logs %}<tr><td data-label="Time" class="small">{{log.created_at}}</td><td data-label="User ID">{{log.user_id}}</td><td data-label="Voice channel">{{log.channel_name}}</td><td data-label="Result">{{log.result}}</td><td data-label="Details">{{log.detail}}</td></tr>{% endfor %}
</tbody></table>{% else %}<p class="muted">No moderation events yet.</p>{% endif %}
</section>
<p class="muted small">Bot status is shown in the terminal where the app is running. This dashboard controls rules; it does not grant Discord permissions.</p>
</main></body></html>
"""

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("authenticated"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        if not csrf_protect():
            flash("Session validation failed. Please try again.")
            return redirect(url_for("login"))
        # Small per-process delay to slow repeated password guesses.
        key = request.remote_addr or "unknown"
        attempts = LOGIN_ATTEMPTS.get(key, [])
        attempts = [t for t in attempts if time.time() - t < 300]
        if len(attempts) >= 8:
            time.sleep(1)
            flash("Too many attempts. Wait a few minutes and try again.")
            LOGIN_ATTEMPTS[key] = attempts
            return redirect(url_for("login"))
        if secrets.compare_digest(request.form.get("password", ""), DASHBOARD_PASSWORD):
            session.clear()
            session["authenticated"] = True
            session.permanent = True
            return redirect(url_for("dashboard"))
        attempts.append(time.time())
        LOGIN_ATTEMPTS[key] = attempts
        time.sleep(0.6)
        flash("Incorrect password.")
    return render_template_string(LOGIN_TEMPLATE)

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    if not csrf_protect():
        flash("Session validation failed.")
        return redirect(url_for("dashboard"))
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    with db() as conn:
        logs = conn.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 40").fetchall()
    return render_template_string(DASHBOARD_TEMPLATE, targets=get_targets(), logs=logs)

@app.route("/targets", methods=["POST"])
@login_required
def add_target():
    if not csrf_protect():
        flash("Session validation failed.")
        return redirect(url_for("dashboard"))
    user_id = request.form.get("user_id", "").strip()
    note = request.form.get("note", "").strip()[:120]
    if not user_id.isdigit() or not 17 <= len(user_id) <= 20:
        flash("Enter a valid Discord user ID (17–20 digits).")
    else:
        with db() as conn:
            conn.execute(
                "INSERT INTO targets (user_id, enabled, note, created_at) VALUES (?, 1, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET enabled=1, note=excluded.note",
                (user_id, note, now_iso()),
            )
        flash(f"Added {user_id}; its rule is enabled.")
    return redirect(url_for("dashboard"))

@app.route("/targets/<user_id>/toggle", methods=["POST"])
@login_required
def toggle_target(user_id):
    if not csrf_protect():
        flash("Session validation failed.")
        return redirect(url_for("dashboard"))
    with db() as conn:
        conn.execute("UPDATE targets SET enabled = CASE enabled WHEN 1 THEN 0 ELSE 1 END WHERE user_id = ?", (user_id,))
    flash(f"Updated rule for {user_id}.")
    return redirect(url_for("dashboard"))

@app.route("/targets/<user_id>/delete", methods=["POST"])
@login_required
def delete_target(user_id):
    if not csrf_protect():
        flash("Session validation failed.")
        return redirect(url_for("dashboard"))
    with db() as conn:
        conn.execute("DELETE FROM targets WHERE user_id = ?", (user_id,))
    flash(f"Removed {user_id}.")
    return redirect(url_for("dashboard"))

LOGIN_ATTEMPTS = {}

intents = discord.Intents.default()
intents.guilds = True
intents.voice_states = True
intents.members = True

bot = discord.Client(intents=intents)

@bot.event
async def on_ready():
    print(f"Discord bot connected as {bot.user}.")
    print("Voice moderation is monitoring enabled rules.")

@bot.event
async def on_voice_state_update(member, before, after):
    # Trigger on a new voice connection or a move between voice channels.
    if after.channel is None or before.channel == after.channel:
        return
    if not target_is_enabled(member.id):
        return

    channel_name = after.channel.name
    guild_name = member.guild.name
    try:
        await member.move_to(None, reason="Enabled voice moderation rule")
        add_log(member.id, guild_name, channel_name, "Disconnected", "User joined or moved into voice; rule was enabled.")
        print(f"Disconnected moderated user {member.id} from {channel_name} in {guild_name}.")
    except discord.Forbidden:
        add_log(member.id, guild_name, channel_name, "Failed", "Missing Move Members permission or role hierarchy prevents action.")
        print(f"Could not disconnect {member.id}: check Move Members permission and role hierarchy.")
    except discord.HTTPException as exc:
        add_log(member.id, guild_name, channel_name, "Failed", f"Discord API error: {exc}")
        print(f"Discord API error while disconnecting {member.id}: {exc}")

def run_bot():
    bot.run(BOT_TOKEN)

if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_bot, daemon=True, name="discord-bot").start()
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "5000"))
    print(f"Dashboard starting at http://{host}:{port}")
    app.run(host=host, port=port, debug=False, use_reloader=False)
