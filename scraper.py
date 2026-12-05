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
    "CX": "Cathay Pacific", "SQ": "Singapore Airlines", "EY": "Etihad Airways",
    "AY": "Finnair", "SK": "SAS", "LO": "LOT", "EI": "Aer Lingus",
    "FI": "Icelandair", "CA": "Air China", "MU": "China Eastern",
    "CZ": "China Southern", "BR": "EVA Air", "CI": "China Airlines",
    "ET": "Ethiopian Airlines", "AT": "Royal Air Maroc", "TU": "Tunisair"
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


def lire_grille(page, ya, yr):
    rows = page.locator("table tr")
    cols, h_idx, best, rx_d = [], -1, None, r"^\d{2}/\d{2}$"
    for r in range(rows.count()):
        txts = [c.inner_text().strip() for c in rows.nth(r).locator("th,td").all()]
        if h_idx == -1 and sum(1 for t in txts if re.match(rx_d, t)) >= 2:
            cols, h_idx = txts, r
            break
    for r in range(h_idx + 1, rows.count()):
        cells = rows.nth(r).locator("th,td").all()
        d_ret, off = "", 0
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            if re.match(rx_d, t):
                d_ret, off = t, (-1 if c == 1 and cols and cols[0] == "" else 0)
                break
        for c, cell in enumerate(cells):
            t = cell.inner_text().strip()
            dig = re.sub(r"\D", "", t.split(",")[0]) if "€" in t else ""
            if dig and int(dig) > 20:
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
                    ag_ok = next((ag for ag in AGENCES if re.search(ag, txt, re.I)
                                  or any(re.search(ag, a + s, re.I) for a, s in imgs)), "")
                    for alt, src in imgs:
                        if 1 < len(alt) < 40 and not re.search(r"logo|icon|flèche|arrow|avion|plane|bagage", alt, re.I):
                            if (not ag_ok or ag_ok.lower() not in alt.lower()) and alt not in comps:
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


def get_champ_aero(page, est_dest):
    for inp in page.locator("input:visible").all():
        box = inp.bounding_box()
        if box and 150 <= box["y"] <= 340:
            if not est_dest and box["x"] < 550:
                return inp
            if est_dest and box["x"] >= 550:
                return inp
    return page.locator("input:visible").nth(1 if est_dest else 0)


def remplir_aero(page, est_dest, code, ville):
    ch = get_champ_aero(page, est_dest)
    ch.click(force=True)
    page.wait_for_timeout(200)
    ch.fill("")
    terme = ville if len(ville) >= 3 else code
    ch.type(terme, delay=80)
    page.wait_for_timeout(1800)

    items = page.locator("li:visible, div[role='option']:visible, div[class*='item']:visible, div[class*='option']:visible").all()
    for it in items:
        try:
            box = it.bounding_box()
            txt = it.inner_text() or ""
            if box and box["y"] > 180 and re.search(rf"\b{re.escape(code)}\b", txt):
                it.click(force=True)
                page.wait_for_timeout(500)
                return
        except Exception:
            continue

    badge = page.locator(f"text='{code}'").all()
    for b in badge:
        box = b.bounding_box()
        if box and box["y"] > 180:
            b.click(force=True)
            page.wait_for_timeout(500)
            return


def activer_flex(page):
    for _ in range(3):
        inps = page.locator("input:visible")
        nb_f = sum(1 for i in range(inps.count()) if "→" in (inps.nth(i).input_value() or ""))
        if nb_f >= 2:
            return
        for t in page.locator("text='Dates flexibles'").all():
            sib = t.locator("xpath=preceding-sibling::*[1]")
            if sib.count() > 0:
                sib.click(force=True)
                page.wait_for_timeout(400)
            else:
                bx = t.bounding_box()
                if bx:
                    page.mouse.click(bx["x"] - 20, bx["y"] + bx["height"] / 2)
                    page.wait_for_timeout(400)


def sel_dates(page, est_retour, dt1, dt2):
    cible = None
    for inp in page.locator("input:visible").all():
        box = inp.bounding_box()
        if box and 240 <= box["y"] <= 430:
            if not est_retour and box["x"] < 550:
                cible = inp
                break
            if est_retour and box["x"] >= 550:
                cible = inp
                break
    if not cible:
        cible = page.locator("input:visible").nth(3 if est_retour else 2)
    cible.click(force=True)
    page.wait_for_timeout(700)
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
            if mn == dtc.month and (int(ma.group(1)) if ma else 0) == dtc.year:
                break
            bn = page.locator(".ui-datepicker-next:visible, button[aria-label*='suivant' i]:visible, button:has-text('›'):visible").first
            if bn.count() > 0:
                bn.click(force=True)
                page.wait_for_timeout(250)
            else:
                break
        jl = page.locator(f".ui-datepicker-calendar:visible td[data-month='{dtc.month-1}'][data-year='{dtc.year}'] a:text-is('{dtc.day}'), .ui-datepicker-calendar:visible td a:text-is('{dtc.day}'), table:visible td button:text-is('{dtc.day}')").first
        if jl.count() > 0:
            jl.click(force=True)
            page.wait_for_timeout(400)


with sync_playwright() as p:
    c_code = {"code", "aeroport", "ville", "depart", "destination"}
    c_da = {"datealler", "aller", "datedepart", "debut"}
    c_dr = {"dateretour", "retour", "fin"}
    def_a, def_r = next(((get_val(r, c_da), get_val(r, c_dr)) for r in destinations if get_val(r, c_da) and get_val(r, c_dr)), ("", ""))

    for d_row in departs:
        dep = get_val(d_row, c_code)
        if not dep:
            continue
        cur_a, cur_r = def_a, def_r
        for a_row in destinations:
            arr = get_val(a_row, c_code)
            if not arr:
                continue
            cur_a, cur_r = get_val(a_row, c_da) or cur_a, get_val(a_row, c_dr) or cur_r
            dt_a, dt_r = parse_dt(cur_a), parse_dt(cur_r)
            if not dt_a or not dt_r:
                continue

            cd = (re.search(r"\[([A-Z]{3})\]", dep) or [None, dep[:3].upper()])[1]
            ca = (re.search(r"\[([A-Z]{3})\]", arr) or [None, arr[:3].upper()])[1]
            png = os.path.join(rep, f"{date_jour}_{cd}_{ca}_aller-{dt_a.strftime('%Y-%m-%d')}.png")
            dt_af, dt_rf = dt_a + timedelta(days=3), dt_r + timedelta(days=3)
            info_d = f"{dt_a.strftime('%d/%m/%Y')} au {dt_af.strftime('%d/%m/%Y')} / {dt_r.strftime('%d/%m/%Y')} au {dt_rf.strftime('%d/%m/%Y')}"
            px_min, da_ret, dr_ret, comp_ret, ag_ret = "Non trouvé", "", "", "", ""

            for tent in range(4):
                br = p.chromium.launch(headless=True)
                ctx = br.new_context(viewport={"width": 1280, "height": 1400}, user_agent="Mozilla/5.0 Chrome/131.0.0.0")
                page = ctx.new_page()
                try:
                    page.goto("https://www.flexivol.fr/", wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    fermer_popups(page)
                    ar = page.locator("text='Aller-retour'").first
                    if ar.count() > 0 and ar.is_visible():
                        ar.click(force=True)

                    remplir_aero(page, False, cd, dep.split(",")[0].strip())
                    fermer_popups(page)
                    remplir_aero(page, True, ca, arr.split(",")[0].strip())
                    fermer_popups(page)

                    v_dep = get_champ_aero(page, False).input_value() or ""
                    v_arr = get_champ_aero(page, True).input_value() or ""
                    if f"[{cd}]" not in v_dep or f"[{ca}]" not in v_arr:
                        if tent < 3:
                            time.sleep(4)
                            continue

                    activer_flex(page)
                    sel_dates(page, False, dt_a, dt_af)
                    sel_dates(page, True, dt_r, dt_rf)

                    hs = page.locator(".ui-slider-handle:visible")
                    if hs.count() >= 2:
                        hs.nth(0).click(force=True)
                        for _ in range(15):
                            page.keyboard.press("ArrowLeft")
                        hs.nth(1).click(force=True)
                        for _ in range(30):
                            page.keyboard.press("ArrowRight")

                    nb_p = len(ctx.pages)
                    page.locator("button:has-text('Comparer les prix'):visible, button:has-text('Comparer'):visible").first.click(force=True)
                    page.wait_for_timeout(4000)
                    if len(ctx.pages) > nb_p:
                        page = ctx.pages[-1]
                        page.wait_for_load_state("domcontentloaded", timeout=30000)

                    if "Insufficient Storage" in page.content():
                        if tent < 3:
                            time.sleep(15 * (tent + 1))
                            continue
                        px_min = "Erreur serveur Flexivol (507 Storage)"
                        page.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1280, "height": 1400})
                        break

                    page.wait_for_selector("table td", timeout=60000)
                    page.wait_for_timeout(15000)
                    best = lire_grille(page, str(dt_a.year), str(dt_r.year))
                    h_clip = 1350
                    if best:
                        px_min, da_ret, dr_ret = f"{best['prix']} €", best["da"], best["dr"]
                        cel = page.locator("table tr").nth(best["row"]).locator("th,td").nth(best["col"])
                        cel.scroll_into_view_if_needed()
                        cel.click(force=True)
                        page.wait_for_timeout(5000)
                        bd = page.locator("text='Détails des résultats'").first
                        if bd.count() > 0:
                            bd.scroll_into_view_if_needed()
                        page.evaluate("window.scrollTo(0, 1000)")
                        page.wait_for_timeout(1000)
                        page.evaluate("window.scrollTo(0, 0)")
                        page.wait_for_timeout(1000)
                        comp_ret, ag_ret, h_clip = lire_offre(page)

                    page.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1280, "height": h_clip}, animations="disabled")
                    break
                except Exception as e:
                    if tent < 3:
                        time.sleep(10)
                        continue
                    try:
                        page.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1280, "height": 1350})
                    except Exception:
                        pass
                    px_min = f"Erreur: {str(e)[:45]}"
                    break
                finally:
                    ctx.close()
                    br.close()

            requests.post(WEBHOOK_URL, json={"token": TOKEN, "row": [date_jour, dep, arr, info_d, px_min, da_ret, dr_ret, comp_ret, ag_ret]}, timeout=30)
            time.sleep(10)
