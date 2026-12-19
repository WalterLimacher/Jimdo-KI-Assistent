import os
from urllib.parse import urlsplit
import ipaddress
import socket
from urllib.parse import urljoin
import asyncio
import urllib.request
import hmac
from flask import session, redirect

from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI

ERLAUBTE_WEBSEITEN = {
    "https://example.com",
    "https://www.iana.org/domains/reserved",
}

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]
client = OpenAI()
@app.route("/mcp-info")
def mcp_info():
    import inspect
    from importlib.metadata import version
    from mcp.client.streamable_http import streamable_http_client

    return jsonify({
        "mcp_version": version("mcp"),
        "supported_parameters": str(
            inspect.signature(streamable_http_client)
        )
    })
@app.route("/browser-open-test")
def browser_open_test():
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = os.environ.get("PLAYWRIGHT_MCP_URL", "").strip()
    token = os.environ.get("PLAYWRIGHT_TOKEN", "").strip()

    if not url or not token:
        return "Browserkonfiguration fehlt.", 500

    async def check():
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx2.Timeout(30.0, read=60.0)
        ) as http_client:

            async with streamable_http_client(
                url,
                http_client=http_client
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    result = await session.call_tool(
                        "browser_navigate",
                        arguments={"url": "https://example.com"}
                    )

                    if result.is_error:
                        raise RuntimeError(
                            "Browsernavigation fehlgeschlagen"
                        )

                    snapshot = await session.call_tool(
                        "browser_snapshot",
                        arguments={}
                    )

                    if snapshot.is_error:
                        raise RuntimeError(
                            "Webseiteninhalt konnte nicht gelesen werden"
                        )

                    texte = [
                        item.text
                        for item in snapshot.content
                        if item.type == "text"
                    ]

                    return "\n".join(texte)[:5000]

    try:
        message = asyncio.run(
            asyncio.wait_for(check(), timeout=45)
        )
        return jsonify({"status": message})

    except Exception:
        app.logger.exception("Browseraufruf fehlgeschlagen")
        return (
            "Browseraufruf fehlgeschlagen. Railway-Protokoll prüfen.",
            502
        )    

def analysiere_webseite(website):
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    if not pruefe_webadresse(website):
        raise ValueError("Ungültige Webseitenadresse")

    url = os.environ.get("PLAYWRIGHT_MCP_URL", "").strip()
    token = os.environ.get("PLAYWRIGHT_TOKEN", "").strip()

    if not url or not token:
        raise RuntimeError("Browserkonfiguration fehlt")

    async def lesen():
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx2.Timeout(30.0, read=60.0)
        ) as http_client:

            async with streamable_http_client(
                url,
                http_client=http_client
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()

                    result = await session.call_tool(
                        "browser_navigate",
                        arguments={"url": "https://example.com"}
                    )

                    if result.is_error:
                        raise RuntimeError("Browsernavigation fehlgeschlagen")

                    snapshot = await session.call_tool(
                        "browser_snapshot",
                        arguments={}
                    )

                    if snapshot.is_error:
                        raise RuntimeError("Webseiteninhalt konnte nicht gelesen werden")

                    texte = [
                        item.text
                        for item in snapshot.content
                        if item.type == "text"
                    ]

                    return "\n".join(texte)[:5000]

    return asyncio.run(
        asyncio.wait_for(lesen(), timeout=45)
    )


@app.route("/webseiten-auswahl-test")
def webseiten_auswahl_test():
    return jsonify({
        "status": "Testwebseiten freigegeben",
        "webseiten": sorted(ERLAUBTE_WEBSEITEN)
    })


@app.route("/browser-test")
def browser_test():
    from urllib.parse import urlsplit, urlunsplit
    from urllib.error import HTTPError, URLError

    mcp_url = os.environ.get("PLAYWRIGHT_MCP_URL")

    if not mcp_url:
        return "Browseradresse fehlt.", 500

    parts = urlsplit(mcp_url)
    health_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        "/health",
        "",
        ""
    ))

    try:
        with urllib.request.urlopen(
            health_url, timeout=10
        ) as response:
            if response.status == 200:
                return "Browserdienst ist erreichbar."

            return "Browserdienst antwortet: " + str(
                response.status
            )

    except HTTPError as error:
        return "Browserdienst antwortet mit HTTP " + str(
            error.code
        )

    except URLError:
        return "Browserdienst nicht erreichbar.", 502

    except Exception:
        return "Verbindungstest fehlgeschlagen.", 502

@app.route("/mcp-test")
def mcp_test():
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    url = os.environ.get("PLAYWRIGHT_MCP_URL", "").strip()
    token = os.environ.get("PLAYWRIGHT_TOKEN", "").strip()

    if not url or not token:
        return "MCP-Konfiguration fehlt.", 500

    async def check():
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx2.Timeout(30.0, read=60.0)
        ) as http_client:

            async with streamable_http_client(
                url,
                http_client=http_client
            ) as (read, write):

                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.list_tools()
                    return [tool.name for tool in result.tools]

    try:
        tools = asyncio.run(
            asyncio.wait_for(check(), timeout=20)
        )

        return jsonify({
            "status": "MCP verbunden",
            "tools": tools
        })

    except Exception:
        app.logger.exception("MCP-Verbindung fehlgeschlagen")
        return "MCP-Verbindung fehlgeschlagen.", 502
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

<form method="post">
<h2>Webseite auswählen</h2>

<label for="website">Webseitenadresse:</label>
<br>
<input
    type="url"
    id="website"
    name="website"
    placeholder="https://www.meine-webseite.ch"
    style="width:400px;max-width:90%;padding:10px;"
>
<br><br>
<p>Was möchtest du an deiner Webseite ändern?</p>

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

def pruefe_webadresse(website):
    if website not in ERLAUBTE_WEBSEITEN:
        return False

    try:
        parsed = urlsplit(website)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        if parsed.username or parsed.password:
            return False

        hostname = parsed.hostname

        if hostname.lower() == "localhost":
            return False

        if hostname.lower().endswith((".local", ".internal")):
            return False

        try:
            ip = ipaddress.ip_address(hostname)
            if not ip.is_global:
                return False
        except ValueError:
            pass

        return True

    except ValueError:
        return False


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        website = request.form.get("website", "").strip()

        if website and not pruefe_webadresse(website):
            return render_template_string(
                HTML,
                answer="Bitte eine gültige öffentliche Webseitenadresse eingeben."
            )

        if not message:
            return render_template_string(
                HTML,
                answer="Bitte eine Nachricht eingeben."
            )

        if len(message) > 2000:
            return render_template_string(
                HTML,
                answer="Nachricht ist zu lang."
            )

        webseiteninhalt = ""

        if website:
            try:
                webseiteninhalt = analysiere_webseite(website)
            except Exception:
                app.logger.exception("Webseitenanalyse fehlgeschlagen")
                return render_template_string(
                    HTML,
                    answer="Die Testseite konnte nicht analysiert werden."
                )
        response = client.responses.create(
            model="gpt-4.1-mini",
            instructions=(
                "Du bist ein deutschsprachiger Assistent für Webseitenanalysen. "
                "Verwende den tatsächlich ausgelesenen Webseiteninhalt. "
                "Unterscheide zwischen Seitentitel und sichtbaren Überschriften. "
                "Wenn keine Überschrift erkennbar ist, nenne den Seitentitel "
                "und erkläre den Unterschied. "
                "Erfinde keine Webseiteninhalte. "
                "Du darfst noch keine Webseitenänderungen ausführen."
                             
            ),
           input=f"Webseitenadresse: {website}\n\nAusgelesener Inhalt der Testseite:\n{webseiteninhalt}\n\nAnfrage des Benutzers: {message}",
                        max_output_tokens=500
        )

        return render_template_string(
            HTML,
            answer=response.output_text
        )

    return render_template_string(HTML, answer=None)
