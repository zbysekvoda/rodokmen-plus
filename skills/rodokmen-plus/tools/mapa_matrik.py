#!/usr/bin/env python3
"""Mapa matrik – kde v knize začíná rok nebo ves, dřív než otevřeš první snímek (https://github.com/ondrnovy/mapa-matrik).

Komunitní mapa naskenovaných matrik: orientační body „snímek → rok, ves, strana, rejstřík“ bez jmen a osobních údajů,
s odkazem na originál u archivu. Jen čte veřejná statická data (GitHub Pages), archiv nezatěžuje, účet není potřeba.
Pokrývá SOA Plzeň, SOA Praha, SOA Zámrsk, SOA Třeboň, SOA Litoměřice, ZA Opava, MZA Brno, AHMP a přibývá.

Použití:
  mapa_matrik.py obec <obec> [rok] [N|O|Z]   -> knihy, které obec pokrývají; s rokem odhad snímku z bodů mapy
  mapa_matrik.py svazek <adresa svazku>      -> mapa knihy: uspořádání, rejstřík, orientační body
  mapa_matrik.py rok <adresa svazku> <rok> [N|O|Z] [obec]  -> snímek (rozsah), kde rok v knize začíná

Odhad mezi dvěma body je lineární – vždy ho ověř na snímku. Body bez „ověřeno“ zapsal zatím jen jeden přispěvatel.
Odpovědi se ukládají na den do ~/.cache/mapa_matrik/. Jiná adresa mapy: proměnná MAPA_MATRIK_URL.
"""
import json
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")

WEB = os.environ.get("MAPA_MATRIK_URL", "https://ondrnovy.github.io/mapa-matrik/v1").rstrip("/")
CACHE = pathlib.Path.home() / ".cache" / "mapa_matrik"
UUID = r"[0-9a-fA-F]{8}-?(?:[0-9a-fA-F]{4}-?){3}[0-9a-fA-F]{12}"
# adresa svazku u archivu -> (archiv v mapě, id knihy v mapě)
VZORY = [
    ("soa-plzen", r"portafontium\.eu/(?:register/[a-z-]+|iipimage/\d+)/([a-z0-9-]+?)(?:_\d+)?(?:[/?#]|$)"),
    ("soa-praha", r"ebadatelna\.soapraha\.cz/(?:d/|pages/MatrikaPage/matrikaId/)(\d+)"),
    ("soa-zamrsk", rf"aron\.vychodoceskearchivy\.cz/apu/({UUID})"),
    ("soa-trebon", r"digi\.ceskearchivy\.cz/(?:DA\?.*?\bid=)?(\d+)"),
    ("soa-litomerice", rf"digi\.soalitomerice\.cz/.*?(?:xid=|permalink/)({UUID})"),
    ("za-opava", r"digi\.archives\.cz/.*?(?:xid=|permalink/)([0-9a-fA-F:-]{20,})"),
    ("mza-brno", r"mza\.cz/actapublica/matrika/detail/(\d+)"),
    ("ahmp", r"ahmp\.cz/.*?(?:xid=|permalink/)([0-9a-fA-F]{32})"),
]


def norm(text):
    s = (text or "").lower().replace("ß", "ss").replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")


def get(path):
    """JSON z mapy (None, když tam není); mezipaměť na den."""
    cached = CACHE / path
    if cached.exists() and time.time() - cached.stat().st_mtime < 86400:
        return json.loads(cached.read_text(encoding="utf-8"))
    req = urllib.request.Request(f"{WEB}/{urllib.parse.quote(path)}", headers={"User-Agent": "mapa_matrik.py"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(body, encoding="utf-8")
    return json.loads(body)


def kniha_z_url(url):
    """(archiv, id knihy v mapě) z adresy svazku, None u archivu, který mapa nezná."""
    for archiv, vzor in VZORY:
        m = re.search(vzor, url or "")
        if m:
            kniha = m.group(1)
            if archiv == "ahmp":
                kniha = kniha.upper()
            elif re.fullmatch(UUID, kniha) and archiv != "za-opava":
                h = kniha.replace("-", "").lower()
                kniha = f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"
            return archiv, kniha
    return None


def svazek_z_url(url):
    k = kniha_z_url(url)
    return get(f"svazky/{k[0]}/{k[1].replace(':', '_')}.json") if k else None


def roky(text):
    r = [int(x) for x in re.findall(r"\d{4}", text or "")]
    return (min(r), max(r)) if r else None


def body_pro(vol, druh=None, obec=None):
    pts = [p for p in vol.get("points") or [] if p.get("year") and (not druh or p.get("type") == druh)]
    if obec and str(vol.get("order", "")).startswith("by_village"):
        mistni = [p for p in pts if norm(p.get("place")) == norm(obec)]
        if mistni:
            return mistni
    return pts


def odhad(pts, rok):
    """(od, do, jak) – snímek, kde je rok, z orientačních bodů; None, když body rok neobklopují."""
    presne = [p for p in pts if p["year"] <= rok <= p.get("year_to", p["year"])]
    if presne:
        return min(p["scan"] for p in presne), max(p["scan"] for p in presne), "přímo z bodu mapy"
    pred = [p for p in pts if p["year"] <= rok]
    po = [p for p in pts if p.get("year_to", p["year"]) >= rok]
    if pred and po:
        a = max(pred, key=lambda p: (p["year"], p["scan"]))
        b = min(po, key=lambda p: (p["year"], p["scan"]))
        if b["year"] != a["year"]:
            s = round(a["scan"] + (rok - a["year"]) * (b["scan"] - a["scan"]) / (b["year"] - a["year"]))
            return s, s, f"odhad mezi sn. {a['scan']} ({a['year']}) a {b['scan']} ({b['year']}), ověř na snímku"
    return None


def popis_bodu(p):
    casti = [p.get("type"), str(p.get("year", "")) + (f"–{p['year_to']}" if p.get("year_to") else ""), p.get("months"),
             p.get("page") and ("str. " if str(p["page"])[:1].isdigit() else "") + str(p["page"]),p.get("place"), p.get("letters") and f"písmena {p['letters']}",
             p.get("house") and f"č. p. {p['house']}", p.get("topic"), p.get("note"), p.get("verified") and "ověřeno"]
    return f"sn. {p['scan']}: " + ", ".join(c for c in casti if c)


def cmd_obec(a):
    obec, rok = a[0], int(a[1]) if len(a) > 1 else None
    druh = a[2] if len(a) > 2 else None
    refs = get(f"obce/{slug(obec)}.json") or []
    if not refs:
        return print(f"Mapa matrik obec „{obec}“ zatím nezná – najdi knihu obvyklou cestou.")
    for r in refs:
        if rok and druh and not any(k.lstrip("i") == druh and (y := roky(s)) and y[0] <= rok <= y[1]
                                    for k, s in (r.get("records") or {}).items()):
            continue
        misto = r.get("place") or {}
        line = f"{r['signature']} ({r['archive']}, {', '.join(f'{k} {v}' for k, v in (r.get('records') or {}).items())})" \
               f" – {misto.get('name', obec)}, okres {misto.get('okres', '?')}, bodů {r.get('points', 0)}"
        if rok and r.get("points"):
            vol = get(r["path"]) or {}
            o = odhad(body_pro(vol, druh, obec), rok)
            line += f"\n    {vol.get('url', '')}" + (f"\n    → rok {rok}: sn. {o[0]}" + (f"–{o[1]}" if o[1] != o[0] else "")
                                                     + f" ({o[2]})" if o else "")
        print(line)


def cmd_svazek(a):
    vol = svazek_z_url(a[0])
    if not vol:
        return print("Kniha v Mapě matrik zatím není (nebo archiv mapa nezná).")
    print(f"{vol['signature']} – {vol.get('url')}")
    for k in ("order", "scans", "index", "sections", "notes"):
        if vol.get(k):
            print(f"  {k}: {json.dumps(vol[k], ensure_ascii=False)}")
    for p in vol.get("points") or []:
        print("  " + popis_bodu(p))


def cmd_rok(a):
    vol = svazek_z_url(a[0])
    if not vol:
        return print("Kniha v Mapě matrik zatím není (nebo archiv mapa nezná).")
    rok, druh, obec = int(a[1]), a[2] if len(a) > 2 else None, a[3] if len(a) > 3 else None
    o = odhad(body_pro(vol, druh, obec), rok)
    if not o:
        return print(f"{vol['signature']}: mapa rok {rok} neobklopuje body ({len(vol.get('points') or [])} bodů) – "
                     f"použij mapa_matrik.py svazek a listuj od nejbližšího bodu.")
    print(f"{vol['signature']} rok {rok}: sn. {o[0]}" + (f"–{o[1]}" if o[1] != o[0] else "") + f" ({o[2]})")


def main(a):
    cmds = {"obec": (cmd_obec, 1), "svazek": (cmd_svazek, 1), "rok": (cmd_rok, 2)}
    if not a or a[0] not in cmds or len(a) - 1 < cmds[a[0]][1]:
        sys.exit(__doc__)
    try:
        cmds[a[0]][0](a[1:])
    except (urllib.error.URLError, OSError, ValueError) as e:
        sys.exit(f"Mapa matrik je teď nedostupná ({e}) – pokračuj bez ní.")


if __name__ == "__main__":
    main(sys.argv[1:])
