"""Ask a question about a Pernambuco town's urban-planning rules, answered only from the catalog.

  python3 ask.py "Qual o gabarito máximo na ZVE 02 em Olinda?"            # prints sources + the prompt (no LLM)
  ANTHROPIC_API_KEY=... python3 ask.py "..." --llm                          # asks an LLM (Anthropic, OpenAI or Gemini key)
  python3 ask.py "..." --provider=openai                                    # force one provider
"""
import os,re,sys,sqlite3,unicodedata,json
HERE=os.path.dirname(os.path.abspath(__file__))
db=sqlite3.connect(os.path.join(HERE,"..","data","index.db"))
norm=lambda s:re.sub(r"[^a-z0-9 ]"," ",unicodedata.normalize("NFD",s.lower()).encode("ascii","ignore").decode())
TOWNS={r[0]:r[1] for r in db.execute("SELECT DISTINCT ibge,town FROM meta")}
STOP=set("a o as os de da do das dos em no na nos nas um uma uns umas e ou que qual quais quanto quantos como para por com sem se ao aos ha tem ser posso pode podem eh sao qual onde quando existe existem sobre entre mais menos maximo maxima minimo minima".split())
def detect_town(q):
    nq=" "+norm(q)+" ";best=None
    for ib,name in TOWNS.items():
        if " "+norm(name)+" " in nq and (best is None or len(name)>len(best[1])): best=(ib,name)
    return best
SYN={"altura":["gabarito","pavimentos","pavimento"],"alturas":["gabarito","pavimentos"],"andares":["pavimentos","gabarito"],"construcao":["edificacao","edificacoes"],"construir":["edificacao","edificacoes"],
     "recuo":["afastamento"],"recuos":["afastamentos"],"vagas":["estacionamento"],"terreno":["lote"],"licenca":["alvara"],"aproveitamento":["coeficiente"],"ocupacao":["ocupacao","taxa"]}
def expand(terms):
    out=list(terms)
    for t in terms: out+=SYN.get(t,[])
    return list(dict.fromkeys(out))
def _query(fts,ibge,extra,limit):
    sql="SELECT c.rowid,m.town,m.label,m.year,m.status,m.source_url,m.text_status,m.amended_by,m.kind,bm25(chunks) s,c.body FROM chunks c JOIN meta m ON m.rowid=c.rowid WHERE chunks MATCH ? AND m.naming=0"+extra
    args=[fts]
    if ibge: sql+=" AND m.ibge=?";args.append(ibge)
    return db.execute(sql+" ORDER BY s LIMIT ?",args+[limit]).fetchall()
def search(q,ibge=None,k=14,per_law=3,base_slots=6):
    """1) the town's base laws (Plano Diretor, land use, building code) get guaranteed slots;
    2) the rest by BM25 over everything except naming/administrative laws;
    3) at most `per_law` chunks per law, so no single law fills the list."""
    terms=expand([t for t in norm(q).split() if t not in STOP and len(t)>1])
    if not terms: return []
    fts=" OR ".join(f'"{t}"' for t in dict.fromkeys(terms))
    out=[];seen={};ids=set()
    def take(rows,cap):
        n=0
        for r in rows:
            if r[0] in ids or seen.get(r[2],0)>=per_law or len(out)>=k or n>=cap: continue
            seen[r[2]]=seen.get(r[2],0)+1;ids.add(r[0]);out.append(r);n+=1
    if ibge: take(_query(fts,ibge," AND m.is_base=1",40),base_slots)
    take(_query(fts,ibge,"",80),k)
    return out
SYSTEM="""Você responde perguntas sobre legislação urbanística municipal de Pernambuco para uma incorporadora.
REGRAS:
1. Use SOMENTE os trechos numerados abaixo. Não use conhecimento externo.
2. Cite sempre assim: [n] (lei, artigo se houver). Dê o link da fonte quando citar.
3. Se os trechos não bastam, diga "Não encontrei isso nas fontes disponíveis" e diga o que falta.
4. Se uma lei aparece como alterada ou revogada, avise e diga que o texto pode estar desatualizado.
5. Avise quando a fonte for OCR (números podem estar errados) ou só a ementa (texto não lido).
6. Nada aqui foi verificado por uma pessoa. Diga que a resposta é uma pista a conferir, não parecer jurídico.
7. Se faltar a zona do terreno (o mapa de zoneamento não está nos dados), diga isso.
8. Separe regras da cidade inteira de regras de áreas ou zonas específicas (ARU, ZEPH, avenidas, orla). Não aplique uma regra de área específica à cidade toda: diga "só se o terreno estiver em ...".
9. Se a pergunta for ampla (falta zona, via, uso, tamanho do lote), comece pela resposta geral que as fontes permitem, depois liste até 3 perguntas que o usuário deve responder para chegar ao número exato."""
def build_messages(q,rows):
    ctx=[]
    for i,r in enumerate(rows,1):
        _,town,label,year,status,url,tstat,amended,kind,s,body=r
        flag=f" | STATUS: {status}" + (f" | ALTERADA/REVOGADA POR: {amended}" if amended else "")
        ctx.append(f"[{i}] {town} — {label}{flag} | texto: {tstat} | fonte: {url}\n{body[:1800]}")
    return SYSTEM,"TRECHOS:\n\n"+"\n\n".join(ctx)+f"\n\nPERGUNTA: {q}\n"
def build_prompt(q,rows):
    system,user=build_messages(q,rows);return system+"\n\n"+user
if __name__=="__main__":
    args=[a for a in sys.argv[1:] if not a.startswith("--")];q=" ".join(args)
    t=detect_town(q);rows=search(q,t[0] if t else None)
    print(f"Cidade detectada: {t[1] if t else 'nenhuma (busca em todas)'} | {len(rows)} trechos\n")
    for i,r in enumerate(rows,1): print(f"[{i}] {r[1]} — {r[2]} | {r[4]} | {r[8]} | {r[5]}")
    prompt=build_prompt(q,rows)
    if "--llm" in sys.argv or any(a.startswith("--provider") for a in sys.argv):
        import llm
        prov=next((a.split("=",1)[1] for a in sys.argv if a.startswith("--provider=")),None)
        system,user=build_messages(q,rows);text,prov,model=llm.complete(system,user,provider=prov)
        print(f"\n=== RESPOSTA ({prov}/{model}) ===\n"+text)
    else:
        open(os.path.join(HERE,"..","data","last_prompt.txt"),"w").write(prompt);print(f"\n(sem LLM) Prompt salvo em catalog/data/last_prompt.txt — cole em qualquer LLM, ou rode com --llm")
