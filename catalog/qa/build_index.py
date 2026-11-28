"""Build a local search index (SQLite FTS5, no embeddings, no cost) from ../norms.jsonl."""
import json,re,sqlite3,os,sys
HERE=os.path.dirname(os.path.abspath(__file__))
DATA=os.path.join(HERE,"..","data");db=sqlite3.connect(f"{DATA}/index.db");db.executescript("""
DROP TABLE IF EXISTS chunks;DROP TABLE IF EXISTS meta;
CREATE VIRTUAL TABLE chunks USING fts5(body, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE meta(rowid INTEGER PRIMARY KEY, ibge TEXT, town TEXT, label TEXT, year INT, status TEXT, source_url TEXT, text_status TEXT, topics TEXT, amended_by TEXT, kind TEXT, article TEXT, naming INT DEFAULT 0, is_base INT DEFAULT 0);
""")
import csv
# Laws that name streets, transfer land or hand out titles: never useful as an answer to a rules question
NAMING=re.compile(r"^\s*(denomin|d[áa](-se)? (o )?nome|desafeta|autoriza|reconhece|declara|concede|outorga (o )?(t[ií]tulo|medalha|diploma)|abre cr[ée]dito|institui o dia|institui a semana)",re.I)
# Base laws per town (Plano Diretor, land use, building code) as picked in key_laws.csv
BASE=set()
try:
    for r in csv.DictReader(open(os.path.join(HERE,"..","key_laws.csv"),encoding="utf-8")):
        if r["role"]=="base_or_standalone" and r["category"] in ("plano_diretor","uso_ocupacao_parcelamento_solo","codigo_obras_edificacoes"):
            BASE.add((r["ibge"],re.sub(r"\D","",r["number"] or ""),str(r["year"])))
except OSError: pass
def split(text,max_chars=1800):
    parts=re.split(r"(?=\bArt\.?\s?\d+[ºo°]?[\s\-.])",text)
    out=[];cur=""
    for p in parts:
        if len(cur)+len(p)>max_chars and cur: out.append(cur);cur=""
        cur+=p
        while len(cur)>max_chars*1.6: out.append(cur[:max_chars]);cur=cur[max_chars:]
    if cur.strip(): out.append(cur)
    return out
n=0;rid=0
import gzip
_f=f"{DATA}/norms.jsonl"
for l in (open(_f,encoding="utf-8") if os.path.exists(_f) else gzip.open(os.path.join(HERE,"..","norms.jsonl.gz"),"rt",encoding="utf-8")):
    r=json.loads(l);label=f"{r['type_label']} nº {r['number']}/{r['year']}"
    src=r["sources"][0];ab="; ".join(a["by"]+(" (parcial)" if a["partial"] else "")+f" [{a['action']}]" for a in r.get("affected_by",[]))
    texts=split(r["text"]) if r.get("text") else [r.get("ementa") or ""]
    for i,t in enumerate(texts):
        t=t.strip()
        if not t: continue
        rid+=1;head=f"{r['town']} {label} {r.get('ementa') or ''}"
        db.execute("INSERT INTO chunks(rowid,body) VALUES(?,?)",(rid,head+" "+t))
        m=re.match(r"Art\.?\s?(\d+)",t)
        db.execute("INSERT INTO meta VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,r["ibge"],r["town"],label,r["year"],r["status"],src["url"],src["text_status"],",".join(r["topics"]),ab,"text" if r.get("text") else "ementa_only",(m.group(1) if m else None),int(bool(NAMING.match(r.get("ementa") or ""))),int((r["ibge"],re.sub(r"\D","",r["number"] or ""),str(r["year"])) in BASE and bool(r.get("text")))))
        n+=1

# Extra sources not in norms.jsonl (Olinda pilot): flagged so the answer can warn about them
P=f"{DATA}/extra"
EXTRA=[("2609600","Olinda",f"{P}/lc13_2002_upenet_copy.json","Lei Complementar nº 13/2002 (Código de Obras) [CÓPIA NÃO OFICIAL, versão anterior a 2023]",2002,"needs_legal_review","https://www.upenet.com.br/concursos/24_Olinda/Complementos/C%C3%B3digo_de_Obras_do_Munic%C3%ADpio_de_Olinda.pdf","unofficial copy; amended by LC 61/2023 (art. 124-A) and LC 62/2023 (art. 176)","codigo_obras_edificacoes"),
       ("2609600","Olinda",f"{P}/1636_ocr.json","Lei Complementar nº 60/2022 (altera arts. 269, 271 e revoga art. 272 do Plano Diretor)",2022,"in_force_unverified","https://sapl.olinda.pe.leg.br/norma/1636","OCR (noisy)","plano_diretor")]
for ib,town,path,label,year,status,url,tstat,topic in EXTRA:
    if not os.path.exists(path): continue
    pages=json.load(open(path));txt=re.sub(r"\s+"," "," ".join(pages))
    for t in split(txt):
        rid+=1;db.execute("INSERT INTO chunks(rowid,body) VALUES(?,?)",(rid,f"{town} {label} {t}"))
        m=re.match(r"Art\.?\s?(\d+)",t.strip())
        db.execute("INSERT INTO meta VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,ib,town,label,year,status,url,tstat,topic,"","text",(m.group(1) if m else None),0,0));n+=1
print("base-law chunks:",db.execute("select count(*) from meta where is_base=1").fetchone()[0],"| naming-law chunks:",db.execute("select count(*) from meta where naming=1").fetchone()[0])
db.commit();print(n,"chunks indexed ->",f"{DATA}/index.db")
