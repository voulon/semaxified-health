import http.server
import socketserver
import os
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'frontend'))

class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

Handler = http.server.SimpleHTTPRequestHandler
port = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
httpd = ThreadedServer(('0.0.0.0', port), Handler)
print(f'Frontend serving on http://127.0.0.1:{port}', flush=True)
httpd.serve_forever()
