# Recebe as artes geradas no Gemini (aba do Chrome) e salva em disco. Só escuta em 127.0.0.1.
# Uso: python -I ferramentas/receber.py <pasta_de_saida>   (porta 8765)
import http.server, base64, sys, os
OUT=sys.argv[1]
class H(http.server.BaseHTTPRequestHandler):
    def cors(self):
        self.send_header('Access-Control-Allow-Origin','https://gemini.google.com')
        self.send_header('Access-Control-Allow-Headers','*')
        self.send_header('Access-Control-Allow-Private-Network','true')
    def do_OPTIONS(self):
        self.send_response(204); self.cors(); self.end_headers()
    def do_GET(self):
        html=b'''<html><body>recebendo...<script>
window.addEventListener('message',async e=>{if(e.origin!=='https://gemini.google.com')return;
const r=await fetch('/'+e.data.nome,{method:'POST',body:e.data.b64});document.body.innerText+=' '+e.data.nome+':'+r.status;
e.source.postMessage({ok:e.data.nome},'https://gemini.google.com');});
</script></body></html>'''
        self.send_response(200); self.send_header('Content-Type','text/html'); self.end_headers(); self.wfile.write(html)
    def do_POST(self):
        n=os.path.basename(self.path.strip('/')) or 'x.jpg'
        d=self.rfile.read(int(self.headers['Content-Length']))
        open(os.path.join(OUT,n),'wb').write(base64.b64decode(d))
        self.send_response(200); self.cors(); self.end_headers(); self.wfile.write(b'ok')
http.server.HTTPServer(('127.0.0.1',8765),H).serve_forever()
