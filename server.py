
import http.server
import socketserver
import json
import os
import urllib.request
import urllib.parse
import uuid
import websocket
import base64
from io import BytesIO

# --- Configuration ---
PORT = 8000
COMFYUI_ADDRESS = "127.0.0.1:8188"
CLIENT_ID = str(uuid.uuid4())
JSON_DIR = './json/'

# Ensure JSON directory exists
if not os.path.exists(JSON_DIR):
    os.makedirs(JSON_DIR)

# --- ComfyUI Interaction Functions (Adapted from main.py) ---
def get_image(filename, subfolder, folder_type):
    """Fetches an image from the ComfyUI server."""
    data = {"filename": filename, "subfolder": subfolder, "type": folder_type}
    url_values = urllib.parse.urlencode(data)
    with urllib.request.urlopen(f"http://{COMFYUI_ADDRESS}/view?{url_values}") as response:
        return response.read()

def queue_prompt(prompt):
    """Sends a prompt to the ComfyUI queue."""
    p = {"prompt": prompt, "client_id": CLIENT_ID}
    data = json.dumps(p).encode('utf-8')
    req = urllib.request.Request(f"http://{COMFYUI_ADDRESS}/prompt", data=data)
    return json.loads(urllib.request.urlopen(req).read())

def get_history(prompt_id):
    """Gets the history of a specific prompt."""
    with urllib.request.urlopen(f"http://{COMFYUI_ADDRESS}/history/{prompt_id}") as response:
        return json.loads(response.read())

def get_images_from_comfyui(ws, prompt_workflow):
    """
    Queues a prompt and waits for the server to return the output images.
    Returns the first image data found as base64.
    """
    prompt_id = queue_prompt(prompt_workflow)['prompt_id']
    
    while True:
        out = ws.recv()
        if isinstance(out, str):
            message = json.loads(out)
            if message['type'] == 'executing':
                data = message['data']
                if data['node'] is None and data['prompt_id'] == prompt_id:
                    break #Execution is done
        else:
            continue #previews are binary data

    history = get_history(prompt_id)[prompt_id]
    
    for o in history['outputs']:
        for node_id in history['outputs']:
            node_output = history['outputs'][node_id]
            if 'images' in node_output:
                for image_info in node_output['images']:
                    image_data = get_image(image_info['filename'], image_info['subfolder'], image_info['type'])
                    # Encode to base64 for sending to frontend
                    return base64.b64encode(image_data).decode('utf-8')
    return None

# --- Custom HTTP Request Handler ---
class ComfyUI_HTTP_Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Add CORS headers
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if self.path == '/api/workflows':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            
            files = [f for f in os.listdir(JSON_DIR) if f.endswith('.json')]
            self.wfile.write(json.dumps(files).encode('utf-8'))
        else:
            # Serve static files from the current directory
            super().do_GET()

    def do_POST(self):
        if self.path == '/api/generate':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            request_payload = json.loads(post_data)
            
            workflow_filename = request_payload.get('workflow')
            if not workflow_filename:
                self.send_error(400, "Workflow filename not provided.")
                return

            workflow_path = os.path.join(JSON_DIR, workflow_filename)
            if not os.path.exists(workflow_path):
                self.send_error(404, f"Workflow file not found: {workflow_filename}")
                return
            
            try:
                with open(workflow_path, 'r', encoding='utf-8') as f:
                    prompt_workflow = json.load(f)
            except Exception as e:
                self.send_error(500, f"Error reading workflow file: {e}")
                return

            try:
                ws = websocket.WebSocket()
                ws.connect(f"ws://{COMFYUI_ADDRESS}/ws?clientId={CLIENT_ID}")
                
                # This function now returns base64 encoded image data
                base64_image = get_images_from_comfyui(ws, prompt_workflow)
                ws.close()

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                
                if base64_image:
                    self.wfile.write(json.dumps({"image_data": base64_image}).encode('utf-8'))
                else:
                    self.wfile.write(json.dumps({"message": "No image generated."}).encode('utf-8'))

            except websocket._exceptions.WebSocketConnectionClosedException as e:
                self.send_error(500, f"ComfyUI WebSocket connection error: Make sure ComfyUI is running at {COMFYUI_ADDRESS} and API is enabled.")
                print(f"WebSocket connection error: {e}")
            except Exception as e:
                self.send_error(500, f"Error generating image with ComfyUI: {e}")
                print(f"ComfyUI generation error: {e}")
        else:
            self.send_error(404, "Not Found")

# --- Server Setup ---
if __name__ == '__main__':
    from pyngrok import ngrok, conf
    import sys

    # Set up ngrok configuration with your authtoken if not already configured
    # Replace 'YOUR_NGROK_AUTHTOKEN' with your actual token from https://dashboard.ngrok.com/get-started/your-authtoken
    # You can also set this via the command line: ngrok config add-authtoken <YOUR_TOKEN>
    # conf.get_default().auth_token = "YOUR_NGROK_AUTHTOKEN"

    with socketserver.TCPServer(("", PORT), ComfyUI_HTTP_Handler) as httpd:
        print(f"Serving on port {PORT}")
        print(f"Access the web app at http://localhost:{PORT}")
        
        try:
            # Open an HTTP tunnel on the specified port
            public_url = ngrok.connect(PORT, "http")
            print(f" * ngrok tunnel available at: {public_url}")
        except Exception as e:
            print(f"Error starting ngrok: {e}")
            print("Please ensure the ngrok agent is installed and your authtoken is configured.")
            print("You can download ngrok from https://ngrok.com/download")
            print("And configure your authtoken with 'ngrok config add-authtoken <YOUR_TOKEN>'")
            # sys.exit(1) # Uncomment if you want the server to exit if ngrok fails

        print(f"Ensure ComfyUI is running and accessible at http://{COMFYUI_ADDRESS}")
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            # Disconnect from ngrok when the server is shut down
            ngrok.disconnect()
            print("\nngrok tunnel closed. Server shutting down.")
