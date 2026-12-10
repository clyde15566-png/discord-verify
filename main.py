import os
import requests
import psycopg2
from flask import Flask, request, render_template_string

app = Flask(__name__)

CLIENT_ID = os.environ.get("CLIENT_ID")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET")
REDIRECT_URI = os.environ.get("REDIRECT_URI")
DATABASE_URL = os.environ.get("DATABASE_URL")

SUCCESS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Verification Complete</title>
  <style>
    body {
      margin: 0;
      height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background-color: #1e1f22;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #f2f3f5;
    }
    .card {
      background-color: #2b2d31;
      padding: 40px 32px;
      border-radius: 12px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
      text-align: center;
      max-width: 380px;
      width: 90%;
    }
    .icon {
      width: 64px;
      height: 64px;
      margin: 0 auto 20px;
      background-color: #23a55a;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 32px;
      color: white;
    }
    h1 { margin: 0 0 10px; font-size: 22px; font-weight: 700; }
    p { margin: 0 0 24px; font-size: 15px; color: #b5bac1; line-height: 1.5; }
    .user-badge {
      display: inline-block;
      background-color: #1e1f22;
      padding: 8px 14px;
      border-radius: 6px;
      font-size: 14px;
      color: #dbdee1;
      margin-bottom: 20px;
    }
    .btn {
      display: inline-block;
      background-color: #5865f2;
      color: white;
      text-decoration: none;
      padding: 12px 24px;
      border-radius: 6px;
      font-weight: 600;
      font-size: 14px;
      cursor: pointer;
      border: none;
    }
    .btn:hover { background-color: #4752c4; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">✓</div>
    <h1>Successfully Verified!</h1>
    <div class="user-badge">Logged in as <strong>{{ username }}</strong></div>
    <p>Your account has been verified. You can safely close this tab and return to Discord.</p>
    <button class="btn" onclick="window.close()">Close Tab</button>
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
    body {
      margin: 0;
      height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background-color: #1e1f22;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #f2f3f5;
    }
    .card {
      background-color: #2b2d31;
      padding: 40px 32px;
      border-radius: 12px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
      text-align: center;
      max-width: 380px;
      width: 90%;
    }
    .icon {
      width: 64px;
      height: 64px;
      margin: 0 auto 20px;
      background-color: #da373c;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 32px;
      color: white;
    }
    h1 { margin: 0 0 10px; font-size: 22px; }
    p { margin: 0; font-size: 15px; color: #b5bac1; line-height: 1.5; }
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

def init_db():
    if not DATABASE_URL:
        return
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
    conn.commit()
    cur.close()
    conn.close()

init_db()

@app.route("/")
def home():
    return "Verification server is online."

@app.route("/callback")
def callback():
    code = request.args.get("code")
    if not code:
        return render_template_string(ERROR_HTML, message="Missing authorization code. Please try clicking the verification link again."), 400

    token_res = requests.post(
        "https://discord.com",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    token_data = token_res.json()

    if "access_token" not in token_data:
        return render_template_string(ERROR_HTML, message="Discord rejected the authorization code. It may have expired."), 400

    access_token = token_data["access_token"]
    refresh_token = token_data["refresh_token"]

    user_res = requests.get(
        "https://discord.com",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    user_data = user_res.json()
    user_id = user_data.get("id")
    username = user_data.get("username", "User")

    if DATABASE_URL and user_id:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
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

    return render_template_string(SUCCESS_HTML, username=username)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
