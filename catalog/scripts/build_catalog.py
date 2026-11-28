import pathlib
REPO=pathlib.Path(__file__).resolve().parents[2];CAT=REPO/"catalog";DATA=CAT/"data"   # run scripts with cwd=catalog/data
import json,glob,re,csv,collections,os,unicodedata,sys
OUT=str(CAT);SC=str(DATA)
up=lambda s:unicodedata.normalize("NFC",s or "").upper()
cov=list(csv.DictReader(open(str(CAT/"coverage.csv"))))
towns={r["ibge_code"]:r["name"] for r in cov}
MONTHS={m:i for i,m in enumerate("JANEIRO FEVEREIRO MARÇO ABRIL MAIO JUNHO JULHO AGOSTO SETEMBRO OUTUBRO NOVEMBRO DEZEMBRO".split(),1)}
def family(t):
    t=up(t)
    if "COMPLEMENTAR" in t: return "LC"
    if "LEGISLATIVO" in t: return "DL"
    if "DECRETO" in t: return "DECRETO"
    if "LEI" in t: return "LEI"
    return None
def num_year(number,text_for_year=""):
    n=re.sub(r"\s+","",number or "");m=re.match(r"(\d[\d.]*)(?:[/\-,](\d{2,4}))?",n)
    if not m: return None,None
    num=int(m.group(1).replace(".","") or 0);y=m.group(2)
    if y: y=int(y);y=y+(1900 if y>=50 else 2000) if y<100 else y
    if not y:
        d=re.search(r"DE\s+(\d{1,2})[ºO°]?\s+DE\s+([A-ZÇÃ]+)\s+DE\s+(\d{4})",up(text_for_year))
        y=int(d.group(3)) if d else None
    return num,y
TOPICS=collections.OrderedDict([
 ("plano_diretor",r"PLANO DIRETOR"),
 ("uso_ocupacao_solo",r"USO,? (?:E )?OCUPA|ZONEAMENTO|PARCELAMENTO DO SOLO|LOTEAMENTO|SOLO URBANO|GABARITO|COEFICIENTE DE APROVEITAMENTO|TAXA DE OCUPA"),
 ("codigo_obras_edificacoes",r"C[ÓO]DIGO DE OBRAS|C[ÓO]DIGO DE EDIFICA|C[ÓO]DIGO DE POSTURAS|C[ÓO]DIGO URBAN|EDIFICA[ÇC][ÕO]ES|ALVAR[ÁA] DE CONSTRU|LICEN[ÇC]A DE CONSTRU|HABITE-?SE|OBRAS PARTICULARES"),
 ("instrumentos_urbanisticos",r"OUTORGA ONEROSA|IPTU PROGRESSIVO|IMPACTO DE VIZINHAN|ZONA ESPECIAL|\bZEIS\b|REGULARIZA[ÇC][ÃA]O FUNDI[ÁA]RIA|OPERA[ÇC][ÃA]O URBANA|PARCELAMENTO, EDIFICA"),
 ("licenciamento",r"LICENCIAMENTO (?:URBAN|AMBIENTAL)|LICEN[ÇC]A AMBIENTAL|ALVAR[ÁA] DE FUNCIONAMENTO"),
])
def topics(t):
    t=up(t);return [k for k,p in TOPICS.items() if re.search(p,t)]
ACT=r"(ALTERA|INTRODUZ ALTERA|MODIFICA|D[ÁA] NOVA REDA[ÇC][ÃA]O|ACRESCENTA|REVOGA|REVOGAM-SE|REGULAMENTA|ALTERAM)"
REF=re.compile(r"(LEI COMPLEMENTAR(?: MUNICIPAL)?|LEI ORDIN[ÁA]RIA|LEI MUNICIPAL|LEI|DECRETO(?: MUNICIPAL)?)\s*(?:N[ºO°.]{0,2}\s*)?(\d[\d.]*)\s*(?:/|-|,)?\s*(?:DE\s+(?:\d{1,2}[ºO°]?\s+DE\s+[A-ZÇÃ]+\s+DE\s+|\d{1,2}[./]\d{1,2}[./]))?(\d{2,4})?")
def relations(text,self_key):
    out=[];t=up(re.sub(r"\s+"," ",text))
    for m in REF.finditer(t):
        a=t[max(0,m.start()-90):m.start()];verbs=re.findall(ACT,a)
        if not verbs: continue
        v=verbs[-1];fam=family(m.group(1));num,y=num_year(m.group(2)+("/"+m.group(3) if m.group(3) else ""))
        if not fam or num is None: continue
        key=(fam,num,y) if y else (fam,num,None)
        if key==self_key: continue
        act="repeals" if v.startswith("REVOG") else ("regulates" if v.startswith("REGULAMENTA") else "amends")
        ctx=t[max(0,m.start()-90):m.end()+60]
        partial=bool(re.search(r"\bART(?:IGOS?|S?\.?)\b|PAR[ÁA]GRAFO|INCISO|§",t[max(0,m.start()-60):m.end()+25]))
        out.append(dict(action=act,partial=partial,target=key,evidence=ctx))
    return out
norms={}   # (ibge,fam,num,year) -> record
def add(ibge,fam,num,year,rec):
    k=(ibge,fam,num,year)
    if k in norms:
        old=norms[k]
        for s in rec["sources"]:
            if s not in old["sources"]: old["sources"].append(s)
        if rec.get("text") and not old.get("text"): old["text"]=rec["text"]
        old["topics"]=sorted(set(old["topics"])|set(rec["topics"]))
        return
    norms[k]=rec
# SAPL
for f in glob.glob(SC+"/leg/sapl/*.json"):
    d=json.load(open(f));ib=d["ibge"]
    for n in d["normas"]:
        desc=d["tipos"].get(str(n["tipo"]),d["tipos"].get(n["tipo"],""))
        fam=family(desc)
        if not fam: continue
        try:num=int(re.sub(r"\D","",n["numero"] or "") or 0)
        except Exception: continue
        y=n["ano"]
        add(ib,fam,num,y,dict(ibge=ib,town=towns.get(ib),family=fam,type_label=desc,number=n["numero"],year=y,date=n["data"],published=n["data_publicacao"],ementa=n["ementa"],topics=topics(n["ementa"]),text=None,
            sources=[dict(kind="SAPL",url=f"{d['base']}/norma/{n['id']}",pdf=n["texto_integral"],text_status="unknown (SAPL PDF; scanned PDFs need OCR)")],confidence="catalog"))
# AMUPE
for f in sorted(glob.glob(SC+"/leg/amupe/*.jsonl")):
    for l in open(f):
        r=json.loads(l)
        if not r["territory_id"] or r["confidence"]!="high": continue   # only high confidence enters the catalog; the rest are counted below
        fam=family(r["type"]);num,y=num_year(r["number"] or "",r["title"])
        if not fam or num is None: continue
        y=y or int(r["date"][:4])
        add(r["territory_id"],fam,num,y,dict(ibge=r["territory_id"],town=towns.get(r["territory_id"]),family=fam,type_label=r["type"],number=r["number"],year=y,date=None,published=r["date"],ementa=r["title"],topics=topics(r["text"] or r["title"]),text=r["text"],
            sources=[dict(kind="AMUPE",url=f"https://www.diariomunicipal.com.br/amupe/materia/{r['act_id']}",gazette_date=r["date"],edition=r["edition"],pages=r["pages"],text_status="clean text from gazette")],confidence="high"))

# Recife LEGIS (official consolidated municipal legislation database, laws 10000-17841, up to 2012)
if os.path.exists(SC+"/leg/legis/leis.jsonl"):
    for l in open(SC+"/leg/legis/leis.jsonl"):
        r=json.loads(l)
        m=re.search(r"Ano da lei:\s*(\d{4})\s*Ajuda:\s*(.*?)\s*(?:Cita|Refer|Arquivo|$)",r["head"])
        if not m: continue
        year=int(m.group(1));label=m.group(2).strip() or "Lei Ordinária"
        e=re.search(r"Ementa:\s*(.{10,500}?)(?=\s(?:O povo|O Povo|A Câmara|O Prefeito|O PREFEITO|O POVO|Faço saber|Art\.|ART\.|CAPÍTULO|T[ÍI]TULO)|$)",r["text"])
        ementa=e.group(1) if e else r["text"][:200]
        tp=topics(ementa+" "+r["text"][:3000]);keep=bool(tp)
        add("2611606",family(label) or "LEI",r["n"],year,dict(ibge="2611606",town="Recife",family=family(label) or "LEI",type_label=label,number=str(r["n"]),year=year,date=None,published=None,ementa=ementa,topics=tp,text=(r["text"] if keep else None),
            sources=[dict(kind="LEGIS",url=f"http://www.legiscidade.recife.pe.gov.br/lei/{r['n']}/",text_status="official consolidated text (Prefeitura do Recife LEGIS database)")],confidence="official"))

# Petrolina: laws/decrees listed on the prefeitura site (PDF links; recent years only)
if os.path.exists(SC+"/leg/petrolina.json"):
    for r in json.load(open(SC+"/leg/petrolina.json")):
        fam=family(r["kind"]);num,y=num_year(r["number"]+"/"+str(r["year"]))
        if not fam or num is None: continue
        if fam=="DECRETO" and not topics(r["ementa"]): continue
        add("2611101",fam,num,y,dict(ibge="2611101",town="Petrolina",family=fam,type_label=r["kind"],number=r["number"],year=y,date=r["date"],published=r["date"],ementa=r["ementa"],topics=topics(r["ementa"]),text=None,
            sources=[dict(kind="PREFEITURA-SITE",url=r["page"],pdf=r["pdf"],text_status="PDF link only (not read)")],confidence="official-site"))
# Jaboatão dos Guararapes: acts parsed from the Diário Oficial day pages
for f in sorted(glob.glob(SC+"/leg/jab/*.jsonl")):
    for l in open(f):
        r=json.loads(l);fam=family(r["type"]);num,y=num_year(r["number"]+"/"+str(r["year"]))
        if not fam or num is None: continue
        add("2607901",fam,num,y,dict(ibge="2607901",town="Jaboatão dos Guararapes",family=fam,type_label=r["type"],number=r["number"],year=y,date=None,published=r["date"],ementa=r["ementa"],topics=topics(r["text"] or r["ementa"]),text=r["text"],
            sources=[dict(kind="DIARIO-JABOATAO",url=r["url"],gazette_date=r["date"],text_status="text from the gazette day page")],confidence="high"))

# Link-only catalogs harvested from legislation pages (title + official URL, no text, not verified)
if os.path.exists(SC+"/leg/harvest.json"):
    for ib,h in json.load(open(SC+"/leg/harvest.json")).items():
        if ib not in ("2602803","2603306","2607653"): continue   # only towns with >=10 law links
        for r in h["laws"]:
            fam=family(r["kind"]);num,y=num_year(r["number"]+("/"+str(r["year"]) if r["year"] else ""),r["text"])
            if not fam or num is None: continue
            add(ib,fam,num,y,dict(ibge=ib,town=towns.get(ib),family=fam,type_label=r["kind"],number=r["number"],year=y,date=None,published=None,ementa=r["text"],topics=topics(r["text"]),text=None,
                sources=[dict(kind="SITE-LINK",url=r["url"],text_status="link only (title from the page; not read)")],confidence="link-only"))

# OCR / text-layer extraction of SAPL PDFs for urban-planning laws
for f in glob.glob(SC+"/leg/ocr/*.json"):
    r=json.load(open(f))
    if not r.get("text"): continue
    fam=r["family"];num=int(re.sub(r"\D","",r["number"]) or 0);k=(r["ibge"],fam,num,r["year"])
    if k not in norms: continue
    n=norms[k];n["text"]=re.sub(r"\s+"," ",r["text"]).strip()[:120000]
    n["topics"]=sorted(set(n["topics"])|set(topics(n["text"][:6000])))
    for s in n["sources"]:
        if s["kind"]=="SAPL": s["text_status"]=("OCR (Tesseract, noisy; check numbers)" if r["method"]=="ocr" else "text layer of the SAPL PDF")
# relations
rels=[];by_key=collections.defaultdict(list)
for k,n in norms.items(): by_key[(k[0],k[1],k[2])].append(n)
for k,n in norms.items():
    src=(n["family"],k[2],n["year"])
    text=n.get("text") or n["ementa"] or ""
    for r in relations(text[:1500] if n.get("text") else text,src):
        fam,num,y=r["target"]
        cands=[x for (ib,f2,n2,y2),x in norms.items() if ib==k[0] and f2==fam and n2==num and (y is None or y2==y)]
        n.setdefault("relations",[]).append(dict(action=r["action"],partial=r["partial"],target=dict(family=fam,number=num,year=y),resolved=len(cands)==1,evidence=r["evidence"]))
        if len(cands)==1:
            c=cands[0];c.setdefault("affected_by",[]).append(dict(action=r["action"],partial=r["partial"],by=f"{n['type_label']} {n['number']}/{n['year']}",evidence=r["evidence"]))
for n in norms.values():
    ab=n.get("affected_by",[])
    if any(a["action"]=="repeals" and not a["partial"] for a in ab): n["status"]="repealed_per_text_evidence_verify"
    elif ab: n["status"]="in_force_amended_unverified"
    else: n["status"]="in_force_unverified"
# outputs
with open(f"{SC}/norms.jsonl","w",encoding="utf-8") as o:
    for n in sorted(norms.values(),key=lambda x:(x["ibge"],x["year"] or 0,x["family"],x["number"] or "")): o.write(json.dumps(n,ensure_ascii=False)+"\n")
per=collections.defaultdict(lambda:collections.Counter());srcs=collections.defaultdict(set)
for n in norms.values():
    p=per[n["ibge"]];p["norms"]+=1
    for t in n["topics"]:p["t_"+t]+=1
    for s in n["sources"]: srcs[n["ibge"]].add(s["kind"])
rows=[]
for r in cov:
    ib=r["ibge_code"];p=per.get(ib,collections.Counter());s=sorted(srcs.get(ib,[]))
    urb=sum(p["t_"+t] for t in TOPICS if t!="licenciamento")
    tier=('A' if p['norms']>=30 else 'B' if p['norms']>=10 else 'C' if p['norms']>=1 else 'none')
    rows.append(dict(ibge_code=ib,name=r["name"],tier=tier,sources="+".join(s) or "none",norms=p["norms"],urban_planning_norms=urb,**{"has_"+t:p["t_"+t]>0 for t in TOPICS},catalog_built=bool(p["norms"])))
with open(f"{OUT}/towns_summary.csv","w",newline="",encoding="utf-8") as o:
    w=csv.DictWriter(o,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
n=len(rows);cb=sum(r["catalog_built"] for r in rows);ur=sum(r["urban_planning_norms"]>0 for r in rows)
tc=collections.Counter(r["tier"] for r in rows);print("tiers",dict(tc));print(f"norms {len(norms)} | towns with catalog {cb}/{n} ({100*cb/n:.1f}%) | towns with >=1 urban-planning norm {ur}/{n} ({100*ur/n:.1f}%)")
print({t:sum(r["has_"+t] for r in rows) for t in TOPICS})
