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

MOIS_FR = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3,
    "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "août": 8, "aout": 8, "septembre": 9, "octobre": 10,
    "novembre": 11, "décembre": 12, "decembre": 12
}

AGENCES = [
    "Opodo", "Expedia", "eDreams", "Go Voyages", "Lastminute",
    "Bourse des Vols", "Kiwi", "Mytrip", "Gotogate", "Trip.com",
    "Travelgenio", "Bravofly", "Kayak", "BudgetAir", "Vayama",
    "Flightnetwork", "Ulysse", "MisterFly", "Promovacances",
    "Carrefour Voyages", "Booking.com", "Skyscanner"
]

IATA = {
    "AF": "Air France", "KL": "KLM", "LH": "Lufthansa",
    "BA": "British Airways", "IB": "Iberia", "TP": "TAP Air Portugal",
    "TK": "Turkish Airlines", "EK": "Emirates", "QR": "Qatar Airways",
    "LX": "SWISS", "OS": "Austrian Airlines", "SN": "Brussels Airlines",
    "AZ": "ITA Airways", "UX": "Air Europa", "VY": "Vueling",
    "U2": "easyJet", "FR": "Ryanair", "TO": "Transavia",
    "AV": "Avianca", "LA": "LATAM", "CM": "Copa Airlines",
    "AM": "Aeromexico", "AC": "Air Canada", "DL": "Delta Air Lines",
    "UA": "United Airlines", "AA": "American Airlines", "NH": "ANA",
    "JL": "Japan Airlines", "KE": "Korean Air", "OZ": "Asiana Airlines",
    "CX": "Cathay Pacific", "SQ": "Singapore Airlines",
    "EY": "Etihad Airways", "AY": "Finnair", "SK": "SAS",
    "LO": "LOT", "EI": "Aer Lingus", "FI": "Icelandair",
    "CA": "Air China", "MU": "China Eastern", "CZ": "China Southern",
    "BR": "EVA Air", "CI": "China Airlines", "ET": "Ethiopian Airlines",
    "AT": "Royal Air Maroc", "TU": "Tunisair"
}


def get_val(row, cles):
    if not isinstance(row, dict):
        return ""
    for k, v in row.items():
        k_norm = re.sub(r"[^a-z0-9]", "", str(k).lower())
        if k_norm in cles and str(v or "").strip():
            return str(v).strip()
    return ""


def parser_date(valeur):
    s = str(valeur or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def analyser_grille(page, annee_a, annee_r):
    rows = page.locator("table tr")
    nb_rows = rows.count()
    col_headers = []
    header_idx = -1

    for r in range(nb_rows):
        cells_r = rows.nth(r).locator("th, td").all()
        txts = [c.inner_text().strip() for c in cells_r]
        dates = [t for t in txts if re.match(r"^\d{2}/\d{2}$", t)]
        if header_idx == -1 and len(dates) >= 2:
            col_headers = txts
            header_idx = r
            break

    best = None
    for r in range(header_idx + 1, nb_rows):
        cells = rows.nth(r).locator("th, td").all()
        date_ret = ""
        offset = 0
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            if re.match(r"^\d{2}/\d{2}$", t):
                date_ret = t
                if c == 1 and col_headers and col_headers[0] == "":
                    offset = -1
                break

        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            if "€" not in t:
                continue
            digits = re.sub(r"\D", "", t.split(",")[0])
            if not digits:
                continue
            prix = int(digits)
            if prix <= 20:
                continue
            idx_h = c + offset
            d_all = ""
            if 0 <= idx_h < len(col_headers):
                d_all = col_headers[idx_h].strip()
            if best is None or prix < best["prix"]:
                ok_a = re.match(r"^\d{2}/\d{2}$", d_all)
                ok_r = re.match(r"^\d{2}/\d{2}$", date_ret)
                best = {
                    "prix": prix,
                    "row": r,
                    "col": c,
                    "date_a": f"{d_all}/{annee_a}" if ok_a else "",
                    "date_r": f"{date_ret}/{annee_r}" if ok_r else ""
                }
    return best


def extraire_offre(page):
    zone_y = 880
    bandeau = page.locator("text='Détails des résultats'").first
    if bandeau.count() > 0:
        box = bandeau.bounding_box()
        if box:
            zone_y = int(box["y"] + box["height"])

    clip_h = zone_y + 450
    agence = ""
    compagnies = []

    cartes = page.locator("div, section, article").all()
    carte_trouvee = None
    for el in cartes:
        try:
            box = el.bounding_box()
            if not box or box["y"] < zone_y:
                continue
            if 100 <= box["height"] <= 650 and box["width"] >= 500:
                txt = el.inner_text()
                if "€" in txt and re.search(r"\d{2}:\d{2}", txt):
                    carte_trouvee = el
                    clip_h = int(box["y"] + box["height"] + 25)
                    break
        except Exception:
            continue

    if carte_trouvee:
        texte = carte_trouvee.inner_text()
        imgs = carte_trouvee.locator("img").all()
        infos_img = []
        for im in imgs:
            alt = im.get_attribute("alt") or im.get_attribute("title") or ""
            src = (im.get_attribute("src") or "").split("/")[-1]
            infos_img.append((alt.strip(), src.split("?")[0]))

        for ag in AGENCES:
            in_txt = re.search(ag, texte, re.I)
            in_img = any(re.search(ag, a + s, re.I) for a, s in infos_img)
            if in_txt or in_img:
                agence = ag
                break

        rx_ign = r"logo|icon|flèche|arrow|avion|plane|bagage"
        for alt, src in infos_img:
            if alt and 1 < len(alt) < 40 and not re.search(rx_ign, alt, re.I):
                if not agence or agence.lower() not in alt.lower():
                    if alt not in compagnies:
                        compagnies.append(alt)
            m = re.search(r"(?:^|[_-])([A-Z0-9]{2})(?:\.|[_-])", src.upper())
            if m and m.group(1) in IATA:
                nom_c = IATA[m.group(1)]
                if nom_c not in compagnies:
                    compagnies.append(nom_c)

    js_h = "() => Math.max(document.body.scrollHeight, 1400)"
    max_h = page.evaluate(js_h)
    return ", ".join(compagnies), agence, min(clip_h, max_h)


def creer_session(p):
    browser = p.chromium.launch(headless=True)
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0"
    vp = {"width": 1280, "height": 1400}
    context = browser.new_context(viewport=vp, user_agent=ua)
    return browser, context, context.new_page()


def fermer_popups(page):
    noms = ["Tout accepter", "Accepter", "Continuer sans accepter"]
    for txt in noms:
        btn = page.get_by_role("button", name=txt, exact=False)
        if btn.count() > 0 and btn.first.is_visible():
            btn.first.click(force=True)
            page.wait_for_timeout(500)
            break
    if page.locator("text='Connexion'").is_visible():
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)


def remplir_aeroport(page, est_destination, code_iata, nom_ville):
    if est_destination:
        champ = page.locator("input[placeholder*='Ville ou aéroport']:visible").first
        if champ.count() == 0:
            champ = page.locator("input[type='text']:visible").nth(1)
    else:
        champ = page.locator("input[type='text']:visible").nth(0)

    champ.click(force=True)
    page.wait_for_timeout(200)
    champ.fill("")
    page.wait_for_timeout(200)
    terme = code_iata if len(code_iata) == 3 else nom_ville
    champ.type(terme, delay=90)
    page.wait_for_timeout(1500)

    cands = page.locator(f"text='[{code_iata}]'").all()
    clique = False
    for c in cands:
        try:
            box = c.bounding_box()
            if box and box["y"] > 140:
                c.click(force=True)
                clique = True
                break
        except Exception:
            continue

    if not clique:
        page.keyboard.press("ArrowDown")
        page.wait_for_timeout(200)
        page.keyboard.press("Enter")
    page.wait_for_timeout(600)


def activer_dates_flexibles(page):
    for _ in range(2):
        inputs = page.locator("input:visible")
        nb_fleches = 0
        for i in range(inputs.count()):
            v = inputs.nth(i).input_value() or ""
            if "→" in v:
                nb_fleches += 1
        if nb_fleches >= 2:
            return

        toggles = page.locator("text='Dates flexibles'").all()
        for t in toggles:
            try:
                box = t.bounding_box()
                if box:
                    page.mouse.click(box["x"] - 22, box["y"] + box["height"] / 2)
                    page.wait_for_timeout(500)
            except Exception:
                continue


def selectionner_plage_calendrier(page, idx, dt_deb, dt_fin):
    cibles = []
    inputs = page.locator("input:visible")
    for i in range(inputs.count()):
        val = inputs.nth(i).input_value() or ""
        ph = inputs.nth(i).get_attribute("placeholder") or ""
        if "→" in val or "→" in ph or re.search(r"\d{2}/\d{2}/\d{4}", val):
            cibles.append(inputs.nth(i))

    champ = cibles[idx] if idx < len(cibles) else inputs.nth(2 + idx)
    champ.click(force=True)
    page.wait_for_timeout(800)

    for dt_c in [dt_deb, dt_fin]:
        for _ in range(24):
            header_txt = ""
            sels_h = [
                ".ui-datepicker-title:visible",
                "[class*='calendar'] [class*='month']:visible",
                "[class*='datepicker'] [class*='header']:visible"
            ]
            for sh in sels_h:
                loc_h = page.locator(sh).first
                if loc_h.count() > 0 and loc_h.is_visible():
                    header_txt = loc_h.inner_text().strip().lower()
                    break

            mois_num = 0
            for m_nom, m_val in MOIS_FR.items():
                if m_nom in header_txt:
                    mois_num = m_val
                    break
            m_an = re.search(r"(20\d{2})", header_txt)
            annee_num = int(m_an.group(1)) if m_an else 0

            if mois_num == dt_c.month and annee_num == dt_c.year:
                break

            sel_n = (
                ".ui-datepicker-next:visible, "
                "button[aria-label*='suivant' i]:visible, "
                "button[aria-label*='next' i]:visible, "
                "button:has-text('›'):visible, "
                "button:has-text('>'):visible"
            )
            btn_next = page.locator(sel_n).first
            if btn_next.count() > 0:
                btn_next.click(force=True)
                page.wait_for_timeout(300)
            else:
                break

        sel_j = (
            f".ui-datepicker-calendar:visible "
            f"td[data-month='{dt_c.month - 1}'][data-year='{dt_c.year}'] "
            f"a:text-is('{dt_c.day}'), "
            f".ui-datepicker-calendar:visible td a:text-is('{dt_c.day}'), "
            f"table:visible td button:text-is('{dt_c.day}'), "
            f"[role='gridcell']:visible button:text-is('{dt_c.day}')"
        )
        jour_loc = page.locator(sel_j).first
        if jour_loc.count() > 0:
            jour_loc.click(force=True)
            page.wait_for_timeout(400)


with sync_playwright() as p:
    cles_code = {"code", "aeroport", "ville", "depart", "destination"}
    cles_da = {"datealler", "aller", "datedepart", "debut"}
    cles_dr = {"dateretour", "retour", "fin"}

    derniere_a, derniere_r = "", ""
    for row in destinations:
        da = get_val(row, cles_da)
        dr = get_val(row, cles_dr)
        if da and dr:
            derniere_a, derniere_r = da, dr
            break

    for dep_row in departs:
        dep = get_val(dep_row, cles_code)
        if not dep:
            continue
        cur_a, cur_r = derniere_a, derniere_r

        for dest_row in destinations:
            arr = get_val(dest_row, cles_code)
            if not arr:
                continue
            if get_val(dest_row, cles_da):
                cur_a = get_val(dest_row, cles_da)
            if get_val(dest_row, cles_dr):
                cur_r = get_val(dest_row, cles_dr)

            dt_a_deb = parser_date(cur_a)
            dt_r_deb = parser_date(cur_r)
            if not dt_a_deb or not dt_r_deb:
                continue

            m_dep = re.search(r"\[([A-Z]{3})\]", dep)
            c_dep = m_dep.group(1) if m_dep else re.sub(r"\W", "", dep)[:6]
            m_arr = re.search(r"\[([A-Z]{3})\]", arr)
            c_arr = m_arr.group(1) if m_arr else re.sub(r"\W", "", arr)[:6]

            ville_dep = dep.split(",")[0].strip()
            ville_arr = arr.split(",")[0].strip()

            d_iso = dt_a_deb.strftime("%Y-%m-%d")
            png = os.path.join(rep, f"{date_jour}_{c_dep}_{c_arr}_aller-{d_iso}.png")

            dt_a_fin = dt_a_deb + timedelta(days=3)
            dt_r_fin = dt_r_deb + timedelta(days=3)
            d1 = f"{dt_a_deb.strftime('%d/%m/%Y')} au {dt_a_fin.strftime('%d/%m/%Y')}"
            d2 = f"{dt_r_deb.strftime('%d/%m/%Y')} au {dt_r_fin.strftime('%d/%m/%Y')}"
            info_dates = f"{d1} / {d2}"

            prix_min, d_a_ret, d_r_ret = "Non trouvé", "", ""
            comp_ret, ag_ret = "", ""

            for tentative in range(4):
                browser, context, page = creer_session(p)
                try:
                    url = "https://www.flexivol.fr/"
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    fermer_popups(page)

                    onglet_ar = page.locator("text='Aller-retour'").first
                    if onglet_ar.count() > 0 and onglet_ar.is_visible():
                        onglet_ar.click(force=True)
                        page.wait_for_timeout(400)

                    remplir_aeroport(page, False, c_dep, ville_dep)
                    fermer_popups(page)
                    remplir_aeroport(page, True, c_arr, ville_arr)
                    fermer_popups(page)
