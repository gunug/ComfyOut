
import tkinter as tk
from tkinter import ttk, messagebox
import os
import json
import requests
from PIL import Image, ImageTk
from io import BytesIO
import uuid
import threading
import urllib.request
import websocket

# --- ComfyUI Connection ---
COMFYUI_ADDRESS = "127.0.0.1:8188"
CLIENT_ID = str(uuid.uuid4())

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

def get_images(ws, prompt):
    """
    Queues a prompt and waits for the server to return the output images.
    """
    prompt_id = queue_prompt(prompt)['prompt_id']
    output_images = {}
    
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
                images_output = []
                for image in node_output['images']:
                    image_data = get_image(image['filename'], image['subfolder'], image['type'])
                    images_output.append(image_data)
                output_images[node_id] = images_output

    return output_images
# --- End of ComfyUI Connection ---


class ComfyUI_Generator:
    def __init__(self, master):
        self.master = master
        master.title("ComfyUI Image Generator")
        master.geometry("800x600")

        # --- Frames ---
        control_frame = tk.Frame(master, padx=10, pady=10)
        control_frame.pack(side=tk.TOP, fill=tk.X)

        self.image_frame = tk.Frame(master, padx=10, pady=10)
        self.image_frame.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=True)

        # --- Controls ---
        # JSON file selection
        tk.Label(control_frame, text="Workflow JSON:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.json_files = self.get_json_files()
        if not self.json_files:
            messagebox.showwarning("Warning", "No JSON files found in the ./json/ directory.")
        
        self.selected_json = tk.StringVar(master)
        if self.json_files:
            self.selected_json.set(self.json_files[0])

        self.json_menu = ttk.Combobox(control_frame, textvariable=self.selected_json, values=self.json_files, width=40, state="readonly")
        self.json_menu.pack(side=tk.LEFT, padx=5)

        # Generate button
        self.generate_button = tk.Button(control_frame, text="생성 (Generate)", command=self.start_generation_thread)
        self.generate_button.pack(side=tk.LEFT, padx=5)
        
        # Progress Bar
        self.progress = ttk.Progressbar(control_frame, orient=tk.HORIZONTAL, length=100, mode='indeterminate')
        

        # --- Image Display ---
        self.image_label = tk.Label(self.image_frame)
        self.image_label.pack(fill=tk.BOTH, expand=True)

    def get_json_files(self):
        """Returns a list of .json files in the 'json' directory."""
        json_dir = './json/'
        if not os.path.exists(json_dir):
            os.makedirs(json_dir)
            return []
        try:
            files = [f for f in os.listdir(json_dir) if f.endswith('.json')]
            return files
        except Exception as e:
            messagebox.showerror("Error", f"Could not read json directory: {e}")
            return []

    def start_generation_thread(self):
        """Starts the image generation in a separate thread to keep the UI responsive."""
        self.generate_button.config(state=tk.DISABLED)
        self.progress.pack(side=tk.LEFT, padx=5)
        self.progress.start()
        
        thread = threading.Thread(target=self.generate_image)
        thread.daemon = True
        thread.start()

    def generate_image(self):
        """Handles the logic of generating an image."""
        json_filename = self.selected_json.get()
        if not json_filename:
            messagebox.showerror("Error", "Please select a workflow JSON file.")
            self.generation_finished()
            return

        json_path = os.path.join('./json/', json_filename)

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                prompt_workflow = json.load(f)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read or parse JSON file: {e}")
            self.generation_finished()
            return

        try:
            ws = websocket.WebSocket()
            ws.connect(f"ws://{COMFYUI_ADDRESS}/ws?clientId={CLIENT_ID}")
            images = get_images(ws, prompt_workflow)
            ws.close()

            # Display the first image found
            for node_id in images:
                for image_data in images[node_id]:
                    self.display_image(image_data)
                    return # Stop after displaying the first image
            
            messagebox.showinfo("Info", "Image generation complete, but no image was returned.")

        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate image: {e}")
        finally:
            self.master.after(0, self.generation_finished)
            
    def display_image(self, image_data):
        """Displays the given image data in the UI."""
        try:
            img = Image.open(BytesIO(image_data))
            
            # Resize image to fit the window
            max_width = self.image_frame.winfo_width()
            max_height = self.image_frame.winfo_height()
            if max_width < 2 or max_height < 2: # Frame not rendered yet, use default
                max_width, max_height = 600, 500

            img.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)

            photo = ImageTk.PhotoImage(img)
            self.image_label.config(image=photo)
            self.image_label.image = photo # Keep a reference!
        except Exception as e:
            messagebox.showerror("Error", f"Failed to display image: {e}")

    def generation_finished(self):
        """Called when generation is done to re-enable the UI."""
        self.progress.stop()
        self.progress.pack_forget()
        self.generate_button.config(state=tk.NORMAL)


if __name__ == '__main__':
    root = tk.Tk()
    app = ComfyUI_Generator(root)
    root.mainloop()
