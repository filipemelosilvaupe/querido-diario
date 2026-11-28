import pathlib
REPO=pathlib.Path(__file__).resolve().parents[2];CAT=REPO/"catalog";DATA=CAT/"data"   # run scripts with cwd=catalog/data
import sys,os,re,json,time,datetime as dt,requests,fitz,unicodedata,csv,threading
sys.path.insert(0,str(REPO/"querido_diario_raspadores"))
from gazette.utils.sigpub_acts import ActSplitter
OUT="leg/amupe";H={"User-Agent":"Mozilla/5.0"}
terr={}
for r in csv.DictReader(open(str(REPO/"querido_diario_raspadores/gazette/resources/territories.csv"))): terr[r["id"]]=r["name"]
SPL=ActSplitter(terr)
TITLE=re.compile(r"\b(LEI COMPLEMENTAR|LEI ORDIN[ÁA]RIA|LEI MUNICIPAL|LEI|DECRETO LEGISLATIVO|DECRETO MUNICIPAL|DECRETO|PORTARIA|EDITAL|EXTRATO|AVISO|CONTRATO|RESOLU[ÇC][ÃA]O|ERRATA|ATA|TERMO|PARECER|CONVOCA[ÇC][ÃA]O|INSTRU[ÇC][ÃA]O NORMATIVA|ORDEM DE SERVI[ÇC]O|HOMOLOGA[ÇC][ÃA]O|RATIFICA[ÇC][ÃA]O|PROCESSO|PREG[ÃA]O|COMUNICADO|RELAT[ÓO]RIO|RECOMENDA[ÇC][ÃA]O|PROPOSTA|MENSAGEM|PROJETO DE LEI)\b(?:\s+(?:MUNICIPAL|ORDIN[ÁA]RIA|COMPLEMENTAR))?\s*(?:N[ºO°.]{0,2}\s*)?(\d[\d.]*\s*(?:/|-)?\s*\d{0,4})?")
LAWS={"LEI COMPLEMENTAR","LEI ORDINARIA","LEI ORDINÁRIA","LEI MUNICIPAL","LEI","DECRETO LEGISLATIVO","DECRETO MUNICIPAL","DECRETO"}
def classify_title(head):
    for m in TITLE.finditer(head):
        kind=m.group(1)
        if kind in LAWS and not m.group(2): continue   # a bare 'LEI' without a number is not a title
        return kind,(m.group(2) or "").strip()
    return None,None
REL=re.compile(r"ZONEAMENTO|USO E OCUPA|USO, OCUPA|PLANO DIRETOR|C[ÓO]DIGO DE OBRAS|C[ÓO]DIGO DE EDIFICA|C[ÓO]DIGO URBAN|PARCELAMENTO DO SOLO|LOTEAMENTO|GABARITO|OUTORGA ONEROSA|ALVAR[ÁA] DE CONSTRU|LICEN[ÇC]A DE CONSTRU|HABITE-?SE|SOLO URBANO|IPTU PROGRESSIVO|ZONA ESPECIAL|\bZEIS\b|IMPACTO DE VIZINHAN|REGULARIZA[ÇC][ÃA]O FUNDI[ÁA]RIA|EDIFICA[ÇC][ÕO]ES|LICENCIAMENTO URBAN|TAXA DE OCUPA|COEFICIENTE DE APROVEITAMENTO|POSTURAS")
sess=requests.Session();sess.headers.update(H)
lock=threading.Lock();tok=[None]
def token():
    r=sess.get("https://www.diariomunicipal.com.br/amupe/",timeout=60);tok[0]=re.search(r'id="calendar__token"[^>]*value="([^"]+)"',r.text).group(1)
def day(d):
    for _ in range(3):
        try:
            x=sess.post("https://www.diariomunicipal.com.br/amupe/materia/calendario",data={"calendar[_token]":tok[0],"calendar[day]":d.day,"calendar[month]":d.month,"calendar[year]":d.year},timeout=60)
            j=x.json()
            if "error" in j: return []
            return [(e.get("numero_edicao"),f"{j['url_arquivos']}{e['link_diario']}.pdf",False) for e in j["edicao"]]
        except Exception: time.sleep(2)
    return None
def extra(d):
    try:
        x=sess.post("https://www.diariomunicipal.com.br/amupe/materia/calendario/extra",data={"calendar[_token]":tok[0],"calendar[day]":d.day,"calendar[month]":d.month,"calendar[year]":d.year},timeout=60).json()
        if "error" in x: return []
        return [(e.get("numero_edicao"),f"{x['url_arquivos']}{e['link_diario']}.pdf",True) for e in x["edicao"]]
    except Exception: return None
def process(d):
    f=f"{OUT}/{d}.jsonl"
    if os.path.exists(f): return 0
    r1=day(d);r2=extra(d)
    if r1 is None or r2 is None: return 0   # transient failure: leave undone so a rerun retries
    eds=r1+r2
    recs=[]
    for num,url,ex in eds:
        for _ in range(3):
            try:
                b=requests.get(url,timeout=180,headers=H).content;break
            except Exception: time.sleep(3);b=None
        if not b: return 0
        doc=fitz.open(stream=b,filetype="pdf");pages=[p.get_text() for p in doc]
        for a in SPL.split(pages):
            flat=re.sub(r"\s+"," ",a.text);up=flat.upper();head=up[:400]
            kind,number=classify_title(head[:300])
            if kind not in LAWS: continue
            rel=bool(REL.search(up))
            if kind.startswith("DECRETO") and not rel: continue
            recs.append(dict(date=str(d),edition=num,extra=ex,act_id=a.act_id,territory_id=a.territory_id,confidence=a.confidence,type=kind,number=number,relevant=rel,pages=[a.first_page,a.last_page],title=flat[:220],text=(flat if rel else None)))
    with open(f,"w",encoding="utf-8") as o:
        for r in recs:o.write(json.dumps(r,ensure_ascii=False)+"\n")
    return len(eds)
if __name__=="__main__":
    a,b=map(dt.date.fromisoformat,sys.argv[1:3]);workers=int(sys.argv[3]) if len(sys.argv)>3 else 3
    token()
    days=[a+dt.timedelta(i) for i in range((b-a).days+1)]
    import concurrent.futures as cf
    t0=time.time();n=0
    with cf.ThreadPoolExecutor(workers) as ex:
        for i,r in enumerate(ex.map(process,days)):
            n+=r or 0
            if i%50==0: print(i,len(days),"editions so far",n,"elapsed",int(time.time()-t0),flush=True)
    print("DONE",n,"editions",int(time.time()-t0),"s",flush=True)
