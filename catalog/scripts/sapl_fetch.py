import json,requests,time,os,concurrent.futures as cf
inv=[x for x in json.load(open("leg/inventory.json")) if x["sapl_api"]]
H={"User-Agent":"Mozilla/5.0"}
KEEP=["id","__str__","numero","ano","data","data_publicacao","ementa","texto_integral","tipo","data_vigencia","veiculo_publicacao","indexacao","assuntos"]
def town(x):
    f=f"leg/sapl/{x['ibge']}.json"
    if os.path.exists(f): return x["name"],"cached"
    base=x["sapl_api"].rstrip("/").replace("http://","https://")
    rows=[];page=1;total=None
    while True:
        for k in range(4):
            try:
                r=requests.get(f"{base}/api/norma/normajuridica/?page={page}&page_size=100",timeout=60,headers=H)
                if r.status_code!=200: raise Exception(r.status_code)
                d=r.json();break
            except Exception as e:
                time.sleep(3*(k+1));d=None
        if d is None: return x["name"],f"FAILED at page {page}"
        total=d["pagination"]["total_pages"]
        rows+= [{k:n.get(k) for k in KEEP} for n in d["results"]]
        if page>=total: break
        page+=1;time.sleep(0.2)
    try:
        tipos=requests.get(f"{base}/api/norma/tiponormajuridica/?page_size=100",timeout=60,headers=H).json()["results"]
    except Exception: tipos=[]
    json.dump(dict(ibge=x["ibge"],name=x["name"],base=base,tipos={t["id"]:t["descricao"] for t in tipos},normas=rows),open(f,"w"),ensure_ascii=False)
    return x["name"],f"{len(rows)} norms"
with cf.ThreadPoolExecutor(6) as ex:
    for n,r in ex.map(town,inv): print(n,r,flush=True)
