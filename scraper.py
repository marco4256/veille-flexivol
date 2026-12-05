import os, re, time, requests
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright

WEBHOOK_URL = os.environ["SHEET_WEBHOOK_URL"]
TOKEN = os.environ["SHEET_TOKEN"]

data = requests.get(f"{WEBHOOK_URL}?token={TOKEN}", timeout=30).json()
departs = data.get("departs", [])
destinations = data.get("destinations", [])
date_jour = datetime.now().strftime("%Y-%m-%d")
rep = os.path.join("captures", date_jour)
os.makedirs(rep, exist_ok=True)

MOIS = {
    "janvier": 1, "janv": 1, "février": 2, "fevrier": 2, "févr": 2, "fevr": 2,
    "mars": 3, "avril": 4, "avr": 4, "mai": 5, "juin": 6, "juillet": 7, "juil": 7,
    "août": 8, "aout": 8, "septembre": 9, "sept": 9, "octobre": 10, "oct": 10,
    "novembre": 11, "nov": 11, "décembre": 12, "decembre": 12, "déc": 12, "dec": 12
}
AGENCES = [
    "Opodo", "Expedia", "eDreams", "Go Voyages", "GoVoyages", "Lastminute",
    "Bourse des Vols", "Kiwi", "Mytrip", "Gotogate", "Trip.com", "Travelgenio",
    "Bravofly", "Kayak", "BudgetAir", "Vayama", "Flightnetwork", "Ulysse",
    "MisterFly", "Promovacances", "Carrefour Voyages", "Booking.com", "Skyscanner"
]
IATA = {
    "AF": "Air France", "KL": "KLM", "LH": "Lufthansa", "BA": "British Airways",
    "IB": "Iberia", "TP": "TAP Air Portugal", "TK": "Turkish Airlines",
    "EK": "Emirates", "QR": "Qatar Airways", "LX": "SWISS", "OS": "Austrian Airlines",
    "SN": "Brussels Airlines", "AZ": "ITA Airways", "UX": "Air Europa",
    "VY": "Vueling", "U2": "easyJet", "FR": "Ryanair", "TO": "Transavia",
    "AV": "Avianca", "LA": "LATAM", "CM": "Copa Airlines", "AM": "Aeromexico",
    "AC": "Air Canada", "DL": "Delta Air Lines", "UA": "United Airlines",
    "AA": "American Airlines", "NH": "ANA", "JL": "Japan Airlines",
    "KE": "Korean Air", "OZ": "Asiana Airlines", "CX": "Cathay Pacific",
    "SQ": "Singapore Airlines", "EY": "Etihad Airways", "AY": "Finnair",
    "SK": "SAS", "LO": "LOT", "EI": "Aer Lingus", "FI": "Icelandair",
    "CA": "Air China", "MU": "China Eastern", "CZ": "China Southern",
    "BR": "EVA Air", "CI": "China Airlines", "ET": "Ethiopian Airlines",
    "AT": "Royal Air Maroc", "TU": "Tunisair"
}


def get_val(row, cles):
    if not isinstance(row, dict):
        return ""
    for k, v in row.items():
        if re.sub(r"[^a-z0-9]", "", str(k).lower()) in cles and str(v or "").strip():
            return str(v).strip()
    return ""


def parse_dt(val):
    s = str(val or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def norm_dt(txt, annee_def):
    t = txt.strip().lower()
    m = re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", t)
    if m:
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3) or annee_def}"
    m2 = re.search(r"(\d{1,2})\s+([a-zéû\.]+)", t)
    if m2 and m2.group(2).rstrip(".") in MOIS:
        return f"{int(m2.group(1)):02d}/{MOIS[m2.group(2).rstrip('.')]:02d}/{annee_def}"
    return ""


def lire_grille(page, ya, yr):
    rows = page.locator("table tr")
    cols, h_idx, best = [], -1, None
    for r in range(rows.count()):
        txts = [c.inner_text().strip() for c in rows.nth(r).locator("th,td").all()]
        if h_idx == -1 and sum(1 for t in txts if norm_dt(t, ya)) >= 2:
            cols, h_idx = txts, r
            break
    for r in range(h_idx + 1, rows.count()):
        cells = rows.nth(r).locator("th,td").all()
        d_ret, off = "", 0
        for c, cell in enumerate(cells):
            dc = norm_dt(cell.inner_text(), yr)
            if dc:
                d_ret, off = dc, (-1 if c == 1 and cols and not norm_dt(cols[0], ya) else 0)
                break
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            dig = re.sub(r"\D", "", t.split(",")[0]) if "€" in t else ""
            if dig and int(dig) > 20:
                px = int(dig)
                da = norm_dt(cols[c + off], ya) if 0 <= c + off < len(cols) else ""
                if not best or px < best["prix"]:
                    best = {"prix": px, "row": r, "col": c, "da": da, "dr": d_ret}
    return best


def est_ag(nom):
    n = re.sub(r"\s+", "", nom.lower())
    return any(re.sub(r"\s+", "", ag.lower()) in n for ag in AGENCES)

def lire_offre(page):
    zy = 880
    b = page.locator("text='Détails des résultats'").first
    if b.count() > 0 and b.bounding_box():
        zy = int(b.bounding_box()["y"] + b.bounding_box()["height"])
    clip_h, ag_ok, comps = zy + 450, "", []
    for el in page.locator("div,section,article").all():
        try:
            box = el.bounding_box()
            if box and box["y"] >= zy and 100 <= box["height"] <= 650 and box["width"] >= 500:
                txt = el.inner_text()
                if "€" in txt and re.search(r"\d{2}:\d{2}", txt):
                    clip_h = int(box["y"] + box["height"] + 25)
                    imgs = [(i.get_attribute("alt") or i.get_attribute("title") or "",
                             (i.get_attribute("src") or "").split("/")[-1].split("?")[0])
                            for i in el.locator("img").all()]
                    for alt, src in imgs:
                        if est_ag(alt) or est_ag(src):
                            ag_ok = next((ag for ag in AGENCES if re.sub(r"\s+", "", ag.lower()) in re.sub(r"\s+", "", (alt + src).lower())), alt)
                            break
                    if not ag_ok:
                        ag_ok = next((ag for ag in AGENCES if re.search(ag, txt, re.I)), "")
                    for alt, src in imgs:
                        alt = alt.strip()
                        if 1 < len(alt) < 40 and not re.search(r"logo|icon|flèche|arrow|avion|plane|bagage", alt, re.I):
                            if not est_ag(alt) and alt not in comps:
                                comps.append(alt)
                        m = re.search(r"(?:^|[_-])([A-Z0-9]{2})(?:\.|[_-])", src.upper())
                        if m and m.group(1) in IATA and IATA[m.group(1)] not in comps:
                            comps.append(IATA[m.group(1)])
                    break
        except Exception:
            pass
    mh = page.evaluate("() => Math.max(document.body.scrollHeight, 1400)")
    return ", ".join(comps), ag_ok, min(clip_h, mh)


def fermer_popups(page):
    for txt in ["Tout accepter", "Accepter", "Continuer sans accepter"]:
        btn = page.get_by_role("button", name=txt, exact=False)
        if btn.count() > 0 and btn.first.is_visible():
            btn.first.click(force=True)
            page.wait_for_timeout(400)
            break
    if page.locator("input[type='password']:visible").count() > 0:
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)


def champ_aero(page, dest):
    for inp in page.locator("input:visible").all():
        box = inp.bounding_box()
        if box and 150 <= box["y"] <= 340 and ((not dest and box["x"] < 550) or (dest and box["x"] >= 550)):
            return inp
    return page.locator("input:visible").nth(1 if dest else 0)


def remplir_aero(page, dest, code, ville):
    ch = champ_aero(page, dest)
    ch.click(force=True)
    ch.fill("")
    ch.type(ville if len(ville) >= 3 else code, delay=80)
    page.wait_for_timeout(1800)
    for it in page.locator("li:visible, div[role='option']:visible, div[class*='item']:visible, div[class*='option']:visible").all():
        try:
            if it.bounding_box() and it.bounding_box()["y"] > 180 and re.search(rf"\b{re.escape(code)}\b", it.inner_text() or ""):
                it.click(force=True)
                page.wait_for_timeout(500)
                return
        except Exception:
            pass
    for b in page.locator(f"text='{code}'").all():
        if b.bounding_box() and b.bounding_box()["y"] > 180:
            b.click(force=True)
            page.wait_for_timeout(500)
            return


def champ_date(page, ret):
    for inp in page.locator("input:visible").all():
        box = inp.bounding_box()
        if box and 220 <= box["y"] <= 430 and ((not ret and box["x"] < 550) or (ret and box["x"] >= 550)):
            return inp
    return page.locator("input:visible").nth(3 if ret else 2)


def activer_flex(page):
    labels = page.locator("text='Dates flexibles'").all()
    for idx, t in enumerate(labels[:2]):
        cd = champ_date(page, idx == 1)
        if "→" in (cd.input_value() or ""):
            continue
        bx = t.bounding_box()
        if bx:
            page.mouse.click(bx["x"] - 18, bx["y"] + bx["height"] / 2)
            page.wait_for_timeout(450)
        if "→" not in (cd.input_value() or "") and t.is_visible():
            t.click(force=True)
            page.wait_for_timeout(450)


def sel_dates(page, ret, dt1, dt2):
    cible = champ_date(page, ret)
    bx_c = cible.bounding_box()
    cible.click(force=True)
    page.wait_for_timeout(400)
    if bx_c:
        page.mouse.click(bx_c["x"] + bx_c["width"] - 16, bx_c["y"] + bx_c["height"] / 2)
        page.wait_for_timeout(600)

    for dtc in [dt1, dt2]:
        mois_nom = [k for k, v in MOIS.items() if v == dtc.month and len(k) >= 4][0]
        for _ in range(24):
            entete_bx = None
            for h in page.locator("div:visible, span:visible, th:visible, p:visible, h2:visible, h3:visible").all():
                bx = h.bounding_box()
                if bx and 260 <= bx["y"] <= 560 and 15 <= bx["height"] <= 50 and bx["width"] <= 350:
                    tx = (h.inner_text() or "").strip().lower()
                    if any(m in tx for m in MOIS if len(m) >= 4) and re.search(r"20\d{2}", tx):
                        entete_bx = "OK" if (mois_nom in tx and str(dtc.year) in tx) else bx
                        break
            if entete_bx == "OK" or not entete_bx:
                break
            clic_ok = False
            for btn in page.locator("button:visible, [role='button']:visible").all():
                bx = btn.bounding_box()
                if bx and abs(bx["y"] - entete_bx["y"]) <= 25 and bx["x"] > entete_bx["x"] and bx["width"] <= 60:
                    page.mouse.click(bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2)
                    page.wait_for_timeout(350)
                    clic_ok = True
                    break
            if not clic_ok:
                break

        js = str(dtc.day)
        for el in page.locator(f"button:text-is('{js}'):visible, td:text-is('{js}'):visible, div:text-is('{js}'):visible, span:text-is('{js}'):visible").all():
            bx = el.bounding_box()
            cl = (el.get_attribute("class") or "").lower()
            if bx and 310 <= bx["y"] <= 780 and 18 <= bx["width"] <= 65 and 18 <= bx["height"] <= 65:
                if "outside" not in cl and "disabled" not in cl and "muted" not in cl:
                    page.mouse.click(bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2)
                    page.wait_for_timeout(500)
                    break


with sync_playwright() as p:
    cc = {"code", "aeroport", "ville", "depart", "destination"}
    cda = {"datealler", "aller", "datedepart", "debut"}
    cdr = {"dater
