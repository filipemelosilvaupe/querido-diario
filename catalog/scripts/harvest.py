import json,re,html,subprocess,urllib.parse,concurrent.futures as cf,csv
inv={x["ibge"]:x for x in json.load(open("leg/inventory.json"))}
miss="2600054 2601409 2602001 2602100 2602803 2603306 2603603 2604403 2605459 2605806 2607000 2607208 2607406 2607653 2607752 2607901 2608255 2608503 2611101 2612703".split()
LAW=re.compile(r"(?i)\b(lei(?:\s+complementar|\s+ordin[áa]ria|\s+municipal)?|decreto(?:\s+municipal|\s+legislativo)?)\s*(?:n[ºo°.]*\s*)?(\d[\d.]*)\s*(?:/|-|,|\s+de\s+)?\s*(?:\d{1,2}\s+de\s+[a-zç]+\s+de\s+)?(\d{4})?")
KEY=re.compile(r"(?i)legisla|leis?\b|decretos?|normas|atos|c[óo]digo|sapl|e-legis")
def get(u,t=20):
    o=subprocess.run(["curl","-sL","--compressed","-m",str(t),"-A","Mozilla/5.0","-w","\n%{http_code} %{url_effective}",u],capture_output=True,text=True,errors="replace").stdout
    b,_,tail=o.rpartition("\n");return tail.split(" ")[0],tail.split(" ",1)[-1],b
def harvest(i):
    x=inv[i];seen={};pages=[]
    cands=[u for u,t in x["links"] if KEY.search(t) and not re.search(r"leismunicipais|legisweb|facebook|instagram|alepe|planalto",u)]
    for u in cands[:6]:
        c,url,b=get(u)
        if c!="200":continue
        pages.append(url);npdf=0
        for h,t in re.findall(r'<a[^>]+href="([^"#][^"]*)"[^>]*>(.*?)</a>',b,re.S):
            tx=re.sub(r"<[^>]+>|\s+"," ",html.unescape(t)).strip()
            m=LAW.search(tx) or LAW.search(urllib.parse.unquote(h))
            if m and (m.group(2)):
                seen[urllib.parse.urljoin(url,html.unescape(h))]=(m.group(1),m.group(2),m.group(3),tx[:120])
    return i,x["name"],pages,seen
with cf.ThreadPoolExecutor(10) as ex: res=list(ex.map(harvest,miss))
out={}
for i,n,p,s in res:
    print(n,"| pages:",len(p),"| law links:",len(s));out[i]=dict(name=n,pages=p,laws=[dict(url=u,kind=v[0],number=v[1],year=v[2],text=v[3]) for u,v in s.items()])
json.dump(out,open("leg/harvest.json","w"),ensure_ascii=False)
