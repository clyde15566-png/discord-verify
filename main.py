import os
import requests
import psycopg2
from flask import Flask, request, render_template_string

app = Flask(__name__)

CLIENT_ID = os.environ.get("CLIENT_ID")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET")
DATABASE_URL = os.environ.get("DATABASE_URL")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")

DISCORD_TOKEN_URL = "https:" + chr(47)*2 + "discord.com" + chr(47) + "api" + chr(47) + "oauth2" + chr(47) + "token"
DISCORD_USER_URL = "https:" + chr(47)*2 + "discord.com" + chr(47) + "api" + chr(47) + "users" + chr(47) + "@me"
CALLBACK_URL = "https:" + chr(47)*2 + "cblox.vercel.app" + chr(47) + "callback"
HOME_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>CBlox - Verification</title>
  <style>
    body { margin: 0; height: 100vh; display: flex; align-items: center; justify-content: center; background: #0f172a; font-family: system-ui, sans-serif; color: #f8fafc; }
    .card { background: #1e293b; padding: 36px; border-radius: 12px; text-align: center; max-width: 360px; width: 90%; box-shadow: 0 10px 25px rgba(0,0,0,0.3); }
    h1 { margin: 0 0 10px; font-size: 22px; }
    p { margin: 0 0 24px; color: #94a3b8; font-size: 15px; line-height: 1.5; }
    .btn { display: inline-block; background: #5865f2; color: white; text-decoration: none; padding: 12px 24px; border-radius: 8px; font-weight: 600; font-size: 15px; }
    .btn:hover { background: #4752c4; }
  </style>
</head>
<body>
  <div class="card">
    <h1>CBlox Verification</h1>
    <p>Click the button below to verify your Discord account.</p>
    <a class="btn" href="{{ auth_url }}">Verify with Discord</a>
  </div>
</body>
</html>
"""

SUCCESS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>CBlox - Verified</title>
  <style>
    body { margin: 0; height: 100vh; display: flex; align-items: center; justify-content: center; background: #0f172a; font-family: system-ui, sans-serif; color: #f8fafc; }
    .card { background: #1e293b; padding: 36px; border-radius: 12px; text-align: center; max-width: 360px; width: 90%; box-shadow: 0 10px 25px rgba(0,0,0,0.3); }
    .icon { width: 56px; height: 56px; margin: 0 auto 16px; background: #22c55e; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 28px; color: white; }
    h1 { margin: 0 0 8px; font-size: 22px; }
    p { margin: 0; color: #94a3b8; font-size: 15px; line-height: 1.5; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">✓</div>
    <h1>Successfully Verified!</h1>
    <p>Verified as <strong>{{ username }}</strong>. You can close this tab and return to Discord.</p>
  </div>
</body>
</html>
"""

ERROR_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Verification Failed</title>
  <style>
    body { margin: 0; height: 100vh; display: flex; align-items: center; justify-content: center; background: #0f172a; font-family: system-ui, sans-serif; color: #f8fafc; }
    .card { background: #1e293b; padding: 36px; border-radius: 12px; text-align: center; max-width: 360px; width: 90%; box-shadow: 0 10px 25px rgba(0,0,0,0.3); }
    .icon { width: 56px; height: 56px; margin: 0 auto 16px; background: #ef4444; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 28px; color: white; }
    h1 { margin: 0 0 8px; font-size: 22px; }
    p { margin: 0; color: #94a3b8; font-size: 15px; line-height: 1.5; word-break: break-all; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">✕</div>
    <h1>Verification Failed</h1>
    <p>{{ message }}</p>
  </div>
</body>
</html>
"""

def process_verification(code):
    token_res = requests.post(
        DISCORD_TOKEN_URL,
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": CALLBACK_URL,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    token_data = token_res.json()

    if "access_token" not in token_data:
        err = token_data.get("error_description") or token_data.get("error") or str(token_data)
        return render_template_string(ERROR_HTML, message=f"Error: {err} | ID: {CLIENT_ID} | URI: {CALLBACK_URL}"), 400

    access_token = token_data["access_token"]
    refresh_token = token_data["refresh_token"]

    user_res = requests.get(
        DISCORD_USER_URL,
        headers={"Authorization": f"Bearer {access_token}"}
    )
    user_data = user_res.json()
    user_id = user_data.get("id")
    username = user_data.get("username", "User")

    if DATABASE_URL and user_id:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS verified_users (
                user_id TEXT PRIMARY KEY,
                username TEXT,
                access_token TEXT NOT NULL,
                refresh_token TEXT NOT NULL
            );
        """)
        cur.execute("""
            INSERT INTO verified_users (user_id, username, access_token, refresh_token)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                username = EXCLUDED.username,
                access_token = EXCLUDED.access_token,
                refresh_token = EXCLUDED.refresh_token;
        """, (user_id, username, access_token, refresh_token))
        conn.commit()
        cur.close()
        conn.close()
    if WEBHOOK_URL and user_id:
        requests.post(
            WEBHOOK_URL,
            json={
                "embeds": [{
                    "title": "✅ New User Verified",
                    "description": f"**User:** <@{user_id}> (`{username}`)\n**User ID:** `{user_id}`",
                    "color": 2278750
                }]
            }
        )

    return render_template_string(SUCCESS_HTML, username=username)

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def catch_all(path):
    code = request.args.get("code")
    if code:
        return process_verification(code)
    from urllib.parse import quote
    s = chr(47)
    auth_url = f"https:{s}{s}discord.com{s}oauth2{s}authorize?client_id={CLIENT_ID}&response_type=code&redirect_uri={quote(CALLBACK_URL, safe='')}&scope=identify+guilds.join"
    return render_template_string(HOME_HTML, auth_url=auth_url)

