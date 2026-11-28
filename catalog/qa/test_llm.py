import io,json,os,unittest
import llm

class FakeResp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self,*a): return False

def fake_opener(payload,seen):
    def op(req,timeout=0):
        seen.update(url=req.full_url,headers={k.lower():v for k,v in req.header_items()},body=json.loads(req.data))
        return FakeResp(json.dumps(payload).encode())
    return op

class T(unittest.TestCase):
    def setUp(self):
        self.old=dict(os.environ)
        for v in ("ANTHROPIC_API_KEY","OPENAI_API_KEY","GEMINI_API_KEY","GOOGLE_API_KEY","QA_PROVIDER","QA_MODEL","QA_MODEL_OPENAI","QA_MODEL_GEMINI","QA_MODEL_ANTHROPIC"): os.environ.pop(v,None)
    def tearDown(self): os.environ.clear();os.environ.update(self.old)

    def test_no_key_raises_a_clear_error(self):
        with self.assertRaisesRegex(ValueError,"no API key"): llm.pick()
    def test_picks_the_only_key_present(self):
        os.environ["OPENAI_API_KEY"]="k";self.assertEqual(llm.pick(),"openai")
    def test_explicit_provider_without_key_fails(self):
        os.environ["OPENAI_API_KEY"]="k"
        with self.assertRaisesRegex(ValueError,"no API key for gemini"): llm.pick("gemini")
    def test_google_api_key_also_works_for_gemini(self):
        os.environ["GOOGLE_API_KEY"]="g";self.assertEqual(llm.pick(),"gemini")
    def test_anthropic_request_and_response(self):
        os.environ["ANTHROPIC_API_KEY"]="ak";seen={}
        text,p,m=llm.complete("SYS","USER",opener=fake_opener({"content":[{"type":"text","text":"ok A"}]},seen))
        self.assertEqual((text,p),("ok A","anthropic"));self.assertEqual(seen["url"],"https://api.anthropic.com/v1/messages")
        self.assertEqual(seen["headers"]["x-api-key"],"ak");self.assertEqual(seen["body"]["system"],"SYS");self.assertEqual(seen["body"]["messages"][0]["content"],"USER")
    def test_openai_request_and_response(self):
        os.environ["OPENAI_API_KEY"]="ok";seen={}
        text,p,m=llm.complete("SYS","USER",opener=fake_opener({"choices":[{"message":{"content":"ok O"}}]},seen))
        self.assertEqual((text,p),("ok O","openai"));self.assertEqual(seen["headers"]["authorization"],"Bearer ok")
        self.assertEqual([x["role"] for x in seen["body"]["messages"]],["system","user"])
    def test_gemini_request_and_response(self):
        os.environ["GEMINI_API_KEY"]="gk";seen={}
        text,p,m=llm.complete("SYS","USER",opener=fake_opener({"candidates":[{"content":{"parts":[{"text":"ok G"}]}}]},seen))
        self.assertEqual((text,p),("ok G","gemini"));self.assertIn(":generateContent",seen["url"]);self.assertEqual(seen["headers"]["x-goog-api-key"],"gk")
        self.assertEqual(seen["body"]["systemInstruction"]["parts"][0]["text"],"SYS")
    def test_model_can_be_overridden(self):
        os.environ["OPENAI_API_KEY"]="k";os.environ["QA_MODEL_OPENAI"]="my-model";seen={}
        llm.complete("S","U",opener=fake_opener({"choices":[{"message":{"content":"x"}}]},seen));self.assertEqual(seen["body"]["model"],"my-model")
    def test_provider_env_wins_when_several_keys(self):
        os.environ.update(ANTHROPIC_API_KEY="a",OPENAI_API_KEY="o",QA_PROVIDER="openai");self.assertEqual(llm.pick(),"openai")

class EnvFile(unittest.TestCase):
    def test_env_file_is_read_but_does_not_override(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w",suffix=".env",delete=False) as f:
            f.write('# comment\nGEMINI_API_KEY="from-file"\nexport OPENAI_API_KEY=abc\nANTHROPIC_API_KEY=file-value\n\nbad line\n')
        old=dict(os.environ)
        try:
            for v in ("GEMINI_API_KEY","OPENAI_API_KEY"): os.environ.pop(v,None)
            os.environ["ANTHROPIC_API_KEY"]="already-set"
            llm.load_env_file(f.name)
            self.assertEqual(os.environ["GEMINI_API_KEY"],"from-file");self.assertEqual(os.environ["OPENAI_API_KEY"],"abc")
            self.assertEqual(os.environ["ANTHROPIC_API_KEY"],"already-set")
        finally:
            os.environ.clear();os.environ.update(old);os.unlink(f.name)

class Retry(unittest.TestCase):
    def setUp(self): os.environ["GEMINI_API_KEY"]="k"
    def tearDown(self): os.environ.pop("GEMINI_API_KEY",None)
    def _err(self,code):
        import urllib.error
        return urllib.error.HTTPError("u",code,"x",{},io.BytesIO(b'{"error":"busy"}'))
    def test_retries_a_503_then_succeeds(self):
        calls=[];waits=[]
        def op(req,timeout=0):
            calls.append(1)
            if len(calls)<3: raise self._err(503)
            return FakeResp(json.dumps({"candidates":[{"content":{"parts":[{"text":"finally"}]}}]}).encode())
        text,_,_=llm.complete("S","U",provider="gemini",opener=op,sleep=waits.append)
        self.assertEqual(text,"finally");self.assertEqual(len(calls),3);self.assertEqual(waits,[2,6])
    def test_gives_up_after_the_retries(self):
        def op(req,timeout=0): raise self._err(503)
        with self.assertRaisesRegex(RuntimeError,"503 from provider \\(after retries\\)"): llm.complete("S","U",provider="gemini",opener=op,sleep=lambda s:None)
    def test_does_not_retry_a_404(self):
        calls=[]
        def op(req,timeout=0): calls.append(1);raise self._err(404)
        with self.assertRaises(RuntimeError): llm.complete("S","U",provider="gemini",opener=op,sleep=lambda s:None)
        self.assertEqual(len(calls),1)

if __name__=="__main__": unittest.main()
