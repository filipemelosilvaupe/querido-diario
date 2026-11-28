import re,html,json,requests,time
H={"User-Agent":"Mozilla/5.0"};B="https://petrolina.pe.gov.br"
def get(u):
    for k in range(3):
        try:
            r=requests.get(u,headers=H,timeout=40)
            if r.status_code in (200,404): return r.status_code,r.text
        except Exception: pass
        time.sleep(2)
    return 0,""
out=[]
for kind in ("leis","decretos"):
    for y in range(2005,2027):
        seen=set();p=1;n=0
        while True:
            u=f"{B}/{kind}/{kind}-{y}/"+(f"?pagina={p}" if p>1 else "")
            c,b=get(u)
            if c!=200: break
            items=0
            for m in re.finditer(r'<a[^>]+href="([^"]+\.pdf[^"]*)"[^>]*>(.*?)</a>',b,re.S):
                h,t=m.group(1),re.sub(r"<[^>]+>|\s+"," ",html.unescape(m.group(2))).strip()
                mm=re.match(r"(Lei(?: Complementar)?|Decreto(?: Legislativo)?)\s*n[ºo°]\s*([\d.]+)/(\d{4})\s+(\d{2}/\d{2}/\d{4})?\s*(.*)",t,re.I)
                if not mm or h in seen: continue
                seen.add(h);items+=1
                out.append(dict(kind=mm.group(1),number=mm.group(2),year=int(mm.group(3)),date=mm.group(4),ementa=mm.group(5)[:400],pdf=h,page=u))
            if items==0: break
            n+=items;p+=1
        if n: print(kind,y,n,flush=True)
json.dump(out,open("leg/petrolina.json","w"),ensure_ascii=False);print("TOTAL",len(out))
