import tkinter as tk
from tkinter import messagebox
import cv2
from PIL import Image, ImageTk
import os
import csv

# ---------------- Settings ----------------
datasets_path = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\datasets"
haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
face_cascade = cv2.CascadeClassifier(haar_file)
width, height = 130, 100
max_images = 30
csv_path = os.path.join(datasets_path, "user_data.csv")

# ---------------- Global Variables ----------------
cap = None
count = 1
save_path = ""
user_name = ""
service_type = ""

# ---------------- Functions ----------------
def start_camera():
    global cap, save_path, user_name, service_type, count
    user_name = aadhaar_entry.get().strip()
    service_type = service_var.get()

    if len(user_name) != 12 or not user_name.isdigit():
        messagebox.showerror("Error", "Enter a valid 12-digit Aadhaar number")
        return
    if service_type == "":
        messagebox.showerror("Error", "Select a service")
        return

    save_path = os.path.join(datasets_path, user_name)
    os.makedirs(save_path, exist_ok=True)

    # Save user info to CSV
    if not os.path.exists(csv_path):
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Aadhaar", "Service"])
    with open(csv_path, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([user_name, service_type])

    # Start camera
    global cap
    cap = cv2.VideoCapture(0)
    status_label.config(text="Camera started. Press 'Capture Image' to save faces.")
    update_frame()

def capture_image():
    global count, cap
    if cap is None:
        messagebox.showerror("Error", "Start the camera first")
        return

    ret, frame = cap.read()
    if not ret:
        messagebox.showerror("Error", "Failed to grab frame")
        return

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 4)

    for (x, y, w, h) in faces:
        face = gray[y:y+h, x:x+w]
        face = cv2.resize(face, (width, height))
        cv2.imwrite(f"{save_path}/{count}.png", face)
        status_label.config(text=f"Saved image {count}")
        count += 1
        return  # save only one face per click

    status_label.config(text="No face detected!")

def update_frame():
    if cap is None:
        return
    ret, frame = cap.read()
    if ret:
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.3, 4)
        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
        img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = ImageTk.PhotoImage(Image.fromarray(img))
        camera_label.imgtk = img
        camera_label.configure(image=img)
    root.after(10, update_frame)

def stop_camera():
    global cap
    if cap:
        cap.release()
        cap = None
    status_label.config(text="Camera stopped")

# ---------------- GUI ----------------
root = tk.Tk()
root.title("Face Capture System")

tk.Label(root, text="Enter Aadhaar Number:").pack()
aadhaar_entry = tk.Entry(root)
aadhaar_entry.pack()

service_var = tk.StringVar()
tk.Label(root, text="Select Service:").pack()
tk.Radiobutton(root, text="Vote", variable=service_var, value="Vote").pack()
tk.Radiobutton(root, text="Other Services", variable=service_var, value="Other Services").pack()

tk.Button(root, text="Start Camera", command=start_camera, bg="green", fg="white").pack(pady=5)
tk.Button(root, text="Capture Image", command=capture_image, bg="blue", fg="white").pack(pady=5)
tk.Button(root, text="Stop Camera", command=stop_camera, bg="red", fg="white").pack(pady=5)

camera_label = tk.Label(root)
camera_label.pack()

status_label = tk.Label(root, text="Fill details and start camera", fg="blue")
status_label.pack(pady=5)

root.mainloop()
if cap:
    cap.release()
cv2.destroyAllWindows()
