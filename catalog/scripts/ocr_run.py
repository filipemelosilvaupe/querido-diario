import json,os,sys,re,time,subprocess,tempfile,requests,fitz,concurrent.futures as cf
os.environ["OMP_THREAD_LIMIT"]="1"
T=json.load(open("leg/ocr_targets.json"));H={"User-Agent":"Mozilla/5.0"}
def key(t): return f"{t['ibge']}_{t['family']}_{re.sub(r'\\D','',t['number'] or '0')}_{t['year']}"
def one(t):
    f=f"leg/ocr/{key(t)}.json"
    if os.path.exists(f): return "cached"
    try:
        r=requests.get(t["pdf"].replace("http://","https://"),headers=H,timeout=120)
        if r.status_code!=200: raise Exception(r.status_code)
        d=fitz.open(stream=r.content,filetype="pdf");n=len(d)
        if n>220: json.dump(dict(**t,status="skipped_too_long",pages=n),open(f,"w"),ensure_ascii=False);return "skip"
        txt=[p.get_text() for p in d];chars=sum(len(x.strip()) for x in txt)
        if chars/max(n,1)>=150: json.dump(dict(**t,method="text_layer",pages=n,text="\n".join(txt)),open(f,"w"),ensure_ascii=False);return "text"
        pages=[]
        with tempfile.TemporaryDirectory() as td:
            for i,p in enumerate(d):
                png=f"{td}/p{i}.png";p.get_pixmap(dpi=200).save(png)
                pages.append(subprocess.run(["tesseract",png,"-","-l","por","--psm","6"],capture_output=True,text=True).stdout)
        json.dump(dict(**t,method="ocr",pages=n,text="\n".join(pages)),open(f,"w"),ensure_ascii=False);return "ocr"
    except Exception as e:
        json.dump(dict(**t,status="error",error=str(e)[:100]),open(f,"w"),ensure_ascii=False);return "error"
if __name__=="__main__":
    lim=int(sys.argv[1]) if len(sys.argv)>1 else len(T);w=int(sys.argv[2]) if len(sys.argv)>2 else 4
    t0=time.time();c={}
    with cf.ThreadPoolExecutor(w) as ex:
        for i,r in enumerate(ex.map(one,T[:lim])):
            c[r]=c.get(r,0)+1
            if i%20==0: print(i,lim,c,int(time.time()-t0),flush=True)
    print("DONE",c,int(time.time()-t0),flush=True)
