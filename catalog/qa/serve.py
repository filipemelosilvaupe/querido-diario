"""Tiny local web page: python3 serve.py  ->  http://localhost:8765  (no installs; LLM answer if ANTHROPIC_API_KEY is set)"""
import os,html,urllib.parse,http.server
from ask import detect_town,search,build_prompt,build_messages
import llm
PAGE="""<!doctype html><meta charset=utf-8><title>Legislação urbanística PE (protótipo)</title>
<style>body{font:16px system-ui;max-width:880px;margin:2rem auto;padding:0 1rem}input{width:100%%;padding:.7rem;font-size:1rem}pre{white-space:pre-wrap;background:#f4f4f4;padding:1rem;border-radius:8px}.w{background:#fff3cd;padding:.6rem;border-radius:6px}</style>
<h2>Legislação urbanística de Pernambuco <small>(protótipo)</small></h2>
<p class=w>Nada aqui foi verificado por uma pessoa. Resposta = pista a conferir, não parecer jurídico.</p>
<form><input name=q value="%s" placeholder="Ex.: Qual o gabarito máximo na ZVE 02 em Olinda?" autofocus>%s</form>%s"""
COPY_BTN="""<p><button type=button id=copy onclick="copyPrompt()" style="padding:.6rem 1rem;font-size:1rem;cursor:pointer">Copiar prompt</button> <span id=copied></span></p>
<script>
function copyPrompt(){
  var t=document.getElementById('prompt').innerText, m=document.getElementById('copied');
  function ok(){m.textContent='Copiado! Cole no seu chat.';setTimeout(function(){m.textContent=''},3000)}
  function fallback(){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
    try{document.execCommand('copy');ok()}catch(e){m.textContent='Não consegui copiar: selecione o texto abaixo e use Ctrl/Cmd+C'}document.body.removeChild(a)}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(ok,fallback)}else{fallback()}
}
</script>"""
def provider_select(sel):
    a=llm.available()
    if not a: return ""
    return "<p>Modelo: <select name=p>"+"".join(f"<option value={p}{' selected' if p==sel else ''}>{p}</option>" for p in a)+"</select></p>"
def answer(q,prov=None):
    t=detect_town(q);rows=search(q,t[0] if t else None);prompt=build_prompt(q,rows)
    out=f"<p>Cidade: <b>{html.escape(t[1]) if t else 'não detectada (busca em todas)'}</b> — {len(rows)} trechos</p>"
    failed=False
    if llm.available():
        system,user=build_messages(q,rows)
        try:
            text,p,m=llm.complete(system,user,provider=prov);out+=f"<h3>Resposta <small>({html.escape(p)}/{html.escape(m)})</small></h3><pre>{html.escape(text)}</pre>"
        except Exception as e: failed=True;out+=f"<p class=w>Erro do provedor: {html.escape(str(e))}</p>"
    else:
        out+="<p class=w>Nenhuma chave de API (ANTHROPIC_API_KEY, OPENAI_API_KEY ou GEMINI_API_KEY): mostrando só as fontes e o prompt. Copie o prompt para qualquer LLM.</p>"
    out+="<h3>Fontes</h3><ol>"+"".join(f"<li>{html.escape(r[1])} — {html.escape(r[2])} <i>({r[4]}; {r[8]})</i> <a href='{html.escape(r[5])}' target=_blank>fonte</a></li>" for r in rows)+"</ol>"
    out+=f"<details{' open' if (not llm.available() or failed) else ''}><summary><b>Prompt</b> (para copiar em outro chat)</summary>"+COPY_BTN+f"<pre id=prompt>{html.escape(prompt)}</pre></details>"
    return out
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        qs=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query);q=qs.get("q",[""])[0];p=qs.get("p",[None])[0]
        body=PAGE%(html.escape(q,quote=True),provider_select(p),answer(q,p) if q.strip() else "")
        self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.end_headers();self.wfile.write(body.encode())
    def log_message(self,*a):pass
if __name__=="__main__":
    print("http://localhost:8765");http.server.HTTPServer(("127.0.0.1",8765),H).serve_forever()
