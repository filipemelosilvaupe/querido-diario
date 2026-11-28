"""One function, three providers. No dependencies (stdlib only). Keys come from environment variables only.

  ANTHROPIC_API_KEY  -> provider "anthropic"   default model: claude-haiku-5-5   (QA_MODEL_ANTHROPIC)
  OPENAI_API_KEY     -> provider "openai"      default model: gpt-4o-mini        (QA_MODEL_OPENAI)
  GEMINI_API_KEY     -> provider "gemini"      default model: gemini-3.8-flash   (QA_MODEL_GEMINI)   (GOOGLE_API_KEY also works)

Model names change often: check your provider's current list and set the QA_MODEL_* variable if a default is retired.
Put the keys in catalog/.env (see catalog/.env.example) or export them in your shell.
Pick the provider with QA_PROVIDER=anthropic|openai|gemini, or let it use the first key it finds.
"""
import json,os,time,urllib.request,urllib.error

def load_env_file(path):
    """Read KEY=VALUE lines into os.environ without overriding variables that are already set."""
    try: lines=open(path,encoding="utf-8").read().splitlines()
    except OSError: return
    for line in lines:
        line=line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k,v=line.split("=",1);k=k.strip().removeprefix("export ").strip();v=v.strip()
        if len(v)>=2 and v[0]==v[-1] and v[0] in "\"'": v=v[1:-1]
        if k and v: os.environ.setdefault(k,v)
_HERE=os.path.dirname(os.path.abspath(__file__))
load_env_file(os.path.join(_HERE,"..",".env"))   # catalog/.env (ignored by git)

DEFAULT_MODELS={"anthropic":"claude-haiku-5-5","openai":"gpt-4o-mini","gemini":"gemini-3.8-flash"}
KEY_VARS={"anthropic":["ANTHROPIC_API_KEY"],"openai":["OPENAI_API_KEY"],"gemini":["GEMINI_API_KEY","GOOGLE_API_KEY"]}

def api_key(provider):
    for v in KEY_VARS[provider]:
        if os.environ.get(v): return os.environ[v]
def available():
    return [p for p in KEY_VARS if api_key(p)]
def pick(provider=None):
    provider=provider or os.environ.get("QA_PROVIDER")
    if provider:
        if provider not in KEY_VARS: raise ValueError(f"unknown provider {provider!r}; use one of {list(KEY_VARS)}")
        if not api_key(provider): raise ValueError(f"no API key for {provider}: set {' or '.join(KEY_VARS[provider])}")
        return provider
    a=available()
    if not a: raise ValueError("no API key found: set ANTHROPIC_API_KEY, OPENAI_API_KEY or GEMINI_API_KEY")
    return a[0]
RETRY_CODES={429,500,502,503,504}   # overloaded / rate limited / temporary: worth trying again
def _post(url,headers,body,timeout=120,opener=urllib.request.urlopen,sleep=time.sleep,delays=(2,6,15)):
    data=json.dumps(body).encode()
    for attempt in range(len(delays)+1):
        req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json",**headers},method="POST")
        try:
            with opener(req,timeout=timeout) as r: return json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail=e.read().decode(errors="replace")[:400]
            if e.code in RETRY_CODES and attempt<len(delays): sleep(delays[attempt]);continue
            raise RuntimeError(f"{e.code} from provider{' (after retries)' if attempt else ''}: {detail}") from None

def build_request(provider,system,user,model,max_tokens=1200):
    """Returns (url, headers, body). Separate from sending so it can be tested without a network."""
    key=api_key(provider) or "KEY"
    if provider=="anthropic":
        return ("https://api.anthropic.com/v1/messages",{"x-api-key":key,"anthropic-version":"2023-06-01"},
                {"model":model,"max_tokens":max_tokens,"system":system,"messages":[{"role":"user","content":user}]})
    if provider=="openai":
        return ("https://api.openai.com/v1/chat/completions",{"Authorization":f"Bearer {key}"},
                {"model":model,"messages":[{"role":"system","content":system},{"role":"user","content":user}],"max_completion_tokens":max_tokens})
    if provider=="gemini":
        return (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",{"x-goog-api-key":key},
                {"systemInstruction":{"parts":[{"text":system}]},"contents":[{"role":"user","parts":[{"text":user}]}],"generationConfig":{"maxOutputTokens":max_tokens}})
    raise ValueError(provider)
def parse_response(provider,data):
    if provider=="anthropic": return "".join(b.get("text","") for b in data["content"])
    if provider=="openai": return data["choices"][0]["message"]["content"]
    if provider=="gemini": return "".join(p.get("text","") for p in data["candidates"][0]["content"]["parts"])
    raise ValueError(provider)

def complete(system,user,provider=None,model=None,max_tokens=1200,opener=urllib.request.urlopen,sleep=time.sleep):
    provider=pick(provider)
    model=model or os.environ.get(f"QA_MODEL_{provider.upper()}") or os.environ.get("QA_MODEL") or DEFAULT_MODELS[provider]
    url,headers,body=build_request(provider,system,user,model,max_tokens)
    return parse_response(provider,_post(url,headers,body,opener=opener,sleep=sleep)),provider,model


def list_models(provider):
    """Names of the models your key can use (so you can set QA_MODEL_* when a default is retired)."""
    key=api_key(provider)
    if not key: raise ValueError(f"no API key for {provider}")
    urls={"anthropic":("https://api.anthropic.com/v1/models?limit=100",{"x-api-key":key,"anthropic-version":"2023-06-01"}),
          "openai":("https://api.openai.com/v1/models",{"Authorization":f"Bearer {key}"}),
          "gemini":("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",{"x-goog-api-key":key})}
    url,headers=urls[provider]
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.urlopen(req,timeout=60) as r: data=json.loads(r.read())
    if provider=="gemini": return [m["name"].removeprefix("models/") for m in data.get("models",[]) if "generateContent" in m.get("supportedGenerationMethods",[])]
    return [m["id"] for m in data.get("data",[])]

if __name__=="__main__":
    import sys
    for p in (sys.argv[1:] or available()):
        try: print(p+":",", ".join(sorted(list_models(p))))
        except Exception as e: print(p+": error",e)
