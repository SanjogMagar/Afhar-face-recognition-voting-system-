import cv2
import os
import tkinter as tk
from PIL import Image, ImageTk

# ---------- SETTINGS ----------
user_name = input("Enter your name: ").strip()

base_path = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\datasets"
save_path = os.path.join(base_path, user_name)
os.makedirs(save_path, exist_ok=True)

haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
face_cascade = cv2.CascadeClassifier(haar_file)

width, height = 130, 100
count = 1
max_images = 30
# -----------------------------

# Start camera
cap = cv2.VideoCapture(0)

# ---------- GUI ----------
root = tk.Tk()
root.title("Face Capture System")

label = tk.Label(root)
label.pack()

status = tk.Label(root, text="Click 'Capture Image' to save", fg="blue")
status.pack()

def capture_image():
    global count
    if count > max_images:
        status.config(text="Image limit reached!", fg="red")
        return

    ret, frame = cap.read()
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 4)

    for (x, y, w, h) in faces:
        face = gray[y:y+h, x:x+w]
        face = cv2.resize(face, (width, height))
        cv2.imwrite(f"{save_path}/{count}.png", face)
        status.config(text=f"Saved image {count}", fg="green")
        count += 1
        return

    status.config(text="No face detected!", fg="red")

def update_frame():
    ret, frame = cap.read()
    frame = cv2.flip(frame, 1)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 4)
    for (x, y, w, h) in faces:
        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

    img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = ImageTk.PhotoImage(Image.fromarray(img))
    label.imgtk = img
    label.configure(image=img)

    root.after(10, update_frame)

btn = tk.Button(root, text="Capture Image", command=capture_image, bg="green", fg="white", font=("Arial", 12))
btn.pack(pady=10)

update_frame()
root.mainloop()

cap.release()
cv2.destroyAllWindows()
