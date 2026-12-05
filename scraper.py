import os
import re
import time
import requests
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright

WEBHOOK_URL = os.environ["SHEET_WEBHOOK_URL"]
TOKEN = os.environ["SHEET_TOKEN"]

resp = requests.get(f"{WEBHOOK_URL}?token={TOKEN}", timeout=30)
resp.raise_for_status()
data = resp.json()

departs = data.get("departs", [])
destinations = data.get("destinations", [])
date_jour = datetime.now().strftime("%Y-%m-%d")
rep = os.path.join("captures", date_jour)
os.makedirs(rep, exist_ok=True)

MOIS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3,
    "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "aout": 8, "septembre": 9, "octobre": 10,
    "novembre": 11, "décembre": 12, "decembre": 12
}

AGENCES = [
    "Opodo", "Expedia", "eDreams", "Go Voyages", "Lastminute",
    "Bourse des Vols", "Kiwi", "Mytrip", "Gotogate",
    "Trip.com", "Travelgenio", "Bravofly", "Kayak",
    "BudgetAir", "Vayama", "Flightnetwork", "Ulysse",
    "MisterFly", "Promovacances", "Carrefour Voyages",
    "Booking.com", "Skyscanner"
]

IATA = {
    "AF": "Air France", "KL": "KLM", "LH": "Lufthansa",
    "BA": "British Airways", "IB": "Iberia",
    "TP": "TAP Air Portugal", "TK": "Turkish Airlines",
    "EK": "Emirates", "QR": "Qatar Airways", "LX": "SWISS",
    "OS": "Austrian Airlines", "SN": "Brussels Airlines",
    "AZ": "ITA Airways", "UX": "Air Europa", "VY": "Vueling",
    "U2": "easyJet", "FR": "Ryanair", "TO": "Transavia",
    "AV": "Avianca", "LA": "LATAM", "CM": "Copa Airlines",
    "AM": "Aeromexico", "AC": "Air Canada",
    "DL": "Delta Air Lines", "UA": "United Airlines",
    "AA": "American Airlines", "NH": "ANA",
    "JL": "Japan Airlines", "KE": "Korean Air",
    "OZ": "Asiana Airlines", "CX": "Cathay Pacific",
    "SQ": "Singapore Airlines", "EY": "Etihad Airways",
    "AY": "Finnair", "SK": "SAS", "LO": "LOT",
    "EI": "Aer Lingus", "FI": "Icelandair", "CA": "Air China",
    "MU": "China Eastern", "CZ": "China Southern",
    "BR": "EVA Air", "CI": "China Airlines",
    "ET": "Ethiopian Airlines", "AT": "Royal Air Maroc",
    "TU": "Tunisair"
}


def get_val(row, cles):
    if not isinstance(row, dict):
        return ""
    for k, v in row.items():
        kn = re.sub(r"[^a-z0-9]", "", str(k).lower())
        if kn in cles and str(v or "").strip():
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


def lire_grille(page, ya, yr):
    rows = page.locator("table tr")
    n = rows.count()
    cols, h_idx, best = [], -1, None
    rx_d = r"^\d{2}/\d{2}$"
    for r in range(n):
        cs = rows.nth(r).locator("th,td").all()
        txts = [c.inner_text().strip() for c in cs]
        nb = sum(1 for t in txts if re.match(rx_d, t))
        if h_idx == -1 and nb >= 2:
            cols, h_idx = txts, r
            break
    for r in range(h_idx + 1, n):
        cells = rows.nth(r).locator("th,td").all()
        d_ret, off = "", 0
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            if re.match(rx_d, t):
                d_ret = t
                if c == 1 and cols and cols[0] == "":
                    off = -1
                break
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            if "€" not in t:
                continue
            dig = re.sub(r"\D", "", t.split(",")[0])
            if not dig or int(dig) <= 20:
                continue
            px = int(dig)
            da = cols[c + off].strip() if 0 <= c + off < len(cols) else ""
            if not best or px < best["prix"]:
                best = {
                    "prix": px, "row": r, "col": c,
                    "da": f"{da}/{ya}" if re.match(rx_d, da) else "",
                    "dr": f"{d_ret}/{yr}" if re.match(rx_d, d_ret) else ""
                }
    return best


def lire_offre(page):
    zy = 880
    b = page.locator("text='Détails des résultats'").first
    if b.count() > 0 and b.bounding_box():
        zy = int(b.bounding_box()["y"] + b.bounding_box()["height"])
    clip_h, ag_ok, comps = zy + 450, "", []
    rx_ig = r"logo|icon|flèche|arrow|avion|plane|bagage"
    rx_cd = r"(?:^|[_-])([A-Z0-9]{2})(?:\.|[_-])"
    for el in page.locator("div,section,article").all():
        try:
            box = el.bounding_box()
            if not box or box["y"] < zy:
                continue
            if 100 <= box["height"] <= 650 and box["width"] >= 500:
                txt = el.inner_text()
                if "€" in txt and re.search(r"\d{2}:\d{2}", txt):
                    clip_h = int(box["y"] + box["height"] + 25)
                    imgs = []
                    for i in el.locator("img").all():
                        a = i.get_attribute("alt") or i.get_attribute("title") or ""
                        s = (i.get_attribute("src") or "").split("/")[-1]
                        imgs.append((a.strip(), s.split("?")[0]))
                    for ag in AGENCES:
                        if re.search(ag, txt, re.I) or any(re.search(ag, a + s, re.I) for a, s in imgs):
                            ag_ok = ag
                            break
                    for alt, src in imgs:
                        if 1 < len(alt) < 40 and not re.search(rx_ig, alt, re.I):
                            if (not ag_ok or ag_ok.lower() not in alt.lower()) and alt not in comps:
                                comps.append(alt)
                        m = re.search(rx_cd, src.upper())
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


def remplir_aero(page, dest, code, ville):
    s_dest = "input[placeholder*='Ville ou aéroport']:visible"
    ch = page.locator(s_dest).first if dest else page.locator("input[type='text']:visible").nth(0)
    if ch.count() == 0:
        ch = page.locator("input[type='text']:visible").nth(1 if dest else 0)
    ch.click(force=True)
    ch.fill("")
    ch.type(code if len(code) == 3 else ville, delay=90)
    page.wait_for_timeout(1500)
    for c in page.locator(f"text='[{code}]'").all():
        box = c.bounding_box()
        if box and box["y"] > 140:
            c.click(force=True)
            page.wait_for_timeout(500)
            return
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_timeout(500)


def sel_dates(page, idx, dt1, dt2):
    inputs = page.locator("input:visible")
    cibles = []
    for i in range(inputs.count()):
        v = inputs.nth(i).input_value() or ""
        if "→" in v or re.search(r"\d{2}/\d{2}/\d{4}", v):
            cibles.append(inputs.nth(i))
    ch = cibles[idx] if idx < len(cibles) else inputs.nth(2 + idx)
    ch.click(force=True)
    page.wait_for_timeout(700)
    s_n = ".ui-datepicker-next:visible, button[aria-label*='suivant' i]:visible, button:has-text('›'):visible"
    for dtc in [dt1, dt2]:
        for _ in range(24):
            ht = ""
            for sh in [".ui-datepicker-title:visible", "[class*='calendar'] [class*='month']:visible"]:
                lh = page.locator(sh).first
                if lh.count() > 0 and lh.is_visible():
                    ht = lh.inner_text().strip().lower()
                    break
            mn = next((v for k, v in MOIS.items() if k in ht), 0)
            ma = re.search(r"(20\d{2})", ht)
            an = int(ma.group(1)) if ma else 0
            if mn == dtc.month and an == dtc.year:
                break
            bn = page.locator(s_n).first
            if bn.count() > 0:
                bn.click(force=True)
                page.wait_for_timeout(250)
            else:
                break
        sj = (
            f".ui-datepicker-calendar:visible td[data-month='{dtc.month-1}'][data-year='{dtc.year}'] a:text-is('{dtc.day}'), "
            f".ui-datepicker-calendar:visible td a:text-is('{dtc.day}'), "
            f"table:visible td button:text-is('{dtc.day}')"
        )
        jl = page.locator(sj).first
        if jl.count() > 0:
            jl.click(force=True)
            page.wait_for_timeout(400)


with sync_playwright() as p:
    c_code = {"code", "aeroport", "ville", "depart", "destination"}
    c_da = {"datealler", "aller", "datedepart", "debut"}
    c_dr = {"dateretour", "retour", "fin"}
    def_a, def_r = "", ""
    for r in destinations:
        if get_val(r, c_da) and get_val(r, c_dr):
            def_a, def_r = get_val(r, c_da), get_val(r, c_dr)
            break

    for d_row in departs:
        dep = get_val(d_row, c_code)
        if not dep:
            continue
        cur_a, cur_r = def_a, def_r
        for a_row in destinations:
            arr = get_val(a_row, c_code)
            if not arr:
                continue
            cur_a = get_val(a_row, c_da) or cur_a
            cur_r = get_val(a_row, c_dr) or cur_r
            dt_a = parse_dt(cur_a)
            dt_r = parse_dt(cur_r)
            if not dt_a or not dt_r:
                continue

            md = re.search(r"\[([A-Z]{3})\]", dep)
            ma = re.search(r"\[([A-Z]{3})\]", arr)
            cd = md.group(1) if md else dep[:3].upper()
            ca = ma.group(1) if ma else arr[:3].upper()
            d_iso = dt_a.strftime("%Y-%m-%d")
            png = os.path.join(rep, f"{date_jour}_{cd}_{ca}_aller-{d_iso}.png")

            dt_af = dt_a + timedelta(days=3)
            dt_rf =
