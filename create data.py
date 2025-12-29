import cv2
import os

# Ask user name
sub_data = input("Enter your name (folder for images): ").strip()

# OpenCV built-in Haar cascade path
haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"

# Load Haar cascade
face_cascade = cv2.CascadeClassifier(haar_file)
if face_cascade.empty():
    print("Failed to load Haar cascade")
    exit()

# Dataset folder
datasets = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\datasets"
path = os.path.join(datasets, sub_data)
os.makedirs(path, exist_ok=True)

# Image size
(width, height) = (130, 100)

# Start webcam
webcam = cv2.VideoCapture(0)

print("Camera started. Press ESC to exit.")

count = 1
while count <= 30:
    ret, frame = webcam.read()
    if not ret:
        print("Failed to grab frame")
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 4)

    for (x, y, w, h) in faces:
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
        face = gray[y:y + h, x:x + w]
        face_resize = cv2.resize(face, (width, height))
        cv2.imwrite(f"{path}/{count}.png", face_resize)
        count += 1

    cv2.imshow("Face Capture", frame)

    if cv2.waitKey(10) == 27:
        break

webcam.release()
cv2.destroyAllWindows()
print(f"Captured {count-1} images in {path}")
