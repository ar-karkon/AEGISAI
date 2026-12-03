# Fake API for the UI state check (scripts/ui-states/check.cjs). MODE=501|empty|slow; DELAY_S for slow. Port 8001.
import http.server
import json
import os
import time

MODE=os.environ.get("MODE", "501")
class H(http.server.BaseHTTPRequestHandler):
    def _go(self):
        if MODE=="slow": time.sleep(int(os.environ.get("DELAY_S", "40")))
        if MODE=="501":
            b=json.dumps({"detail":"not implemented"}).encode(); self.send_response(501)
        else:
            p=self.path.split("?")[0]
            if p.endswith("/health"): body={"ok":True,"services":[],"version":"x"}
            elif p.endswith("/audit/verify"): body={"ok":True,"rows":0,"broken_at":None}
            elif p.split("/")[-1] in ("alerts","audit","jobs","complaint-clusters"): body=[]
            else:
                self.send_response(404); b=b'{"detail":"not found"}'; self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(b); return
            b=json.dumps(body).encode(); self.send_response(200)
        self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(b)
    do_GET=_go; do_POST=_go; do_PATCH=_go
    def log_message(self,*a): pass
http.server.ThreadingHTTPServer(("",8001),H).serve_forever()
