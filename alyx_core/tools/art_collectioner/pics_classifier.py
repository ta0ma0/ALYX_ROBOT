import os
import glob
import joblib
import torch
import clip
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import numpy as np

"""
Модуль для создания модели классификации изображений. Использует два датасета liked и disliked изображения.
Периодически модель надо будет поддтюнивать новыми изображениями. Добавлено в бэклог.
"""


# Пути к датасету
DATASET_DIR = "/home/ruslan/Pictures/Dataset/"
LIKED_DIR = os.path.join(DATASET_DIR, "liked")
DISLIKED_DIR = os.path.join(DATASET_DIR, "disliked")

# Загружаем модель CLIP
device = "cuda" if torch.cuda.is_available() else "cpu"
model, preprocess = clip.load("ViT-B/32", device=device)


def get_embeddings(image_paths, label):
    """Считает эмбеддинги для списка картинок и возвращает (X, y)."""
    X, y = [], []
    for path in image_paths:
        try:
            image = preprocess(Image.open(path).convert("RGB")).unsqueeze(0).to(device)
            with torch.no_grad():
                features = model.encode_image(image)
                features = features / features.norm(
                    dim=-1, keepdim=True
                )  # нормализация
            X.append(features.cpu().numpy().flatten())
            y.append(label)
        except Exception as e:
            print(f"Ошибка с файлом {path}: {e}")
    return X, y


# Собираем все изображения
liked_images = glob.glob(os.path.join(LIKED_DIR, "*"))
disliked_images = glob.glob(os.path.join(DISLIKED_DIR, "*"))

# Эмбеддинги
X_liked, y_liked = get_embeddings(liked_images, 1)
X_disliked, y_disliked = get_embeddings(disliked_images, 0)

X = np.vstack([X_liked, X_disliked])
y = np.array(y_liked + y_disliked)

# Делим на train/test
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Обучаем классификатор
clf = LogisticRegression(max_iter=500)
clf.fit(X_train, y_train)

# Проверяем качество
y_pred = clf.predict(X_test)
print(classification_report(y_test, y_pred))

# Сохраняем модель
os.makedirs("models", exist_ok=True)
joblib.dump(clf, "models/alyx_taste_model.pkl")
print("Модель сохранена в models/alyx_taste_model.pkl")
