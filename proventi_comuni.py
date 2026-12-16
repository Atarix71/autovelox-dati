#!/usr/bin/env python3
"""Quanto incassa ogni Comune dalle multe per eccesso di velocità: rendiconti ex art. 142, comma 12-quater, CdS
pubblicati dal Ministero dell'Interno (Finanza locale). Scrive ../out/comuni.json.
Lento (migliaia di pagine): i risultati restano in cache (work/proventi_cache.json) e si scarica solo ciò che manca.
Va lanciato a mano o una volta al mese (i rendiconti escono entro il 31 maggio di ogni anno)."""
import collections, json, pathlib, re, sqlite3, subprocess, sys, time, urllib.parse, urllib.request

BASE = "https://finanzalocale.interno.gov.it"
INIZIO = BASE + "/apps/floc.php/in/cod/38"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Verdetto-dati/1.0"}
CACHE = pathlib.Path(__file__).resolve().parent / "proventi_cache.json"  # nel repository: la aggiorna il lavoro mensile
PAUSA = 0.6
MAX_PAGINE = int(sys.argv[1]) if len(sys.argv) > 1 else 40000  # 0 = solo dalla cache (build notturna)

def scarica(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return r.read()

def euro(s):
    return float(s.replace(".", "").replace(",", "."))

RX_VEL = re.compile(r"TOTALE\s+PROVENTI\s+VIOLAZIONI\s+LIMITI\s+MASSIMI\s+VELOCIT\S*\s+EX\s+ART\.?\s*142.*?€\s*([\d.]+,\d{2})", re.I | re.S)
RX_TOT = re.compile(r"TOTALE\s+PROVENTI\s+VIOLAZIONI\s+AL\s+CODICE\s+DELLA\s+STRADA\s*€\s*([\d.]+,\d{2})", re.I | re.S)
RX_ANNO = re.compile(r"Anno a cui si riferiscono i proventi:\s*(\d{4})", re.I)
RX_ENTE = re.compile(r"Ente selezionato:\s*·?\s*([^<(]+?)\s*\(([A-Z]{2})\)")

def main():
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {"enti": {}}
    enti = cache["enti"]           # codice_ente -> {nome, prov, anno, velocita, totale}
    visitate = set()
    coda = collections.deque([INIZIO])
    pagine = 0
    while coda and pagine < MAX_PAGINE:
        url = coda.popleft()
        if url in visitate: continue
        visitate.add(url)
        try:
            html = scarica(url).decode("utf-8", "replace"); pagine += 1
        except Exception as e:
            print("  ", url, e); continue
        time.sleep(PAUSA)
        m = re.search(r"codice_ente/(\d+)", url)
        if m and "violazioniCdS" in url:
            cod = m.group(1)
            me = RX_ENTE.search(re.sub(r"<[^>]+>", " · ", html))
            # il documento più recente (la pagina li elenca dal più nuovo)
            pdf = re.search(r'href="([^"]+)"[^>]*>[^<]*(?:Relazione|relazione)[^<]*anno\s+(\d{4})', html) or \
                  re.search(r'href="([^"]*(?:pdf|stampa|download)[^"]*)"', html, re.I)
            if pdf:
                anno = int(pdf.group(2)) if pdf.lastindex and pdf.lastindex >= 2 else 0
                if enti.get(cod, {}).get("anno", -1) >= anno and anno: continue
                try:
                    b = scarica(urllib.parse.urljoin(url, pdf.group(1))); time.sleep(PAUSA)
                    testo = subprocess.run(["pdftotext", "-layout", "-", "-"], input=b, capture_output=True, check=True).stdout.decode("utf-8", "replace")
                    v, t, a = RX_VEL.search(testo), RX_TOT.search(testo), RX_ANNO.search(testo)
                    enti[cod] = {"nome": me.group(1).strip().title() if me else "", "prov": me.group(2) if me else "",
                                 "anno": int(a.group(1)) if a else anno, "velocita": euro(v.group(1)) if v else 0.0,
                                 "totale": euro(t.group(1)) if t else 0.0}
                    print(f"  {enti[cod]['nome']} ({enti[cod]['prov']}) {enti[cod]['anno']}: velocità {enti[cod]['velocita']:,.0f} €")
                except Exception as e:
                    print("   pdf", cod, e)
            continue
        for h in re.findall(r'href="([^"#]+)"', html):
            u = urllib.parse.urljoin(url, h)
            if u.startswith(BASE) and ("/cod/38" in u or "violazioniCdS" in u) and u not in visitate:
                coda.append(u)
        if pagine % 50 == 0:
            CACHE.write_text(json.dumps({"enti": enti}, ensure_ascii=False))
    if pagine: CACHE.write_text(json.dumps({"enti": enti}, ensure_ascii=False))
    # postazioni fisse per comune, dal database dell'app
    post = collections.Counter()
    if pathlib.Path("velox.db").exists():
        for (c,) in sqlite3.connect("velox.db").execute("select comune from postazioni"):
            post[(c or "").strip().lower()] += 1
    righe = []
    for cod, e in enti.items():
        if not e.get("velocita"): continue
        n = post.get(e["nome"].lower(), 0)
        righe.append({"codice": cod, "comune": e["nome"], "prov": e["prov"], "anno": e["anno"], "velocita": round(e["velocita"]),
                      "totale": round(e.get("totale", 0)), "postazioni": n, "per_postazione": round(e["velocita"] / n) if n else None})
    righe.sort(key=lambda r: -r["velocita"])
    out = pathlib.Path("../out"); out.mkdir(exist_ok=True)
    (out / "comuni.json").write_text(json.dumps({"fonte": "Ministero dell'Interno, rendiconti art. 142 c. 12-quater CdS", "comuni": righe},
                                                ensure_ascii=False, indent=0))
    print(f"proventi: {len(righe)} enti con incassi da autovelox, pagine lette {pagine}")

if __name__ == "__main__":
    main()
