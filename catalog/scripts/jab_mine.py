import re,html,json,os,sys,time,requests,concurrent.futures as cf,threading
B="https://diariooficial.jaboatao.pe.gov.br";H={"User-Agent":"Mozilla/5.0"}
lock=threading.Lock()
def get(u):
    for k in range(4):
        try:
            r=requests.get(u,headers=H,timeout=60)
            if r.status_code==200: return r.text
            if r.status_code==404: return ""
        except Exception: pass
        time.sleep(2*(k+1))
    return None
def clean(b): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>"," ",b,flags=re.S))).strip()
def list_days(year):
    days=[];p=1
    while True:
        b=get(f"{B}/category/diario-oficial-{year}?page={p}")
        if b is None: raise Exception(f"listing failed {year} {p}")
        L=[h for h in dict.fromkeys(re.findall(r'href="(/\d{4}/\d{2}/\d{2}/[^"]+)"',b))]
        if not L: break
        days+=L;p+=1
    return days
TITLE=re.compile(r"(?<![A-ZÇÃÕ])(LEI COMPLEMENTAR|LEI ORDIN[ÁA]RIA|LEI|DECRETO LEGISLATIVO|DECRETO)\s+N[ºO°.]*\s*([\d.]+)\s*(?:/|,)?\s*(?:DE\s+\d{1,2}[ºO°]?\s+DE\s+[A-ZÇÃ]+\s+DE\s+)?(\d{4})?")
REL=re.compile(r"ZONEAMENTO|USO E OCUPA|USO, OCUPA|PLANO DIRETOR|C[ÓO]DIGO DE OBRAS|C[ÓO]DIGO DE EDIFICA|C[ÓO]DIGO URBAN|PARCELAMENTO DO SOLO|LOTEAMENTO|GABARITO|OUTORGA ONEROSA|ALVAR[ÁA] DE CONSTRU|LICEN[ÇC]A DE CONSTRU|HABITE-?SE|SOLO URBANO|IPTU PROGRESSIVO|ZONA ESPECIAL|\bZEIS\b|IMPACTO DE VIZINHAN|REGULARIZA[ÇC][ÃA]O FUNDI[ÁA]RIA|EDIFICA[ÇC][ÕO]ES|LICENCIAMENTO URBAN|COEFICIENTE DE APROVEITAMENTO|POSTURAS")
def do_day(u):
    m=re.match(r"/(\d{4})/(\d{2})/(\d{2})/",u);d=f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    f=f"leg/jab/{d}_{abs(hash(u))%10**6}.jsonl"
    if os.path.exists(f): return 0
    b=get(B+u)
    if b is None: return 0
    t=clean(b);recs=[]
    starts=[(x.start(),x) for x in TITLE.finditer(t) if "Ementa:" in t[x.end():x.end()+120] or re.search(r"Ementa:",t[x.end():x.end()+80])]
    for i,(pos,x) in enumerate(starts):
        end=starts[i+1][0] if i+1<len(starts) else min(len(t),pos+30000)
        seg=t[pos:end];up=seg.upper();kind=x.group(1)
        rel=bool(REL.search(up))
        if kind.startswith("DECRETO") and not rel: continue
        e=re.search(r"Ementa:\s*(.{5,400}?)(?=\s(?:O PREFEITO|A PREFEITA|O Prefeito|A Prefeita|Art\.|ART\.|CONSIDERANDO)|$)",seg)
        recs.append(dict(date=d,url=B+u,type=kind,number=x.group(2),year=(int(x.group(3)) if x.group(3) else int(d[:4])),ementa=(e.group(1) if e else seg[:200]),relevant=rel,text=(seg[:20000] if rel else None)))
    with lock,open(f,"w",encoding="utf-8") as o:
        for r in recs:o.write(json.dumps(r,ensure_ascii=False)+"\n")
    return 1
if __name__=="__main__":
    t0=time.time();days=[]
    for y in range(2015,2027):
        days+=list_days(y);print(y,len(days),int(time.time()-t0),flush=True)
    json.dump(days,open("leg/jab_days.json","w"))
    with cf.ThreadPoolExecutor(5) as ex:
        for i,_ in enumerate(ex.map(do_day,days)):
            if i%200==0: print("day",i,len(days),int(time.time()-t0),flush=True)
    print("DONE",flush=True)
