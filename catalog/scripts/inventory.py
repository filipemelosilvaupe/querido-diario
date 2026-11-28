import pathlib
REPO=pathlib.Path(__file__).resolve().parents[2];CAT=REPO/"catalog";DATA=CAT/"data"   # run scripts with cwd=catalog/data
import csv,json,re,subprocess,concurrent.futures as cf,html,urllib.parse
rows=list(csv.DictReader(open(str(CAT/"coverage.csv"))))
def get(u,t=15):
    try:
        o=subprocess.run(["curl","-sL","--compressed","-m",str(t),"-A","Mozilla/5.0","-w","\n%{http_code} %{url_effective}",u],capture_output=True,text=True,errors="replace").stdout
    except Exception: return "ERR","",""
    b,_,tail=o.rpartition("\n");return tail.split(" ")[0],tail.split(" ",1)[-1],b
PAT=re.compile(r"(?i)legisla|leis?\b|sapl|normas|decretos|lei org|c[óo]digo")
def sapl_ok(base):
    c,u,b=get(base+"/api/norma/normajuridica/?page=1")
    if c=="200":
        try:
            d=json.loads(b);return d["pagination"]["total_entries"]
        except Exception:return None
    return None
def probe(r):
    out=dict(ibge=r["ibge_code"],name=r["name"],sapl_api=None,sapl_total=None,links=[])
    cam=r["camara_site"] if r["camara_site"].startswith("http") else ""
    s=r["sapl_url"] if r["sapl_url"].startswith("http") else ""
    if s:
        n=sapl_ok(s.rstrip("/"));out["sapl_api"]=s if n else None;out["sapl_total"]=n
    links=set()
    for site in {cam,r["prefeitura_site"] if r["prefeitura_site"].startswith("http") else ""}-{""}:
        c,u,b=get(site)
        if c!="200":continue
        for h,t in re.findall(r'<a[^>]+href="([^"#][^"]*)"[^>]*>(.*?)</a>',b,re.S):
            tx=re.sub(r"<[^>]+>|\s+"," ",html.unescape(t)).strip()
            if PAT.search(tx) and len(tx)<60: links.add((urllib.parse.urljoin(u,html.unescape(h)),tx))
    out["links"]=sorted(links)[:12]
    return out
with cf.ThreadPoolExecutor(16) as ex: res=list(ex.map(probe,rows))
json.dump(res,open("leg/inventory.json","w"),ensure_ascii=False)
print(len(res),"towns | SAPL API ok:",sum(1 for x in res if x["sapl_api"]),"| with some legislation link:",sum(1 for x in res if x["links"]))
