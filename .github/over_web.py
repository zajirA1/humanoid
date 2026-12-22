"""Po nasazení porovná přihlášenou aplikaci a soukromé tiskové soubory s vydáním."""
import hashlib
import http.cookiejar
from html.parser import HTMLParser
import json
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import build_opener, HTTPCookieProcessor, Request
from zipfile import ZipFile
from io import BytesIO


class Formular(HTMLParser):
    csrf = None
    action = None

    def handle_starttag(self, tag, atts):
        data = dict(atts)
        if tag == "form" and data.get("method") == "post":
            self.action = data.get("action")
        if tag == "input" and data.get("name") == "csrf":
            self.csrf = data.get("value")


def over_karty(url, manifest, cookies=()):
    from playwright.sync_api import expect, sync_playwright

    parts = {p["id"]: p for p in manifest["parts"] if p["printable"]}
    if len(parts) != 54:
        raise ValueError("Katalog R16 nemá 54 tiskových dílů.")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=shutil.which("google-chrome"))
        context = browser.new_context()
        context.add_cookies([{"name": c.name, "value": c.value, "url": url,
                              "secure": True, "httpOnly": True} for c in cookies])
        page = context.new_page()
        page.goto(url)
        page.locator("#r16PartCatalog").click()
        page.locator("#r16PartFilter").select_option("print")
        choices = page.locator("#r16PartList")
        expect(choices.locator("option")).to_have_count(len(parts))
        for ident, part in parts.items():
            choices.select_option(ident)
            expect(page.locator("#r16PartTitle")).to_have_text(part["name"])
            facts = page.locator("#r16PartFacts")
            for label, value in [
                ("Příprava tiskových drah", "Prošlo · Bambu Studio"),
                ("Spotřeba filamentu", format(part["slice"]["gramy"], ".2f").replace(".", ",") + " g"),
            ]:
                field = facts.get_by_text(label, exact=True).locator("xpath=following-sibling::dd")
                expect(field).to_be_visible()
                expect(field).to_have_text(value)
            kobra = part["kobra"]
            link = page.get_by_role("link", name="Stáhnout G-code · Kobra S1 Max · 0,4 mm · " + kobra["material"], exact=True)
            expect(link).to_be_visible()
            filename = Path(kobra["file"]).name
            expect(link).to_have_attribute("download", filename)
            target = urljoin(page.url, link.get_attribute("href"))
            if urlsplit(target).netloc != urlsplit(url).netloc:
                raise ValueError(f"Odkaz mimo web u {ident}.")
            response = context.request.get(target, timeout=120000, max_redirects=0)
            if not response.ok:
                raise ValueError(f"Stažení {ident} skončilo HTTP {response.status}.")
            if cookies and response.headers.get("content-disposition") != f'attachment; filename="{filename}"':
                raise ValueError(f"Server neposlal soubor {filename} jako přílohu.")
            digest = hashlib.sha256(response.body()).hexdigest()
            response.dispose()
            if digest != kobra["sha256"] or digest != manifest["file_checksums"][kobra["file"]]:
                raise ValueError(f"Stažený G-code neodpovídá dílu {ident}.")
            print(ident, kobra["material"], kobra["gramy"], "g · G-code stažen z karty a ověřen", flush=True)
        browser.close()
    print(f"Ověřeno všech {len(parts)} zobrazených karet na {url}", flush=True)


def mistni_kontrola():
    base = Path("web/app")
    manifest = json.loads((base/"tisk/R16/catalog.json").read_bytes())
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=base)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            over_karty(f"http://127.0.0.1:{server.server_port}/emil-h22.html", manifest)
        finally:
            server.shutdown()


def main():
    url = os.environ["URL"].rstrip("/") + "/"
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname != "robot.caribhaus.com":
        raise ValueError("Živou kontrolu lze provést jen na HTTPS doméně humanoida.")
    cookies = http.cookiejar.CookieJar()
    client = build_opener(HTTPCookieProcessor(cookies))
    def get(path, form=None):
        request = Request(url+path, data=urlencode(form).encode() if form else None)
        with client.open(request, timeout=45) as response:
            if response.status != 200 or urlsplit(response.url).netloc != urlsplit(url).netloc:
                raise ValueError("Neočekávaná odpověď webu.")
            return response.read()

    def endpoint(name, katalog="tisk-r16"):
        return "index.php?" + urlencode({"data": katalog, "file": name})

    def denied(name, code, katalog="tisk-r16"):
        try:
            get(endpoint(name, katalog))
        except HTTPError as err:
            if err.code == code:
                return
            raise
        raise ValueError(f"Neočekávané zpřístupnění souboru {name}")

    base = Path("web/app")
    denied("Klouby-R21.html", 403, "r21")
    denied("Klouby-R23.html", 403, "r23")
    denied("Klouby-R22.html", 403, "r22")
    for path in ["app/h22-r23.html", "app/r23/Klouby-R23.html", "app/h22-r22.html", "app/r22/Klouby-R22.html", "app/h22-r21.html", "app/r21/Klouby-R21.html"]:
        try:
            get(path)
        except HTTPError as chyba:
            if chyba.code != 403:
                raise
        else:
            raise ValueError(f"Nechráněný soubor {path}")
    luna = Formular()
    stranka = get("?model=luna").decode()
    luna.feed(stranka)
    if not luna.csrf or luna.action != "./?model=luna" or "LunaModel" in stranka:
        raise ValueError("Chyba ochrany nebo cílové záložky Luny.")
    try:
        get("app/luna.html")
    except HTTPError as chyba:
        if chyba.code != 403:
            raise
    else:
        raise ValueError("Nechráněný přístup k simulátoru Luny.")
    form = Formular()
    form.feed(get("?model=emil").decode())
    if not form.csrf or form.action != "./?model=emil":
        raise ValueError("Přihlášení do Emila nezachovalo cílovou záložku.")
    denied("catalog.json", 403)
    denied("miska.stl", 403, "tisk-emil")
    denied("ram-08-l-etapa3.stl", 403, "tisk-pevnost")
    emil = get(form.action, {"csrf": form.csrf, "heslo": os.environ["ROBOT_HESLO"]})
    css = b'<link rel="stylesheet" href="./modely.css">'
    if get("modely.css") != Path("web/modely.css").read_bytes():
        raise ValueError("Styly záložek neodpovídají vydání.")
    for model, odpoved in [("emil-eta", emil), ("emil-h22", get("")), ("luna", get("?model=luna")), ("h22-r21", get("?model=r21")), ("h22-r22", get("?model=r22")), ("h22-r23", get("?model=r23"))]:
        aktivni = ' aria-current="page"'
        prvni = aktivni if model == "emil-h22" else ""
        druhy = aktivni if model == "emil-eta" else ""
        treti = aktivni if model == "luna" else ""
        revize = aktivni if model == "h22-r21" else ""
        nova = aktivni if model == "h22-r22" else ""
        r23 = aktivni if model == "h22-r23" else ""
        nav = (f'<nav id="robot-modely" aria-label="Model robota"><a href="./"{prvni}>Humanoid H22</a>'
               f'<a href="./?model=r23"{r23}>H22 · R23</a>'
               f'<a href="./?model=r22"{nova}>H22 · R22</a>'
               f'<a href="./?model=r21"{revize}>H22 · R21</a>'
               f'<a href="./?model=emil"{druhy}>Emil na vysavači</a>'
               f'<a href="./?model=luna"{treti}>Luna</a></nav>').encode()
        zdroj = (base / f"{model}.html").read_bytes().replace(b"</head>", css + b"</head>", 1)
        zdroj = re.sub(br"<body\b[^>]*>", lambda match: match.group() + nav, zdroj, count=1, flags=re.I)
        bez_relace = re.sub(br'<meta name="robot-(?:csrf|api)" content="[^"]*">', b'', odpoved)
        if zdroj != bez_relace:
            raise ValueError(f"Model {model} nebo jeho přepínač neodpovídá vydání.")
    for rev in ("r21", "r22", "r23"):
        denied("../emil-h22.html", 404, rev)
        denied("platne.txt", 404, rev)
        platne = (base / rev / "platne.txt").read_text(encoding="utf-8").splitlines()
        for nazev in platne:
            if get(endpoint(nazev, rev)) != (base / rev / nazev).read_bytes():
                raise ValueError(f"Soubor {rev} {nazev} se liší od vydání")
        print(f"Ověřeno H22 {rev}, {len(platne)} příloh včetně tiskových balíčků.", flush=True)
    tisk = base / "tisk/emil"
    soubory = {cesta.name for cesta in tisk.iterdir() if cesta.suffix in {".stl", ".3mf", ".zip"}}
    dily = ["miska", "koule", "sablona", "talir", "stojan", "pojistka-tabletu", "prichytka-ramene", "stereo-lista"]
    vydani = {f"{dil}.{typ}" for dil in dily for typ in ("stl", "3mf")} | {"stereo-kalibrace.zip"}
    if soubory != vydani:
        raise ValueError("Ve vydání chybí tiskové modely Emila.")
    for nazev in sorted(soubory):
        with client.open(url + endpoint(nazev, "tisk-emil"), timeout=45) as odpoved:
            mime = "application/zip" if nazev.endswith(".zip") else "model/" + Path(nazev).suffix[1:]
            if (odpoved.headers.get_content_type() != mime
                    or odpoved.headers.get_filename() != nazev
                    or odpoved.read() != (tisk / nazev).read_bytes()):
                raise ValueError(f"Stažený tiskový model {nazev} neodpovídá vydání.")
    denied("neznamy.stl", 404, "tisk-emil")
    pev = base / "tisk/pevnost"
    if pev.is_dir():
        for cesta in sorted(pev.glob("*.stl")) + sorted(pev.glob("*.3mf")):   # STL rámů a projekty 3MF pro slicer
            with client.open(url + endpoint(cesta.name, "tisk-pevnost"), timeout=45) as odpoved:
                if (odpoved.headers.get_content_type() != "model/" + cesta.suffix[1:] or odpoved.headers.get_filename() != cesta.name
                        or odpoved.read() != cesta.read_bytes()):
                    raise ValueError(f"Stažený zesílený rám {cesta.name} neodpovídá vydání.")
        denied("ram-99-l-etapa3.stl", 404, "tisk-pevnost")
        denied("../tajne.php", 404, "tisk-pevnost")
        if (pev / "platne.txt").is_file() and not (pev / "ram-08-l-etapa4.stl").exists():
            denied("ram-08-l-etapa4.stl", 404, "tisk-pevnost")   # starší rám na serveru zůstal (nasazení nemaže), index.php ho podle platne.txt nevydá
        if (pev / "platne.txt").is_file() and not (pev / "ram-05-l-etapa5.stl").exists():
            denied("ram-05-l-etapa5.stl", 404, "tisk-pevnost")   # bérec etapy 5 nahradil v etapě 7 dorostlý rám
        if (pev / "platne.txt").is_file() and not (pev / "ram-09-l-etapa6.stl").exists():
            denied("ram-09-l-etapa6.stl", 404, "tisk-pevnost")   # boční rameno etapy 6 nahradil v etapě 7 (část 3) dorostlý rám
    if get("index.php?data=kondo") != (base/"kondo-data.json").read_bytes():
        raise ValueError("Podklady Kondo na webu neodpovídají vydání.")
    catalog_path = base/"tisk/R16/catalog.json"
    if catalog_path.is_file():
        raw = get(endpoint("catalog.json"))
        if raw != catalog_path.read_bytes():
            raise ValueError("Server vrátil rozdílný tiskový katalog.")
        manifest = json.loads(raw)
        over_karty(url, manifest, cookies)
        for name, wanted in manifest["file_checksums"].items():
            if name.endswith(".gcode"):
                continue  # Obsah souboru už ověřilo stažení přímo z karty v prohlížeči.
            payload = get(endpoint(name))
            if hashlib.sha256(payload).hexdigest() != wanted:
                raise ValueError(f"Nesouhlasí SHA-256 souboru {name}")
            if name.endswith(".3mf"):
                with ZipFile(BytesIO(payload)) as archive:
                    if "3D/3dmodel.model" not in archive.namelist():
                        raise ValueError(f"Chybí obsah modelu {name}")
        denied("neplatny-soubor.json",404)
        print(f"Přihlášená aplikace, data Kondo a {len(manifest['file_checksums'])} souborů prošly živou kontrolou.")
    else:
        print("Přihlášená aplikace a data Kondo prošly živou kontrolou.")

if __name__ == "__main__":
    if sys.argv[1:] == ["--mistni"]:
        mistni_kontrola()
    else:
        main()
