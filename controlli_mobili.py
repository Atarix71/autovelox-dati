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

# Formato dei PDF (dicembre 2026), una riga per controllo, la data su una riga a sé:
#   15/12/2026
#       Strada Statale            SS / 148 via Pontina                                      LT
#                                 A / A18                                                   ME
RX_GIORNO = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$")
RX_RIGA = re.compile(r"^\s*(?:[A-Za-zÀ-ü ]+?\s{2,})?(A|SS|SR|SP|SC|RA|T|NSA)\s*/\s*(.+?)\s{2,}([A-Z]{2})\s*$", re.I)

def ref_da(classe, resto):
    """'A', 'A18' -> A18; 'SS', 'SS 114' -> SS114; 'A', '01 Milano-Napoli' -> A1."""
    classe = classe.upper()
    resto = re.sub(r"^" + classe + r"\s*", "", resto.strip(), flags=re.I)
    m = re.match(r"(\d{1,3})\b", resto)
    return (classe.upper() + str(int(m.group(1)))) if m else classe.upper(), resto

def analizza(testo, regione, oggi):
    out, giorno = [], None
    for riga in testo.splitlines():
        md = RX_GIORNO.match(riga)
        if md:
            try:
                giorno = datetime.date(int(md.group(3)), int(md.group(2)), int(md.group(1)))
            except ValueError:
                giorno = None
            continue
        mr = RX_RIGA.match(riga)
        if not mr or giorno is None: continue
        ref, resto = ref_da(mr.group(1), mr.group(2))
        nome = re.sub(r"^\d{1,3}\s*", "", resto).strip(" -")
        out.append({"data": giorno.isoformat(), "regione": regione, "provincia": mr.group(3).upper(), "ref": ref,
                    "strada": f"{ref} {nome}".strip()[:120]})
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
