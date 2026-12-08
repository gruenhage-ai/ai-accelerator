"""Prüft, ob ein Rechner für den AI Accelerator von Grünhage AI bereit ist.

Das Script ändert nichts am Rechner. Es legt nur einen temporären Ordner an und löscht ihn
wieder. Am Ende schreibt es pruefbericht.txt und öffnet einen E-Mail-Entwurf an
Grünhage AI. Es braucht nur Python 3, keine weiteren Pakete.

Aufruf: python3 pruefung.py   (Windows: py pruefung.py)
        python3 pruefung.py --ohne-mail   öffnet keinen E-Mail-Entwurf
"""

import os
import platform
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

MAIL_AN = "onboarding@gruenhage.ai"
REPO = "https://github.com/gruenhage-ai/ai-accelerator"
HOME = os.path.expanduser("~")
WINDOWS = sys.platform.startswith("win")
MAC = sys.platform == "darwin"

OK, FEHLT, INFO = "✅", "❌", "ℹ️"

# Abschnitt, Pflicht für den Kurs, Name, URL
ADRESSEN = [
    ("Grünhage AI", True, "gruenhage.ai", "https://gruenhage.ai/robots.txt"),
    ("Grünhage AI", False, "xOS Broker", "https://xos-broker.gruenhage.ai/"),
    ("Pakete und Code", True, "pypi.org", "https://pypi.org/simple/requests/"),
    ("Pakete und Code", True, "files.pythonhosted.org", "https://files.pythonhosted.org/"),
    ("Pakete und Code", True, "github.com", "https://github.com/"),
    ("Pakete und Code", True, "raw.githubusercontent.com",
     "https://raw.githubusercontent.com/gruenhage-ai/ai-accelerator/main/pruefung.py"),
    ("Pakete und Code", False, "objects.githubusercontent.com", "https://objects.githubusercontent.com/"),
    ("Pakete und Code", False, "Playwright (Browser für Automatisierung)", "https://cdn.playwright.dev/"),
    ("Verbindungen (Konnektoren)", False, "Google Anmeldung", "https://accounts.google.com/"),
    ("Verbindungen (Konnektoren)", False, "Google APIs", "https://www.googleapis.com/"),
    ("Verbindungen (Konnektoren)", False, "Microsoft Anmeldung", "https://login.microsoftonline.com/"),
    ("Verbindungen (Konnektoren)", False, "Microsoft Graph", "https://graph.microsoft.com/"),
    ("Verbindungen (Konnektoren)", False, "Slack", "https://slack.com/"),
    ("Verbindungen (Konnektoren)", False, "ClickUp", "https://api.clickup.com/"),
    ("Verbindungen (Konnektoren)", False, "OpenRouter", "https://openrouter.ai/"),
]
if MAC:
    ADRESSEN += [("Pakete und Code", False, "Homebrew", "https://formulae.brew.sh/"),
                 ("Pakete und Code", False, "Homebrew-Pakete (ghcr.io)", "https://ghcr.io/")]
if WINDOWS:
    ADRESSEN += [("Pakete und Code", False, "winget", "https://cdn.winget.microsoft.com/cache/source.msix")]
_REIHENFOLGE = list(dict.fromkeys(a[0] for a in ADRESSEN))
ADRESSEN.sort(key=lambda a: _REIHENFOLGE.index(a[0]))

# Fremde Seiten ohne Bezug zum Kurs: Erreicht der Rechner keine davon, aber gruenhage.ai,
# lässt die Firma nur Adressen auf einer Freigabeliste durch.
OFFENES_NETZ = ["https://example.com/", "https://www.wikipedia.org/", "https://www.bund.de/"]


class Bericht:
    def __init__(self):
        self.zeilen = []

    def add(self, abschnitt, pflicht, status, name, detail=""):
        self.zeilen.append((abschnitt, pflicht, status, name, detail))

    def offen(self):
        return [z for z in self.zeilen if z[1] and z[2] == FEHLT]

    def text(self, nur_auffaelliges=False):
        out, abschnitt_vorher = [], None
        for abschnitt, pflicht, status, name, detail in self.zeilen:
            if nur_auffaelliges and status == OK:
                continue
            if abschnitt != abschnitt_vorher:
                out.append("")
                out.append(abschnitt)
                abschnitt_vorher = abschnitt
            zusatz = "" if pflicht or status == OK else " (später für xOS)"
            out.append("  {} {}{}{}".format(status, name, zusatz, ": " + detail if detail else ""))
        return "\n".join(out)


def anonym(text):
    return text.replace(HOME, "~")


def befehl(args, timeout=60, env=None, cwd=None):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
        return r.returncode, (r.stdout + r.stderr).strip()
    except FileNotFoundError:
        return None, "nicht installiert"
    except subprocess.TimeoutExpired:
        return None, "Zeitüberschreitung nach {} Sekunden".format(timeout)


def erreichbar(url):
    """Gibt (erreichbar, detail, inhalt) zurück. Jede HTTP-Antwort, auch 401 oder 404, zählt als erreichbar."""
    req = urllib.request.Request(url, headers={"User-Agent": "ai-accelerator-pruefung"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return True, "Antwort {}".format(r.status), r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return True, "Antwort {}".format(e.code), ""
    except urllib.error.URLError as e:
        grund = e.reason
        if isinstance(grund, ssl.SSLError):
            return False, "verschlüsselte Verbindung abgefangen ({})".format(grund.__class__.__name__), ""
        if isinstance(grund, socket.gaierror):
            return False, "Adresse nicht auflösbar", ""
        if isinstance(grund, (socket.timeout, TimeoutError)):
            return False, "keine Antwort (Zeitüberschreitung)", ""
        return False, str(grund)[:120], ""
    except (socket.timeout, TimeoutError):
        return False, "keine Antwort (Zeitüberschreitung)", ""
    except Exception as e:
        return False, "{}: {}".format(e.__class__.__name__, str(e)[:100]), ""


def pruefe_system(b):
    if MAC:
        name = "macOS " + platform.mac_ver()[0]
    elif WINDOWS:
        name = "Windows " + platform.release() + " (" + platform.version() + ")"
    else:
        name = platform.system() + " " + platform.release()
    b.add("System", True, INFO, "Betriebssystem", "{}, {}".format(name, platform.machine()))

    frei = shutil.disk_usage(HOME).free / 1e9
    b.add("System", False, OK if frei >= 5 else FEHLT, "Freier Speicher", "{:.0f} GB".format(frei))

    try:
        fd, pfad = tempfile.mkstemp(dir=HOME, prefix=".ai-accelerator-test-")
        os.close(fd)
        os.remove(pfad)
        b.add("System", True, OK, "Schreibrechte im eigenen Benutzerordner")
    except OSError as e:
        b.add("System", True, FEHLT, "Schreibrechte im eigenen Benutzerordner", str(e)[:120])

    if MAC:
        rc, out = befehl(["id", "-Gn"])
        admin = rc == 0 and "admin" in out.split()
        b.add("System", False, OK if admin else FEHLT, "Adminrechte", "ja" if admin else "nein")
    elif WINDOWS:
        rc, out = befehl(["whoami", "/groups"])
        admin = rc == 0 and "S-1-5-32-544" in out
        b.add("System", False, OK if admin else FEHLT, "Adminrechte", "ja" if admin else "nein")

    proxy = urllib.request.getproxies()
    if proxy:
        b.add("System", True, INFO, "Proxy eingestellt", ", ".join(sorted(proxy)))


def pruefe_python(b):
    v = sys.version_info
    text = "{}.{}.{} ({})".format(v[0], v[1], v[2], anonym(sys.executable))
    b.add("Python", True, OK if v >= (3, 10) else FEHLT, "Python 3.10 oder neuer", text)
    if v < (3, 13):
        b.add("Python", False, INFO, "Python 3.13", "nicht vorhanden, xOS installiert es bei Bedarf selbst")

    tmp = tempfile.mkdtemp(prefix="ai-accelerator-pruefung-")
    try:
        venv = os.path.join(tmp, "venv")
        rc, out = befehl([sys.executable, "-m", "venv", venv], timeout=120)
        if rc != 0:
            b.add("Python", True, FEHLT, "Virtuelle Umgebung anlegen", anonym(out.splitlines()[-1] if out else "Fehler"))
            return
        py = os.path.join(venv, "Scripts" if WINDOWS else "bin", "python")
        rc, out = befehl([py, "-m", "pip", "install", "--disable-pip-version-check", "-q", "requests"], timeout=180)
        if rc != 0:
            letzte = [z for z in out.splitlines() if z.strip()][-2:]
            b.add("Python", True, FEHLT, "Paket mit pip installieren", anonym(" | ".join(letzte))[:300])
            return
        rc, out = befehl([py, "-c", "import requests; print(requests.__version__)"])
        b.add("Python", True, OK if rc == 0 else FEHLT, "Paket mit pip installieren", "requests " + out if rc == 0 else out[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def pruefe_git(b):
    rc, out = befehl(["git", "--version"])
    b.add("Git", True, OK if rc == 0 else FEHLT, "Git", out if rc == 0 else out[:120])
    if rc != 0:
        return

    ordner = os.path.dirname(os.path.abspath(__file__))
    rc, out = befehl(["git", "remote", "get-url", "origin"], cwd=ordner)
    geklont = rc == 0 and "ai-accelerator" in out
    b.add("Git", True, OK if geklont else FEHLT, "Repo von GitHub klonen",
          "" if geklont else "das Script liegt nicht in einem geklonten Repo")
    if not geklont:
        return

    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    rc, out = befehl(["git", "push", "--dry-run", "origin", "HEAD:refs/heads/pruefung"], timeout=40, env=env, cwd=ordner)
    if rc == 0:
        b.add("Git", False, OK, "Zum Repo hochladen (push)", "möglich")
    else:
        klein = out.lower()
        if any(s in klein for s in ("could not read username", "authentication", "permission", "403", "denied")):
            b.add("Git", False, INFO, "Zum Repo hochladen (push)", "noch keine Schreibrechte, richtet Grünhage AI im Kurs ein")
        else:
            b.add("Git", False, FEHLT, "Zum Repo hochladen (push)", anonym(out.splitlines()[-1] if out else "Fehler")[:200])

    rc, out = befehl(["gh", "--version"])
    b.add("Git", False, OK if rc == 0 else INFO, "GitHub-Programm gh",
          out.splitlines()[0] if rc == 0 else "nicht installiert, xOS installiert es bei Bedarf selbst")

    if MAC:
        rc, _ = befehl(["brew", "--version"])
        b.add("Git", False, OK if rc == 0 else INFO, "Homebrew", "vorhanden" if rc == 0 else "nicht installiert")
    if WINDOWS:
        rc, out = befehl(["winget", "--version"])
        b.add("Git", False, OK if rc == 0 else FEHLT, "winget", out if rc == 0 else "nicht verfügbar")


def pruefe_netz(b):
    gruenhage_ok = False
    for abschnitt, pflicht, name, url in ADRESSEN:
        ok, detail, inhalt = erreichbar(url)
        if name == "gruenhage.ai":
            ok = ok and "User-agent" in inhalt
            gruenhage_ok = ok
            if not ok and detail.startswith("Antwort"):
                detail = "Inhalt verändert, vermutlich durch einen Filter der Firma"
        b.add("Internet: " + abschnitt, pflicht, OK if ok else FEHLT, name, "" if ok else detail)

    fremde = [erreichbar(u)[0] for u in OFFENES_NETZ]
    if all(fremde):
        art = "offen: auch Seiten ohne Bezug zum Kurs sind erreichbar"
    elif not any(fremde) and gruenhage_ok:
        art = "Freigabeliste: nur ausgewählte Adressen sind erreichbar"
    else:
        art = "gemischt: {} von {} Testseiten erreichbar".format(sum(fremde), len(fremde))
    b.add("Internet: Zugang", True, INFO, "Art des Zugangs", art)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("Prüfe den Rechner für den AI Accelerator. Das dauert etwa eine Minute ...\n", flush=True)

    b = Bericht()
    pruefe_system(b)
    pruefe_python(b)
    pruefe_git(b)
    pruefe_netz(b)

    offen = b.offen()
    if offen:
        fazit = "ERGEBNIS: {} Punkt(e) für den AI Accelerator offen. Grünhage AI wertet den Bericht aus und meldet sich.".format(len(offen))
    else:
        fazit = "ERGEBNIS: Alles bereit für den AI Accelerator."

    voll = "Prüfbericht AI Accelerator\n" + b.text() + "\n\n" + fazit + "\n"
    ordner = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(ordner, "pruefbericht.txt"), "w", encoding="utf-8") as f:
        f.write(voll)
    print(voll)

    if "--ohne-mail" in sys.argv:
        return
    kurz = (fazit + "\n\nAuffällige Punkte:" + (b.text(nur_auffaelliges=True) or "\n  keine")
            + "\n\nDer vollständige Bericht liegt in pruefbericht.txt.\n")
    mailto = "mailto:{}?subject={}&body={}".format(
        MAIL_AN, urllib.parse.quote("Prüfbericht AI Accelerator"), urllib.parse.quote(kurz))
    if webbrowser.open(mailto):
        print("Ein E-Mail-Entwurf an {} ist geöffnet. Bitte abschicken.".format(MAIL_AN))
    else:
        print("Bitte schick den Bericht oben an {}.".format(MAIL_AN))


if __name__ == "__main__":
    main()
