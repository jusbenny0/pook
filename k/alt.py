p='src/pook/interceptors/http.py'; s=open(p).read()
a=s.index('        # There is no socket'); b=s.index('        return mockres\n\n    def _patch')
s=s[:a]+'''        mockres.fp = io.BufferedReader(io.BytesIO(body))
        mockres.chunked = False

'''+s[b:]
open(p,'w').write(s)
