import http.server
import json
import os
import re
import socketserver
import urllib.parse

PORT = 5500
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class InvoiceServerHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/list-invoices':
            invoices = []
            for root, dirs, files in os.walk(BASE_DIR):
                if '.git' in root or '.system_generated' in root:
                    continue
                for file in files:
                    if file.lower().endswith('.html') and file != 'Invoice Maker.html':
                        full_path = os.path.join(root, file)
                        rel_path = os.path.relpath(full_path, BASE_DIR).replace('\\', '/')
                        try:
                            with open(full_path, 'r', encoding='utf-8') as f:
                                content = f.read(5000)
                                title_match = re.search(r'<title>(.*?)</title>', content, re.IGNORECASE)
                                inv_match = re.search(r'Invoice Number:</strong>\s*([^<]+)', content)
                                date_match = re.search(r'Date:</strong>\s*([^<]+)', content)
                                client_match = re.search(r'<h3>Invoice To</h3>\s*<div class="info-content">(.*?)</div>', content, re.DOTALL)
                                
                                title = title_match.group(1).strip() if title_match else file
                                inv_num = inv_match.group(1).strip() if inv_match else ''
                                inv_date = date_match.group(1).strip() if date_match else ''
                                
                                client_name = ''
                                if client_match:
                                    clean_client = re.sub(r'<[^>]+>', '\n', client_match.group(1)).strip().split('\n')
                                    client_lines = [l.strip() for l in clean_client if l.strip()]
                                    client_name = client_lines[1] if len(client_lines) > 1 else (client_lines[0] if client_lines else '')
                                
                                invoices.append({
                                    'path': rel_path,
                                    'filename': file,
                                    'invoiceNumber': inv_num,
                                    'date': inv_date,
                                    'client': client_name or rel_path.split('/')[0],
                                    'title': title
                                })
                        except Exception as e:
                            invoices.append({
                                'path': rel_path,
                                'filename': file,
                                'invoiceNumber': '',
                                'date': '',
                                'client': rel_path.split('/')[0],
                                'title': file
                            })

            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps(invoices).encode('utf-8'))
            return

        elif parsed.path == '/api/read-invoice':
            query = urllib.parse.parse_qs(parsed.query)
            target = query.get('path', [''])[0]
            if not target:
                self.send_error(400, "Missing path parameter")
                return
            safe_path = os.path.abspath(os.path.join(BASE_DIR, target))
            if not safe_path.startswith(BASE_DIR) or not os.path.isfile(safe_path):
                self.send_error(404, "File not found")
                return
            try:
                with open(safe_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(content.encode('utf-8'))
                return
            except Exception as e:
                self.send_error(500, str(e))
                return

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/save-invoice':
            try:
                length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(length).decode('utf-8')
                data = json.loads(body)
                
                rel_path = data.get('path', '').strip()
                content = data.get('content', '')
                
                if not rel_path or not content:
                    self.send_response(400)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({'error': 'Missing path or content'}).encode('utf-8'))
                    return
                
                # Sanitize path to prevent escaping base dir
                target_path = os.path.abspath(os.path.join(BASE_DIR, rel_path))
                if not target_path.startswith(BASE_DIR):
                    self.send_response(403)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({'error': 'Invalid path'}).encode('utf-8'))
                    return
                
                # Ensure parent directory exists
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                with open(target_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'success': True, 'path': rel_path}).encode('utf-8'))
                return
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode('utf-8'))
                return

        self.send_error(404, "Endpoint not found")

if __name__ == '__main__':
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), InvoiceServerHandler) as httpd:
        print(f"Server started at http://localhost:{PORT}")
        httpd.serve_forever()
