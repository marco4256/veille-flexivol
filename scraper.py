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
    clip_h, ag_ok, comps = zy + 620, "", []
    for el in page.locator("div,section,article").all():
        try:
            box = el.bounding_box()
            if box and box["y"] >= zy and 100 <= box["height"] <= 650 and box["width"] >= 500:
                txt = el.inner_text()
                if "€" in txt and re.search(r"\d{2}:\d{2}", txt):
                    clip_h = int(box["y"] + box["height"] + 160)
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
    mh = page.evaluate("() => Math.max(document.body.scrollHeight, 1550)")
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
    for inp in page.locator("input:not([type='checkbox']):not([type='radio']):visible").all():
        box = inp.bounding_box()
        if box and 150 <= box["y"] <= 260 and ((not dest and box["x"] < 550) or (dest and box["x"] >= 550)):
            return inp
    return page.locator("input:not([type='checkbox']):visible").nth(1 if dest else 0)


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


def activer_flex(page):
    for fid in ["#flexible_flight_1", "#flexible_flight_2"]:
        sw = page.locator(fid)
        if sw.count() > 0 and not sw.is_checked():
            sw.click(force=True)
            page.wait_for_timeout(400)


def fixer_dates_jqui(page, dt_a, dt_af, dt_r, dt_rf):
    paires = [
        ("#date_flight_1", dt_a.strftime("%d/%m/%Y")),
        ("#max_date_flight_1", dt_af.strftime("%d/%m/%Y")),
        ("#date_flight_2", dt_r.strftime("%d/%m/%Y")),
        ("#max_date_flight_2", dt_rf.strftime("%d/%m/%Y")),
    ]
    page.evaluate("""(paires) => {
        for (const [sel, val] of paires) {
            const el = document.querySelector(sel);
            if (!el) continue;
            if (window.jQuery && window.jQuery(el).datepicker) {
                const inst = window.jQuery(el).data('datepicker');
                if (inst && inst.settings) {
                    inst.settings.minDate = null;
                    inst.settings.maxDate = null;
                }
                window.jQuery(el).datepicker('setDate', val);
            }
            el.value = val;
            el.dispatchEvent(new Event('change', { bubbles: true }));
            if (window.jQuery) {
                window.jQuery(el).trigger('change');
            }
        }
    }""", paires)
    page.wait_for_timeout(600)


def elargir_duree(page):
    page.evaluate("""() => {
        const mn = document.querySelector('#min_duration, input[name*="min_duration"], input[id*="min_stay"]');
        const mx = document.querySelector('#max_duration, input[name*="max_duration"], input[id*="max_stay"]');
        if (mn) { mn.value = '1'; mn.dispatchEvent(new Event('change', { bubbles: true })); }
        if (mx) { mx.value = '30'; mx.dispatchEvent(new Event('change', { bubbles: true })); }
    }""")
    handles = []
    for el in page.locator("[role='slider']:visible, .ui-slider-handle:visible, .noUi-handle:visible, span:visible, div:visible, button:visible").all():
        try:
            bx = el.bounding_box()
            if bx and 355 <= bx["y"] <= 435 and 12 <= bx["width"] <= 34 and 12 <= bx["height"] <= 34:
                if abs(bx["width"] - bx["height"]) <= 6 and 230 <= bx["x"] <= 1050:
                    handles.append((bx["x"], bx["y"], bx["width"], bx["height"], el))
        except Exception:
            pass
    handles.sort(key=lambda t: t[0])
    if len(handles) >= 2:
        h_g, h_d = handles[0], handles[-1]
        page.mouse.move(h_g[0] + h_g[2] / 2, h_g[1] + h_g[3] / 2)
        page.mouse.down()
        page.mouse.move(230, h_g[1] + h_g[3] / 2, steps=10)
        page.mouse.up()
        page.wait_for_timeout(300)

        page.mouse.move(h_d[0] + h_d[2] / 2, h_d[1] + h_d[3] / 2)
        page.mouse.down()
        page.mouse.move(1020, h_d[1] + h_d[3] / 2, steps=10)
        page.mouse.up()
        page.wait_for_timeout(400)

with sync_playwright() as p:
    cc = {"code", "aeroport", "ville", "depart", "destination"}
    cda = {"datealler", "aller", "datedepart", "debut"}
    cdr = {"dateretour", "retour", "fin"}
    def_a, def_r = next(((get_val(r, cda), get_val(r, cdr)) for r in destinations if get_val(r, cda) and get_val(r, cdr)), ("", ""))

    for d_row in departs:
        dep = get_val(d_row, cc)
        if not dep:
            continue
        cur_a, cur_r = def_a, def_r
        for a_row in destinations:
            arr = get_val(a_row, cc)
            if not arr:
                continue
            cur_a, cur_r = get_val(a_row, cda) or cur_a, get_val(a_row, cdr) or cur_r
            dt_a, dt_r = parse_dt(cur_a), parse_dt(cur_r)
            if not dt_a or not dt_r:
                continue
            cd = (re.search(r"\[([A-Z]{3})\]", dep) or [None, dep[:3].upper()])[1]
            ca = (re.search(r"\[([A-Z]{3})\]", arr) or [None, arr[:3].upper()])[1]
            png = os.path.join(rep, f"{date_jour}_{cd}_{ca}_aller-{dt_a.strftime('%Y-%m-%d')}.png")
            dt_af, dt_rf = dt_a + timedelta(days=3), dt_r + timedelta(days=3)
            info_d = f"{dt_a.strftime('%d/%m/%Y')} au {dt_af.strftime('%d/%m/%Y')} / {dt_r.strftime('%d/%m/%Y')} au {dt_rf.strftime('%d/%m/%Y')}"
            px_min, da_ret, dr_ret, comp_ret, ag_ret = "Non trouvé", "", "", "", ""

            for tent in range(2):
                br = p.chromium.launch(headless=True)
                ctx = br.new_context(viewport={"width": 1280, "height": 1600}, user_agent="Mozilla/5.0 Chrome/131.0.0.0")
                page = ctx.new_page()
                try:
                    page.goto("https://www.flexivol.fr/", wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(2000)
                    fermer_popups(page)
                    ar = page.locator("text='Aller-retour'").first
                    if ar.count() > 0 and ar.is_visible():
                        ar.click(force=True)
                    remplir_aero(page, False, cd, dep.split(",")[0].strip())
                    fermer_popups(page)
                    remplir_aero(page, True, ca, arr.split(",")[0].strip())
                    fermer_popups(page)
                    if f"[{cd}]" not in (champ_aero(page, False).input_value() or "") or f"[{ca}]" not in (champ_aero(page, True).input_value() or ""):
                        if tent < 1:
                            continue
                    activer_flex(page)
                    fixer_dates_jqui(page, dt_a, dt_af, dt_r, dt_rf)
                    elargir_duree(page)
                    if page.locator("#date_flight_1").input_value() != dt_a.strftime("%d/%m/%Y"):
                        if tent < 1:
                            continue
                        page.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1280, "height": 900})
                        px_min = "Erreur calendrier"
                        break
                    nb_p = len(ctx.pages)
                    page.locator("button:has-text('Comparer les prix'):visible, button:has-text('Comparer'):visible").first.click(force=True)
                    page.wait_for_timeout(4000)
                    if len(ctx.pages) > nb_p:
                        page = ctx.pages[-1]
                        page.wait_for_load_state("domcontentloaded", timeout=30000)
                    page.wait_for_selector("table td", timeout=30000)
                    page.wait_for_timeout(12000)
                    best = lire_grille(page, str(dt_a.year), str(dt_r.year))
                    h_clip = 1520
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
                    if tent < 1:
                        continue
                    try:
                        page.screenshot(path=png, clip={"x": 0, "y": 0, "width": 1280, "height": 1520})
                    except Exception:
                        pass
                    px_min = f"Erreur: {str(e)[:45]}"
                    break
                finally:
                    ctx.close()
                    br.close()
            requests.post(WEBHOOK_URL, json={"token": TOKEN, "row": [date_jour, dep, arr, info_d, px_min, da_ret, dr_ret, comp_ret, ag_ret]}, timeout=30)
            time.sleep(5)
