#!/usr/bin/env python3
"""Controlli della velocità programmati dalla Polizia Stradale nella settimana (un PDF per regione, aggiornati il lunedì).
Scrive ../out/controlli.json. Se il sito non risponde scrive un elenco vuoto con il motivo: l'app lo mostra e non si rompe."""
import datetime, json, pathlib, re, subprocess, sys, time, urllib.request

BASE = "https://www.poliziadistato.it"
PAGINA = BASE + "/articolo/175"
NOTI = {  # percorsi noti a dicembre 2026: se la pagina della Polizia ne indica altri, valgono quelli
    "Piemonte": "/statics/66/piemonte.pdf", "Valle d'Aosta": "/statics/65/valle_d_aosta.pdf", "Lombardia": "/statics/02/lombardia.pdf",
    "Trentino-Alto Adige": "/statics/05/trentino.pdf", "Veneto": "/statics/17/veneto.pdf", "Friuli-Venezia Giulia": "/statics/18/friuli.pdf",
    "Liguria": "/statics/36/liguria.pdf", "Emilia-Romagna": "/statics/51/emilia.pdf", "Toscana": "/statics/87/toscana.pdf",
    "Umbria": "/statics/56/umbria.pdf", "Marche": "/statics/62/marche.pdf", "Lazio": "/statics/14/lazio.pdf", "Abruzzo": "/statics/96/abruzzo.pdf",
    "Molise": "/statics/21/molise.pdf", "Campania": "/statics/33/campania.pdf", "Puglia": "/statics/28/puglia.pdf",
    "Basilicata": "/statics/17/basilicata.pdf", "Calabria": "/statics/07/calabria.pdf", "Sicilia": "/statics/57/sicilia.pdf",
    "Sardegna": "/statics/40/sardegna.pdf",
}
NOMI = {"valle_d_aosta": "Valle d'Aosta", "trentino": "Trentino-Alto Adige", "friuli": "Friuli-Venezia Giulia", "emilia": "Emilia-Romagna"}
MESI = {m: i + 1 for i, m in enumerate("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())}
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Verdetto-dati/1.0"}
WORK = pathlib.Path("controlli"); WORK.mkdir(exist_ok=True)

def scarica(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()

def pdf_regioni():
    """Elenco dei PDF dalla pagina della Polizia; se non è leggibile, i percorsi noti."""
    try:
        html = scarica(PAGINA).decode("utf-8", "replace")
        trovati = {}
        for p in re.findall(r'href="(/statics/\d+/([a-z_]+)\.pdf)"', html):
            nome = NOMI.get(p[1], p[1].replace("_", " ").title())
            trovati[nome] = p[0]
        if len(trovati) >= 15:
            return trovati
    except Exception as e:
        print("  pagina della Polizia non leggibile:", e)
    return NOTI

RX_DATA = re.compile(r"(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)?['’]?\s*(\d{1,2})\s*(?:/|\s)\s*(\d{1,2}|"
                     + "|".join(MESI) + r")(?:\s*(?:/|\s)\s*(\d{4}))?", re.I)
RX_PROV = re.compile(r"\(([A-Z]{2})\)")
RX_STRADA = re.compile(r"\b(A\s?\d{1,2}(?:\s?(?:dir|bis|var)\b)?|R[AM]\s?\d{1,2}|SS\s?\d{1,3}(?:\s?(?:dir|bis|var)\b)?|S\.?S\.?\s?\d{1,3}|SR\s?\d{1,3}|SP\s?\d{1,3}|"
                       r"E\s?\d{2}|T\s?\d)\b", re.I)

def data_da(m, oggi):
    g = int(m.group(1)); me = m.group(2).lower()
    me = MESI.get(me, None) if not me.isdigit() else int(me)
    if not me or not (1 <= g <= 31 and 1 <= me <= 12): return None
    a = int(m.group(3)) if m.group(3) else oggi.year
    if not m.group(3) and me == 1 and oggi.month == 12: a += 1  # settimana a cavallo d'anno
    try: return datetime.date(a, me, g)
    except ValueError: return None

def analizza(testo, regione, oggi):
    out, giorno = [], None
    for riga in testo.splitlines():
        r = " ".join(riga.split())
        if not r: continue
        md = RX_DATA.search(r)
        mp = RX_PROV.search(r)
        if md and re.search(r"luned|marted|mercoled|gioved|venerd|sabato|domenica|\d{1,2}/\d{1,2}", r, re.I):
            d = data_da(md, oggi)
            if d and abs((d - oggi).days) <= 10:
                giorno = d
                r = (r[:md.start()] + r[md.end():]).strip(" -:;,")
        if not mp or giorno is None: continue
        prov = mp.group(1)
        desc = RX_PROV.sub("", r).strip(" -:;,")
        ms = RX_STRADA.search(desc)
        ref = re.sub(r"\s+|\.", "", ms.group(1)).upper() if ms else ""
        out.append({"data": giorno.isoformat(), "regione": regione, "provincia": prov, "ref": ref, "strada": desc[:120]})
    return out

def main():
    oggi = datetime.date.today()
    risultato = {"generato": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fonte": PAGINA, "controlli": [], "errori": []}
    for regione, percorso in sorted(pdf_regioni().items()):
        url = BASE + percorso
        try:
            f = WORK / (percorso.rsplit("/", 1)[1])
            f.write_bytes(scarica(url))
            testo = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True, check=True).stdout
            righe = analizza(testo, regione, oggi)
            print(f"  {regione}: {len(righe)} controlli")
            risultato["controlli"] += righe
        except Exception as e:
            print(f"  {regione}: non disponibile ({e})")
            risultato["errori"].append(f"{regione}: {e}")
        time.sleep(1)
    date = sorted({c["data"] for c in risultato["controlli"]})
    risultato["dal"], risultato["al"] = (date[0], date[-1]) if date else ("", "")
    out = pathlib.Path("../out"); out.mkdir(exist_ok=True)
    (out / "controlli.json").write_text(json.dumps(risultato, ensure_ascii=False, indent=0))
    print(f"controlli mobili: {len(risultato['controlli'])} dal {risultato['dal']} al {risultato['al']}, errori {len(risultato['errori'])}")

if __name__ == "__main__":
    main()
