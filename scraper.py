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
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12
}

JS_BEST_CELL = (
    "([anneeAller, anneeRetour]) => {"
    "  const table = document.querySelector('table');"
    "  if (!table) return null;"
    "  const rows = Array.from(table.querySelectorAll('tr'));"
    "  let colHeaders = [];"
    "  let headerRowIndex = -1;"
    "  rows.forEach((tr, rIdx) => {"
    "    const textes = Array.from(tr.querySelectorAll('th, td')).map(c => c.innerText.trim());"
    "    if (headerRowIndex === -1 && textes.filter(t => /^\\d{2}\\/\\d{2}$/.test(t)).length >= 2) {"
    "      colHeaders = textes;"
    "      headerRowIndex = rIdx;"
    "    }"
    "  });"
    "  let best = null;"
    "  rows.forEach((tr, rIdx) => {"
    "    if (rIdx <= headerRowIndex) return;"
    "    const cells = Array.from(tr.querySelectorAll('th, td'));"
    "    let dateRetourCell = '';"
    "    let offsetCol = 0;"
    "    for (let c = 0; c < cells.length; c++) {"
    "      const txt = cells[c].innerText.trim();"
    "      if (/^\\d{2}\\/\\d{2}$/.test(txt)) {"
    "        dateRetourCell = txt;"
    "        offsetCol = (c === 1 && colHeaders[0] === '') ? -1 : 0;"
    "        break;"
    "      }"
    "    }"
    "    cells.forEach((cell, cIdx) => {"
    "      const txt = cell.innerText.trim();"
    "      if (!txt.includes('€')) return;"
    "      const chiffres = txt.split(',')[0].replace(/\\D/g, '');"
    "      if (!chiffres) return;"
    "      const prix = parseInt(chiffres, 10);"
    "      if (prix <= 20) return;"
    "      const dateAllerCell = (colHeaders[cIdx + offsetCol] || '').trim();"
    "      if (!best || prix < best.prix) {"
    "        best = {"
    "          prix: prix,"
    "          rowIndex: rIdx,"
    "          cellIndex: cIdx,"
    "          dateAller: /^\\d{2}\\/\\d{2}$/.test(dateAllerCell) ? dateAllerCell + '/' + anneeAller : '',"
    "          dateRetour: /^\\d{2}\\/\\d{2}$/.test(dateRetourCell) ? dateRetourCell + '/' + anneeRetour : ''"
    "        };"
    "      }"
    "    });"
    "  });"
    "  return best;"
    "}"
)

JS_EXTRACT_OFFER = (
    "() => {"
    "  let agence = '';"
    "  let compagnie = '';"
    "  let zoneDepartY = 880;"
    "  const bandeauDetails = Array.from(document.querySelectorAll('div, h2, h3, p, span, button'))"
    "    .find(el => el.innerText && el.innerText.trim() === 'Détails des résultats');"
    "  if (bandeauDetails) {"
    "    zoneDepartY = Math.ceil(bandeauDetails.getBoundingClientRect().bottom + window.scrollY);"
    "  } else {"
    "    const table = document.querySelector('table');"
    "    if (table) zoneDepartY = Math.ceil(table.getBoundingClientRect().bottom + window.scrollY + 50);"
    "  }"
    "  let clipHeight = zoneDepartY + 450;"
    "  const prixSousDetails = Array.from(document.querySelectorAll('div, span, p, strong, b, a, button'))"
    "    .filter(el => {"
    "      const r = el.getBoundingClientRect();"
    "      const y = r.top + window.scrollY;"
    "      const txt = el.innerText.trim();"
    "      return y > zoneDepartY && r.height > 8 && r.height < 100 && /\\d[\\d\\s.,]*€/.test(txt) && txt.length < 30;"
    "    });"
    "  let carte = null;"
    "  if (prixSousDetails.length > 0) {"
    "    let parent = prixSousDetails[0].parentElement;"
    "    for (let i = 0; i < 10 && parent; i++) {"
    "      const r = parent.getBoundingClientRect();"
    "      const txt = parent.innerText || '';"
    "      if (r.height >= 100 && r.height <= 650 && r.width >= 500 && /\\d{2}:\\d{2}/.test(txt)) {"
    "        carte = parent;"
    "        break;"
    "      }"
    "      parent = parent.parentElement;"
    "    }"
    "  }"
    "  if (!carte) {"
    "    const blocsHoraires = Array.from(document.querySelectorAll('div, section, article'))"
    "      .filter(el => {"
    "        const r = el.getBoundingClientRect();"
    "        const y = r.top + window.scrollY;"
    "        const txt = el.innerText || '';"
    "        return y > zoneDepartY && r.height >= 100 && r.height <= 650 && r.width >= 500 && /\\d{2}:\\d{2}/.test(txt) && txt.includes('€');"
    "      });"
    "    if (blocsHoraires.length > 0) carte = blocsHoraires[blocsHoraires.length - 1];"
    "  }"
    "  if (carte) {"
    "    clipHeight = Math.ceil(carte.getBoundingClientRect().bottom + window.scrollY + 25);"
    "    const texteCarte = carte.innerText || '';"
    "    const imgs = Array.from(carte.querySelectorAll('img'));"
    "    const imgIndices = imgs.map(im => {"
    "      const rawAlt = (im.alt || im.title || '').trim();"
    "      const srcFile = (im.src || '').split('/').pop().split('?')[0].replace(/\\.[a-z0-9]+$/i, '');"
    "      return { alt: rawAlt, file: srcFile };"
    "    });"
    "    const agencesMap = ["
    "      ['Opodo', /opodo/i], ['Expedia', /expedia/i], ['eDreams', /edreams/i], ['Go Voyages', /go\\s?voyages/i],"
    "      ['Lastminute', /lastminute/i], ['Bourse des Vols', /bdv|bourse/i], ['Kiwi.com', /kiwi/i], ['Mytrip', /mytrip/i],"
    "      ['Gotogate', /gotogate/i], ['Trip.com', /trip\\.com|tripcom|ctrip/i], ['Travelgenio', /travelgenio/i],"
    "      ['Bravofly', /bravofly/i], ['Kayak', /kayak/i], ['BudgetAir', /budgetair/i], ['Vayama', /vayama/i],"
    "      ['Flightnetwork', /flightnetwork/i], ['Ulysse', /ulysse/i], ['MisterFly', /misterfly/i],"
    "      ['Promovacances', /promovacances/i], ['Carrefour Voyages', /carrefour/i], ['Booking.com', /booking/i],"
    "      ['Skyscanner', /skyscanner/i], ['Air France', /airfrance|air-france/i], ['Lufthansa', /lufthansa/i],"
    "      ['KLM', /klm/i], ['Iberia', /iberia/i], ['TAP Air Portugal', /flytap|tap/i]"
    "    ];"
    "    for (const [nomAg, rx] of agencesMap) {"
    "      if (rx.test(texteCarte) || imgIndices.some(x => rx.test(x.alt) || rx.test(x.file))) {"
    "        agence = nomAg;"
    "        break;"
    "      }"
    "    }"
    "    if (!agence) {"
    "      const firstValid = imgIndices.find(x => x.alt && x.alt.length > 1 && x.alt.length < 40 && !/logo|icon|flèche|arrow|avion|plane|bagage/i.test(x.alt));"
    "      if (firstValid) agence = firstValid.alt;"
    "    }"
    "    const iataMap = {"
    "      'AF': 'Air France', 'KL': 'KLM', 'LH': 'Lufthansa', 'BA': 'British Airways', 'IB': 'Iberia',"
    "      'TP': 'TAP Air Portugal', 'TK': 'Turkish Airlines', 'EK': 'Emirates', 'QR': 'Qatar Airways',"
    "      'LX': 'SWISS', 'OS': 'Austrian Airlines', 'SN': 'Brussels Airlines', 'AZ': 'ITA Airways',"
    "      'UX': 'Air Europa', 'VY': 'Vueling', 'U2': 'easyJet', 'FR': 'Ryanair', 'TO': 'Transavia',"
    "      'AV': 'Avianca', 'LA': 'LATAM', 'CM': 'Copa Airlines', 'AM': 'Aeromexico', 'AC': 'Air Canada',"
    "      'DL': 'Delta Air Lines', 'UA': 'United Airlines', 'AA': 'American Airlines', 'NH': 'ANA',"
    "      'JL': 'Japan Airlines', 'KE': 'Korean Air', 'OZ': 'Asiana Airlines', 'CX': 'Cathay Pacific',"
    "      'SQ': 'Singapore Airlines', 'EY': 'Etihad Airways', 'AY': 'Finnair', 'SK': 'SAS', 'LO': 'LOT',"
    "      'EI': 'Aer Lingus', 'FI': 'Icelandair', 'CA': 'Air China', 'MU': 'China Eastern', 'CZ': 'China Southern',"
    "      'BR': 'EVA Air', 'CI': 'China Airlines', 'ET': 'Ethiopian Airlines', 'AT': 'Royal Air Maroc', 'TU': 'Tunisair'"
    "    };"
    "    const compagnies = [];"
    "    for (const item of imgIndices) {"
    "      if (item.alt && item.alt.length > 1 && item.alt.length < 45 && !/logo|icon|flèche|arrow|avion|plane|bagage/i.test(item.alt)) {"
    "        if (!agence || !item.alt.toLowerCase().includes(agence.toLowerCase())) {"
    "          if (!compagnies.includes(item.alt)) compagnies.push(item.alt);"
    "        }"
    "      }"
    "      const codeMatch = item.file.toUpperCase().match(/(?:^|[_-])([A-Z0-9]{2})(?:$|[_-])/);"
    "      if (codeMatch && iataMap[codeMatch[1]]) {"
    "        const nomComp = iataMap[codeMatch[1]];"
    "        if (!compagnies.includes(nomComp)) compagnies.push(nomComp);"
    "      }"
    "    }"
    "    if (compagnies.length === 0) {"
    "      const lignes = texteCarte.split('\\n').map(l => l.trim()).filter(Boolean);"
    "      for (const l of lignes) {"
    "        if (agence && l.toLowerCase() === agence.toLowerCase()) continue;"
    "        if (/(Airlines|Airways|Air |Lufthansa|KLM|British|Emirates|Qatar|Turkish|Swiss|Iberia|ITA|ANA|JAL|Japan|Korean|Cathay|Singapore|Etihad|Delta|United|American|Finnair|SAS|TAP|LOT|Austrian|Brussels|Vueling|easyJet|Ryanair|Transavia|Avianca|LATAM|Copa|Aeromexico|Aer Lingus|Icelandair|Air Canada|Air China|China Eastern|China Southern|EVA Air|Asiana)/i.test(l) && l.length < 45) {"
    "          if (!compagnies.includes(l)) compagnies.push(l);"
    "        }"
    "      }"
    "    }"
    "    compagnie = compagnies.join(' / ');"
    "  }"
    "  const maxPageHeight = Math.max(document.body.scrollHeight, document.documentElement.scrollHeight);"
    "  return { compagnie, agence, clipHeight: Math.min(clipHeight, maxPageHeight) };"
    "}"
)


def creer_session(p):
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        viewport={"width": 1280, "height": 1400},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    return browser, context, page


def fermer_cookies(page):
    for texte_bouton in ["Tout accepter", "Accepter", "Accepter & Fermer", "Continuer sans accepter"]:
        btn = page.get_by_role("button", name=texte_bouton, exact=False)
        if btn.count() > 0 and btn.first.is_visible():
            btn.first.click(force=True)
            page.wait_for_timeout(600)
            break


def selectionner_plage_calendrier(page, index_champ, dt_debut, dt_fin):
    """Ouvre le calendrier jQuery UI du champ de date et clique sur le début puis la fin de plage."""
    champ = page.locator("input[placeholder*='→'], input[value*='→']").nth(index_champ)
    if champ.count() == 0:
        champ = page.locator("input:visible").nth(2 + index_champ)
    champ.click(force=True)
    page.wait_for_selector(".ui-datepicker-calendar:visible", timeout=10000)

    for dt_cible in [dt_debut, dt_fin]:
        for _ in range(24):
            mois_txt = page.locator(".ui-datepicker-month:visible").first.inner_text().strip().lower()
            annee_txt = page.locator(".ui-datepicker-year:visible").first.inner_text().strip()
            mois_num = MOIS_FR.get(mois_txt, 0)
            annee_num = int(re.sub(r"\\D", "", annee_txt) or "0")

            if mois_num == dt_cible.month and annee_num == dt_cible.year:
                break

            if (annee_num, mois_num) < (dt_cible.year, dt_cible.month):
                page.locator(".ui-datepicker-next:visible").first.click(force=True)
            else:
                page.locator(".ui-datepicker-prev:visible").first.click(force=True)
            page.wait_for_timeout(250)

        jour_cell = page.locator(
            f".ui-datepicker-calendar:visible td[data-month='{dt_cible.month - 1}'][data-year='{dt_cible.year}'] a:text-is('{dt_cible.day}')"
        )
        if jour_cell.count() == 0:
            jour_cell = page.locator(f".ui-datepicker-calendar:visible td a:text-is('{dt_cible.day}')")
        jour_cell.first.click(force=True)
        page.wait_for_timeout(400)


with sync_playwright() as p:
    derniere_date_aller = ""
    derniere_date_retour = ""
    for row in destinations:
        da = str(row.get("Date_Aller", ""))[:10].strip()
        dr = str(row.get("Date_Retour", ""))[:10].strip()
        if da and dr:
            derniere_date_aller = da
            derniere_date_retour = dr
            break

    for dep_row in departs:
        dep = str(dep_row.get("Code", "")).strip()
        if not dep:
            continue

        d_aller_courante = derniere_date_aller
        d_retour_courante = derniere_date_retour

        for dest_row in destinations:
            arr = str(dest_row.get("Code", "")).strip()
            if not arr:
                continue

            da_ligne = str(dest_row.get("Date_Aller", ""))[:10].strip()
            dr_ligne = str(dest_row.get("Date_Retour", ""))[:10].strip()
            if da_ligne:
                d_aller_courante = da_ligne
            if dr_ligne:
                d_retour_courante = dr_ligne

            d_aller_iso = d_aller_courante
            d_retour_iso = d_retour_courante
            if not d_aller_iso or not d_retour_iso:
                continue

            code_dep_court = re.search(r"\[([A-Z]{3})\]", dep)
            code_dep_court = code_dep_court.group(1) if code_dep_court else re.sub(r"[^A-Za-z0-9]", "", dep)[:6]
            code_arr_court = re.search(r"\[([A-Z]{3})\]", arr)
            code_arr_court = code_arr_court.group(1) if code_arr_court else re.sub(r"[^A-Za-z0-9]", "", arr)[:6]

            texte_saisie_dep = f"{dep.split(',')[0].strip()} {code_dep_court}" if re.search(r"\[([A-Z]{3})\]", dep) else dep
            texte_saisie_arr = f"{arr.split(',')[0].strip()} {code_arr_court}" if re.search(r"\[([A-Z]{3})\]", arr) else arr

            nom_fichier_capture = f"{date_jour}_{code_dep_court}_{code_arr_court}_aller-{d_aller_iso}.png"
            chemin_capture = os.path.join(dossier_captures, nom_fichier_capture)

            dt_aller_debut = datetime.strptime(d_aller_iso, "%Y-%m-%d")
            dt_aller_fin = dt_aller_debut + timedelta(days=3)
            dt_retour_debut = datetime.strptime(d_retour_iso, "%Y-%m-%d")
            dt_retour_fin = dt_retour_debut + timedelta(days=3)

            d_aller_debut_fr = dt_aller_debut.strftime("%d/%m/%Y")
            d_aller_fin_fr = dt_aller_fin.strftime("%d/%m/%Y")
            d_retour_debut_fr = dt_retour_debut.strftime("%d/%m/%Y")
            d_retour_fin_fr = dt_retour_fin.strftime("%d/%m/%Y")

            prix_min = "Non trouvé"
            date_aller_retenue = ""
            date_retour_retenue = ""
            compagnie_retenue = ""
            agence_retenue = ""
            info_dates = f"{d_aller_debut_fr} au {d_aller_fin_fr} / {d_retour_debut_fr} au {d_retour_fin_fr}"

            for tentative in range(4):
                browser, context, page = creer_session(p)
                try:
                    page.goto("https://www.flexivol.fr/", wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    fermer_cookies(page)

                    # 1. Saisie du départ
                    champ_depart = page.locator("input:visible").nth(0)
                    champ_depart.click(force=True)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    champ_depart.type(texte_saisie_dep, delay=50)
                    page.wait_for_timeout(1200)
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(500)

                    # 2. Saisie de la destination
                    champ_arrivee = page.locator("input:visible").nth(1)
                    champ_arrivee.click(force=True)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    champ_arrivee.type(texte_saisie_arr, delay=50)
                    page.wait_for_timeout(1200)
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(600)

                    if code_arr_court not in champ_arrivee.input_value():
                        if tentative < 3:
                            time.sleep(4)
                            continue

                    # 3. Vérifier que les deux interrupteurs "Dates flexibles" sont activés
                    toggles = page.locator("input[type='checkbox']")
                    for idx_t in range(min(2, toggles.count())):
                        if not toggles.nth(idx_t).is_checked():
                            toggles.nth(idx_t).click(force=True)
                            page.wait_for_timeout(400)

                    # 4. Sélection des plages de dates dans le calendrier jQuery UI
                    selectionner_plage_calendrier(page, 0, dt_aller_debut, dt_aller_fin)
                    page.wait_for_timeout(400)
                    selectionner_plage_calendrier(page, 1, dt_retour_debut, dt_retour_fin)
                    page.wait_for_timeout(600)

                    # 5. Clic sur "Comparer les prix"
                    bouton_recherche = page.locator(
                        "button:has-text('Comparer les prix'):visible, button:has-text('Comparer'):visible, button[type='submit']:visible"
                    ).first
                    nb_pages_avant = len(context.pages)
                    bouton_recherche.click(force=True)
                    page.wait_for_timeout(4000)

                    if len(context.pages) > nb_pages_avant:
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

                    best = page.evaluate(JS_BEST_CELL, [str(dt_aller_debut.year), str(dt_retour_debut.year)])
                    hauteur_clip = 1350

                    if best:
                        prix_min = f"{best['prix']} €"
                        date_aller_retenue = best.get("dateAller", "")
                        date_retour_retenue = best.get("dateRetour", "")

                        cellule = page.locator("table tr").nth(best["rowIndex"]).locator("th, td").nth(best["cellIndex"])
                        cellule.scroll_into_view_if_needed()
                        cellule.click(force=True)
                        page.wait_for_timeout(5000)

                        bandeau = page.locator("text='Détails des résultats'").first
                        if bandeau.count() > 0:
                            bandeau.scroll_into_view_if_needed()
                            page.wait_for_timeout(500)
                            a_des_horaires = page.evaluate(
                                "() => {"
                                "  const b = Array.from(document.querySelectorAll('div, h2, h3, p, span, button')).find(el => el.innerText && el.innerText.trim() === 'Détails des résultats');"
                                "  if (!b) return false;"
                                "  const y = b.getBoundingClientRect().bottom + window.scrollY;"
                                "  return Array.from(document.querySelectorAll('div, span')).some(el => (el.getBoundingClientRect().top + window.scrollY) > y && /\\d{2}:\\d{2}/.test(el.innerText || ''));"
                                "}"
                            )
                            if not a_des_horaires:
                                bandeau.click(force=True)
                                page.wait_for_timeout(4000)

                        page.evaluate(
                            "async () => {"
                            "  for (let y = 0; y <= 1400; y += 350) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 400)); }"
                            "  window.scrollTo(0, 0);"
                            "}"
                        )
                        page.wait_for_timeout(2000)

                        offre = page.evaluate(JS_EXTRACT_OFFER)
                        compagnie_retenue = offre.get("compagnie", "")
                        agence_retenue = offre.get("agence", "")
                        hauteur_clip = offre.get("clipHeight", 1350)

                    page.screenshot(
                        path=chemin_capture,
                        clip={"x": 0, "y": 0, "width": 1280, "height": hauteur_clip},
                        animations="disabled"
                    )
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
                "row": [
                    date_jour,
                    dep,
                    arr,
                    info_dates,
                    prix_min,
                    date_aller_retenue,
                    date_retour_retenue,
                    compagnie_retenue,
                    agence_retenue
                ]
            }, timeout=30)
            time.sleep(10)
