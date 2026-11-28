"""Tiny local web page: python3 serve.py  ->  http://localhost:8765  (no installs; LLM answer if ANTHROPIC_API_KEY is set)"""
import os,html,urllib.parse,http.server
from ask import detect_town,search,build_prompt
PAGE="""<!doctype html><meta charset=utf-8><title>Legislação urbanística PE (protótipo)</title>
<style>body{font:16px system-ui;max-width:880px;margin:2rem auto;padding:0 1rem}input{width:100%%;padding:.7rem;font-size:1rem}pre{white-space:pre-wrap;background:#f4f4f4;padding:1rem;border-radius:8px}.w{background:#fff3cd;padding:.6rem;border-radius:6px}</style>
<h2>Legislação urbanística de Pernambuco <small>(protótipo)</small></h2>
<p class=w>Nada aqui foi verificado por uma pessoa. Resposta = pista a conferir, não parecer jurídico.</p>
<form><input name=q value="%s" placeholder="Ex.: Qual o gabarito máximo na ZVE 02 em Olinda?" autofocus></form>%s"""
def answer(q):
    t=detect_town(q);rows=search(q,t[0] if t else None);prompt=build_prompt(q,rows)
    out=f"<p>Cidade: <b>{html.escape(t[1]) if t else 'não detectada (busca em todas)'}</b> — {len(rows)} trechos</p>"
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        m=anthropic.Anthropic().messages.create(model=os.environ.get("QA_MODEL","claude-haiku-5-5"),max_tokens=1200,messages=[{"role":"user","content":prompt}])
        out+=f"<h3>Resposta</h3><pre>{html.escape(m.content[0].text)}</pre>"
    else:
        out+="<p class=w>Sem ANTHROPIC_API_KEY: mostrando só as fontes e o prompt. Copie o prompt para qualquer LLM.</p>"
    out+="<h3>Fontes</h3><ol>"+"".join(f"<li>{html.escape(r[1])} — {html.escape(r[2])} <i>({r[4]}; {r[8]})</i> <a href='{html.escape(r[5])}' target=_blank>fonte</a></li>" for r in rows)+"</ol>"
    if not os.environ.get("ANTHROPIC_API_KEY"): out+=f"<h3>Prompt</h3><pre>{html.escape(prompt)}</pre>"
    return out
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("q",[""])[0]
        body=PAGE%(html.escape(q,quote=True),answer(q) if q.strip() else "")
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.end_headers();self.wfile.write(body.encode())
    def log_message(self,*a):pass
if __name__=="__main__":
    print("http://localhost:8765");http.server.HTTPServer(("127.0.0.1",8765),H).serve_forever()
