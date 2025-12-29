import cv2
import numpy as np
import os

# ---------------- Aadhaar Verification ----------------
a = input("Enter Aadhaar number: ").strip()

if len(a) != 12 or not a.isdigit():
    print("❌ Enter a valid 12-digit Aadhaar number")
    exit()

print("1 for Vote")
print("2 for Other Services")
b = input("Please Enter your Service Number: ")

# ---------------- Load Haar Cascade ----------------
haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
face_cascade = cv2.CascadeClassifier(haar_file)

if face_cascade.empty():
    print("❌ Haar cascade not loaded")
    exit()

# ---------------- Load Face Recognizer ----------------
rec = cv2.face.LBPHFaceRecognizer_create()

# UPDATE THIS PATH if needed
model_path = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\trainer.yml"

if not os.path.isfile(model_path):
    print("❌ Face model not found:", model_path)
    exit()

rec.read(model_path)

font = cv2.FONT_HERSHEY_COMPLEX

# ---------------- Start Camera ----------------
cap = cv2.VideoCapture(0)

print("📷 Camera started. Press Q to quit.")

while True:
    ret, img = cap.read()
    if not ret:
        print("❌ Camera error")
        break

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 5)

    for (x, y, w, h) in faces:
        cv2.rectangle(img, (x, y), (x + w, y + h), (255, 0, 0), 2)

        face_roi = gray[y:y + h, x:x + w]
        face_roi = cv2.resize(face_roi, (130, 100))

        id, conf = rec.predict(face_roi)

        if conf < 70:   # Lower = better match
            if id == 1:
                name = "Sanjog"
                print("✅ Face verified. You can proceed.")
            else:
                name = "Unknown"
        else:
            name = "Unknown"

        cv2.putText(img, name, (x, y + h + 20),
                    font, 0.6, (0, 255, 0), 2)

    cv2.imshow("Face Verification", img)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
