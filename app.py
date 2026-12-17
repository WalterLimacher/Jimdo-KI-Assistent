import os
import urllib.request
import hmac
from flask import session, redirect

from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]
client = OpenAI()
@app.route("/browser-test")
def browser_test():
    url = os.environ.get("PLAYWRIGHT_MCP_URL")

    if not url:
        return "Browseradresse fehlt.", 500

    return "Playwright-Browseradresse ist konfiguriert."
@app.before_request
def check_password():
    if request.endpoint == "login":
        return None

    if not session.get("authenticated"):
        return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        password = request.form.get("password", "")
        expected = os.environ["APP_PASSWORD"]

        if hmac.compare_digest(password, expected):
            session.clear()
            session["authenticated"] = True
            return redirect("/")

    return """
    <h2>Jimdo-KI-Assistent</h2>
    <p>Bitte Passwort eingeben:</p>
    <form method="post">
        <input type="password" name="password" required>
        <button type="submit">Anmelden</button>
    </form>
    """

HTML = """
<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<title>Jimdo-KI-Assistent</title>
</head>
<body>
<h1>Mein Jimdo-KI-Assistent</h1>
<p>Was möchtest du an deiner Webseite ändern?</p>
<form method="post">
<textarea name="message" rows="5" cols="50"></textarea>
<br><button type="submit">Senden</button>
</form>
{% if answer %}
<h3>Antwort des Assistenten:</h3>
<p>{{ answer }}</p>
{% endif %}
</body>
</html>
"""

@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        message = request.form.get("message", "").strip()

        if not message:
            return render_template_string(HTML, answer="Bitte eine Nachricht eingeben.")

        if len(message) > 2000:
            return render_template_string(HTML, answer="Nachricht ist zu lang.")

        response = client.responses.create(
            model="gpt-4.1-mini",
            instructions=(
                "Du bist ein deutschsprachiger Assistent "
                "für Jimdo Creator. Du gibst Vorschläge, "
                "führst aber noch keine Webseitenänderungen aus."
            ),
            input=message,
            max_output_tokens=500
        )

        return render_template_string(
            HTML,
            answer=response.output_text
        )

    return render_template_string(HTML, answer=None)
