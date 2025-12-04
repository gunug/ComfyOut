import http.server
import socketserver
import os
import json
import urllib.request
from urllib.error import HTTPError

PORT = 8080
COMFY_UI_ADDRESS = "http://127.0.0.1:8188"

class MyHttpRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/api/json_files':
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            
            json_dir = 'json'
            try:
                files = [f for f in os.listdir(json_dir) if os.path.isfile(os.path.join(json_dir, f))]
                self.wfile.write(json.dumps(files).encode('utf-8'))
            except FileNotFoundError:
                self.wfile.write(json.dumps([]).encode('utf-8'))
            return
        
        if self.path.startswith('/api/history/'):
            prompt_id = self.path.split('/')[-1]
            self.proxy_comfyui_request(f'/history/{prompt_id}')
            return

        # Fallback to serving files
        return http.server.SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self):
        if self.path == '/api/prompt':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            
            self.proxy_comfyui_request('/prompt', method='POST', data=post_data)
            return
            
        self.send_error(404, 'Not Found')

    def proxy_comfyui_request(self, path, method='GET', data=None):
        url = f"{COMFY_UI_ADDRESS}{path}"
        headers = {'Content-Type': 'application/json'} if data else {}
        
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req) as response:
                response_data = response.read()
                self.send_response(response.status)
                for header, value in response.getheaders():
                    # The 'Transfer-Encoding' header from the backend can interfere with
                    # the SimpleHTTPServer's own handling of the response.
                    if header.lower() not in ('transfer-encoding', 'content-length'):
                        self.send_header(header, value)
                # Recalculate content-length for the proxied response
                self.send_header('Content-Length', str(len(response_data)))
                self.end_headers()
                self.wfile.write(response_data)

        except HTTPError as e:
            # If ComfyUI returns an error, it's often a JSON response with details.
            # Try to read it and forward it, otherwise send our own JSON error.
            self.send_response(e.code)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            try:
                error_body = e.read().decode('utf-8')
                self.wfile.write(error_body.encode('utf-8'))
            except Exception:
                error_payload = json.dumps({'error': f'HTTP Error: {e.code} {e.reason}', 'status_code': e.code})
                self.wfile.write(error_payload.encode('utf-8'))

        except Exception as e:
            self.send_response(502) # 502 Bad Gateway
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            error_payload = json.dumps({'error': f'Proxy failed to connect to ComfyUI: {str(e)}', 'status_code': 502})
            self.wfile.write(error_payload.encode('utf-8'))

Handler = MyHttpRequestHandler

with socketserver.TCPServer(("", PORT), Handler) as httpd:
    print(f"Server starting on port {PORT}")
    print(f"Proxying ComfyUI requests to {COMFY_UI_ADDRESS}")
    httpd.serve_forever()
