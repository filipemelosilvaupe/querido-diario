import re,html,json,os,sys,time,requests,concurrent.futures as cf,threading
B="http://www.legiscidade.recife.pe.gov.br";H={"User-Agent":"Mozilla/5.0"}
OUT="leg/legis/leis.jsonl";done=set()
if os.path.exists(OUT):
    for l in open(OUT): done.add(json.loads(l)["n"])
if os.path.exists("leg/legis/missing.txt"):
    for l in open("leg/legis/missing.txt"): done.add(int(l))
lock=threading.Lock()
def clean(b): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>"," ",b,flags=re.S))).strip()
def one(n):
    if n in done: return
    for k in range(3):
        try:
            r=requests.get(f"{B}/lei/{n}/",headers=H,timeout=40)
            if r.status_code==404:
                with lock: open("leg/legis/missing.txt","a").write(f"{n}\n")
                return
            if r.status_code!=200: raise Exception(r.status_code)
            r.encoding="utf-8";t=clean(r.text)
            m=re.search(r"Lei: Nº (\d+) - (.*?) (?:V )?Ano da lei: (\d{4}) Ajuda: (.*?) Cita",t)
            body=t[t.find("Imprimir")+8:] if "Imprimir" in t else t
            body=body.split("Prefeitura do Recife - Av.")[0].strip()
            head=t[:t.find("Imprimir")] if "Imprimir" in t else t[:600]
            rec=dict(n=n,head=head[-400:],text=body)
            with lock: open(OUT,"a",encoding="utf-8").write(json.dumps(rec,ensure_ascii=False)+"\n")
            return
        except Exception: time.sleep(2*(k+1))
    with lock: open("leg/legis/failed.txt","a").write(f"{n}\n")
if __name__=="__main__":
    a,b=int(sys.argv[1]),int(sys.argv[2]);t0=time.time()
    with cf.ThreadPoolExecutor(6) as ex:
        for i,_ in enumerate(ex.map(one,range(a,b+1))):
            if i%1000==0: print(i,int(time.time()-t0),"s",flush=True)
    print("DONE",flush=True)
