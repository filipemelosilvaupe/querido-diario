import pathlib
REPO=pathlib.Path(__file__).resolve().parents[2];CAT=REPO/"catalog";DATA=CAT/"data"   # run scripts with cwd=catalog/data
import json,re,csv,collections,unicodedata
D=str(CAT)
up=lambda s:unicodedata.normalize("NFC",s or "").upper()
CATS=collections.OrderedDict([
 ("plano_diretor",r"PLANO DIRETOR"),
 ("uso_ocupacao_parcelamento_solo",r"USO,? (?:E )?OCUPA[ÇC][ÃA]O|PARCELAMENTO DO SOLO|ZONEAMENTO|USO DO SOLO"),
 ("codigo_obras_edificacoes",r"C[ÓO]DIGO DE (?:OBRAS|EDIFICA[ÇC])|C[ÓO]DIGO DE EDIFICA|NORMAS PARA EDIFICA|ATIVIDADES DE EDIFICA|C[ÓO]DIGO URBAN[ÍI]STICO"),
 ("instrumentos_urbanisticos",r"OUTORGA ONEROSA|IPTU PROGRESSIVO|IMPACTO DE VIZINHAN|REGULARIZA[ÇC][ÃA]O FUNDI[ÁA]RIA|OPERA[ÇC][ÃA]O URBANA|ZONA ESPECIAL DE INTERESSE SOCIAL|\bZEIS\b"),
])
EX=re.compile(r"^\s*(?:DESAFETA|DENOMINA|D[ÁA] (?:O )?NOME|AUTORIZA|ABRE|CONCEDE|DECLARA|RECONHECE|INSTITUI O DIA)")
ALT=re.compile(r"^\s*(?:ALTERA|MODIFICA|ACRESCENTA|D[ÁA] NOVA REDA|REVOGA|ALTERAM|INTRODUZ|PRORROGA|SUSPENDE)")
import gzip,os
_f=f"{DATA}/norms.jsonl"
N=[json.loads(l) for l in (open(_f,encoding="utf-8") if os.path.exists(_f) else gzip.open(str(CAT/"norms.jsonl.gz"),"rt",encoding="utf-8"))]
rows=[]
for n in N:
    e=up(n["ementa"]);
    if n["family"] not in ("LEI","LC"): continue
    if EX.match(e): continue
    for cat,p in CATS.items():
        if re.search(p,e):
            role="amends_or_changes" if ALT.match(e) or n.get("relations") and any(r["action"] in("amends","repeals") for r in n["relations"][:1]) and ALT.match(e) else "base_or_standalone"
            src=n["sources"][0]
            rows.append(dict(town=n["town"],ibge=n["ibge"],category=cat,role=role,type=n["type_label"],number=n["number"],year=n["year"],ementa=(n["ementa"] or "")[:260],status=n["status"],amended_by=" | ".join(a["by"] for a in n.get("affected_by",[])[:6]),text_available=bool(n.get("text")),source_kind=src["kind"],source_url=src["url"],text_status=src["text_status"][:60]))
            break
rows.sort(key=lambda r:(r["town"],r["category"],r["role"]!="base_or_standalone",r["year"] or 0))
with open(f"{D}/key_laws.csv","w",newline="",encoding="utf-8") as o:
    w=csv.DictWriter(o,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
base=collections.defaultdict(set)
for r in rows:
    if r["role"]=="base_or_standalone": base[r["town"]].add(r["category"])
tw=len({r["town"] for r in rows})
print(len(rows),"key-law rows across",tw,"towns")
for c in CATS: print(c,"- towns with a base/standalone norm:",sum(1 for t,s in base.items() if c in s))
