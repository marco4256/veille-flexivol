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

dossier_captures = os.path.join("captures", date_jour)
os.makedirs(dossier_captures, exist_ok=True)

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


def parser_date(valeur):
    s = str(valeur or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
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
        txts = [c.inner_text().strip() for c in rows.nth(r).locator("th, td").all()]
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
                offset = -1 if (c == 1 and col_headers and col_headers[0] == "") else 0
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
            d_all = col_headers[idx_h].strip() if 0 <= idx_h < len(col_headers) else ""
            if best is None or prix < best["prix"]:
                best = {
                    "prix": prix,
                    "row": r,
                    "col": c,
                    "date_a": f"{d_all}/{annee_a}" if re.match(r"^\d{2}/\d{2}$", d_all) else "",
                    "date_r": f"{date_ret}/{annee_r}" if re.match(r"^\d{2}/\d{2}$", date_ret) else ""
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
            alt = (im.get_attribute("alt") or im.get_attribute("title") or "").strip()
            src = (im.get_attribute("src") or "").split("/")[-1].split("?")[0]
            infos_img.append((alt, src))

        for ag in AGENCES:
            if re.search(ag, texte, re.I) or any(re.search(ag, a + src, re.I) for a, src in infos_img):
                agence = ag
                break

        for alt, src in infos_img:
            if alt and 1 < len(alt) < 40 and not re.search(r"logo|icon|flèche|arrow|avion|plane|bagage", alt, re.I):
                if not agence or agence.lower() not in alt.lower():
                    if alt not in compagnies:
                        compagnies.append(alt)
            m = re.search(r"(?:^|[_-])([A-Z0-9]{2})(?:\.|[_-])", src.upper())
            if m and m.group(1) in IATA:
                nom_c = IATA[m.group(1)]
                if nom_c not in compagnies:
                    compagnies.append(nom_c)

    max_h = page.evaluate("() => Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
    return ", ".join(compagnies), agence, min(clip_h, max_h)


def creer_session(p):
    browser = p.chromium.launch(headless=True)
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    context = browser.new_context(viewport={"width": 1280, "height": 1400}, user_agent=ua)
    return browser, context, context.new_page()


def fermer_cookies(page):
    for txt in ["Tout accepter", "Accepter", "Accepter & Fermer", "Continuer sans accepter"]:
        btn = page.get_by_role("button", name=txt, exact=False)
        if btn.count() > 0 and btn.first.is_visible():
            btn.first.click(force=True)
            page.wait_for_timeout(600)
            break


def activer_dates_flexibles(page):
    labels = page.locator("label:has-text('Dates flexibles'):visible")
    for i in range(labels.count()):
        lbl = labels.nth(i)
        for_id = lbl.get_attribute("for")
        if for_id:
            cb = page.locator(f"#{for_id}")
            if cb.count() > 0 and not cb.is_checked():
                lbl.click(force=True)
                page.wait_for_timeout(400)
        else:
            cb = lbl.locator("input[type='checkbox']")
            if cb.count() > 0 and not cb.is_checked():
                lbl.click(force=True)
                page.wait_for_timeout(400)


def ajuster_duree_sejour(page, jours_min, jours_max):
    """Écarte les poignées du curseur 'Durée du séjour' (jQuery UI slider) si présent."""
    handles = page.locator(".ui-slider-handle:visible")
    if handles.count() >= 2:
        h_gauche = handles.nth(0)
        h_droite = handles.nth(1)
        h_gauche.click(force=True)
        for _ in range(15):
            page.keyboard.press("ArrowLeft")
        h_droite.click(force=True)
        for _ in range(30):
            page.keyboard.press("ArrowRight")
        page.wait_for_timeout(300)


def selectionner_plage_calendrier(page, index_champ, dt_debut, dt_fin):
    champs_fleche = page.locator("input:visible").filter(has_text="")
    cibles = []
    for i in range(champs_fleche.count()):
        val = champs_fleche.nth(i).input_value() or ""
        ph = champs_fleche.nth(i).get_attribute("placeholder") or ""
        if "→" in val or "→" in ph or re.search(r"\d{2}/\d{2}/\d{4}", val):
            cibles.append(champs_fleche.nth(i))

    if index_champ < len(cibles):
        champ = cibles[index_champ]
    else:
        champ = page.locator("input:visible").nth(2 + index_champ)

    champ.click(force=True)
    page.wait_for_selector(".ui-datepicker-calendar:visible", timeout=10000)

    for dt_cible in [dt_debut, dt_fin]:
        for _ in range(24):
            mois_txt = page.locator(".ui-datepicker-month:visible").first.inner_text().strip().lower()
            annee_txt = page.locator(".ui-datepicker-year:visible").first.inner_text().strip()
            mois_num = MOIS_FR.get(mois_txt, 0)
            annee_num = int(re.sub(r"\D", "", annee_txt) or "0")

            if mois_num == dt_cible.month and annee_num == dt_cible.year:
                break
            if (annee_num, mois_num) < (dt_cible.year, dt_cible.month):
                page.locator(".ui-datepicker-next:visible").first.click(force=True)
            else:
                page.locator(".ui-datepicker-prev:visible").first.click(force=True)
            page.wait_for_timeout(250)

        sel = f".ui-datepicker-calendar:visible td[data-month='{dt_cible.month - 1}'][data-year='{dt_cible.year}'] a:text-is('{dt_cible.day}')"
        jour = page.locator(sel)
        if jour.count() == 0:
            jour = page.locator(f".ui-datepicker-calendar:visible td a:text-is('{dt_cible.day}')")
        jour.first.click(force=True)
        page.wait_for_timeout(400)


with sync_playwright() as p:
    derniere_a, derniere_r = "", ""
    for row in destinations:
        da = str(row.get("Date_Aller", ""))[:10].strip()
        dr = str(row.get("Date_Retour", ""))[:10].strip()
        if da and dr:
            derniere_a, derniere_r = da, dr
            break

    for dep_row in departs:
        dep = str(dep_row.get("Code", "")).strip()
        if not dep:
            continue
        cur_a, cur_r = derniere_a, derniere_r

        for dest_row in destinations:
            arr = str(dest_row.get("Code", "")).strip()
            if not arr:
                continue
            if str(dest_row.get("Date_Aller", ""))[:10].strip():
                cur_a = str(dest_row.get("Date_Aller", ""))[:10].strip()
            if str(dest_row.get("Date_Retour", ""))[:10].strip():
                cur_r = str(dest_row.get("Date_Retour", ""))[:10].strip()

            dt_a_deb = parser_date(cur_a)
            dt_r_deb = parser_date(cur_r)
            if not dt_a_deb or not dt_r_deb:
                continue

            m_dep = re.search(r"\[([A-Z]{3})\]", dep)
            code_dep = m_dep.group(1) if m_dep else re.sub(r"[^A-Za-z0-9]", "", dep)[:6]
            m_arr = re.search(r"\[([A-Z]{3})\]", arr)
            code_arr = m_arr.group(1) if m_arr else re.sub(r"[^A-Za-z0-9]", "", arr)[:6]

            saisie_dep = f"{dep.split(',')[0].strip()} {code_dep}" if m_dep else dep
            saisie_arr = f"{arr.split(',')[0].strip()} {code_arr}" if m_arr else arr

            nom_png = f"{date_jour}_{code_dep}_{code_arr}_aller-{dt_a_deb.strftime('%Y-%m-%d')}.png"
            chemin_capture = os.path.join(dossier_captures, nom_png)

            dt_a_fin = dt_a_deb + timedelta(days=3)
            dt_r_fin = dt_r_deb + timedelta(days=3)
            info_dates = f"{dt_a_deb.strftime('%d/%m/%Y')} au {dt_a_fin.strftime('%d/%m/%Y')} / {dt_r_deb.strftime('%d/%m/%Y')} au {dt_r_fin.strftime('%d/%m/%Y')}"

            prix_min, d_a_ret, d_r_ret, comp_ret, ag_ret = "Non trouvé", "", "", "", ""

            for tentative in range(4):
                browser, context, page = creer_session(p)
                try:
                    page.goto("https://www.flexivol.fr/", wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    fermer_cookies(page)

                    champ_dep = page.locator("input:visible").nth(0)
                    champ_dep.click(force=True)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    champ_dep.type(saisie_dep, delay=50)
                    page.wait_for_timeout(1200)
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(500)

                    champ_arr = page.locator("input:visible").nth(1)
                    champ_arr.click(force=True)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    champ_arr.type(saisie_arr, delay=50)
                    page.wait_for_timeout(1200)
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(600)

                    if code_arr not in champ_arr.input_value():
                        if tentative < 3:
                            time.sleep(4)
                            continue

                    activer_dates_flexibles(page)
                    selectionner_plage_calendrier(page, 0, dt_a_deb, dt_a_fin)
                    page.wait_for_timeout(400)
                    selectionner_plage_calendrier(page, 1, dt_r_deb, dt_r_fin)
                    page.wait_for_timeout(400)

                    jours_min = max(1, (dt_r_deb - dt_a_fin).days)
                    jours_max = max(jours_min + 1, (dt_r_fin - dt_a_deb).days)
                    ajuster_duree_sejour(page, jours_min, jours_max)

                    btn = page.locator("button:has-text('Comparer les prix'):visible, button:has-text('Comparer'):visible, button[type='submit']:visible").first
                    nb_pages = len(context.pages)
                    btn.click(force=True)
                    page.wait_for_timeout(4000)

                    if len(context.pages) > nb_pages:
                        page = context.pages[-1]
                        page.wait_for_load_state("domcontentloaded", timeout=30000)

                    if "Insufficient Storage" in page.content():
                        if tentative < 3:
                            time.sleep(15 * (tentative + 1))
                            continue
                        prix_min = "Erreur serveur Flexivol (507 Storage)"
                        page.screenshot(path=chemin_capture, clip={"x": 0, "y": 0, "width": 1280, "height": 1400})
                        break

                    page.wait_for_selector("table td", timeout=60000)
                    page.wait_for_timeout(15000)

                    best = analyser_grille(page, str(dt_a_deb.year), str(dt_r_deb.year))
                    hauteur_clip = 1350

                    if best:
                        prix_min = f"{best['prix']} €"
                        d_a_ret = best["date_a"]
                        d_r_ret = best["date_r"]

                        cellule = page.locator("table tr").nth(best["row"]).locator("th, td").nth(best["col"])
                        cellule.scroll_into_view_if_needed()
                        cellule.click(force=True)
                        page.wait_for_timeout(5000)

                        bandeau = page.locator("text='Détails des résultats'").first
                        if bandeau.count() > 0:
                            bandeau.scroll_into_view_if_needed()
                            page.wait_for_timeout(1000)

                        page.evaluate("window.scrollTo(0, 1000)")
                        page.wait_for_timeout(1000)
                        page.evaluate("window.scrollTo(0, 0)")
                        page.wait_for_timeout(1000)

                        comp_ret, ag_ret, hauteur_clip = extraire_offre(page)

                    page.screenshot(path=chemin_capture, clip={"x": 0, "y": 0, "width": 1280, "height": hauteur_clip}, animations="disabled")
                    break

                except Exception as e:
                    if tentative < 3:
                        time.sleep(10)
                        continue
                    try:
                        page.screenshot(path=chemin_capture, clip={"x": 0, "y": 0, "width": 1280, "height": 1350})
                    except Exception:
                        pass
                    prix_min = f"Erreur: {str(e)[:45]}"
                    break
                finally:
                    context.close()
                    browser.close()

            requests.post(WEBHOOK_URL, json={
                "token": TOKEN,
                "row": [date_jour, dep, arr, info_dates, prix_min, d_a_ret, d_r_ret, comp_ret, ag_ret]
            }, timeout=30)
            time.sleep(10)
