import os
from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI

app = Flask(__name__)
client = OpenAI()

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
