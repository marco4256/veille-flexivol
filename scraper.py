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


def parser_date(valeur):
    s = str(valeur or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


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
    "      const codeMatch = item.file.toUpperCase().match(/(?:^|[_-])([A-Z0-9]{
