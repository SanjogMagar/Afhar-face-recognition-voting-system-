import cv2
import os
import numpy as np

# Path to your datasets
datasets = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\datasets"

# Initialize face recognizer
rec = cv2.face.LBPHFaceRecognizer_create()

# Haar cascade
haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
face_cascade = cv2.CascadeClassifier(haar_file)

faces = []
ids = []

for user_name in os.listdir(datasets):
    path = os.path.join(datasets, user_name)
    if not os.path.isdir(path):
        continue
    label = 1  # You can assign IDs per person; here 1 for simplicity
    for image_name in os.listdir(path):
        img_path = os.path.join(path, image_name)
        gray = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        face = gray
        faces.append(face)
        ids.append(label)

if len(faces) == 0:
    print("❌ No faces found to train!")
    exit()

# Train recognizer
rec.train(faces, np.array(ids))

# Save trained model
trainer_path = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\trainer.yml"
rec.write(trainer_path)

print(f"✅ Training completed. Model saved at {trainer_path}")
