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
    zy =
