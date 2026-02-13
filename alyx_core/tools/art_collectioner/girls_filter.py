import os
import shutil
import torch
import clip
from PIL import Image

# Базовая директория
SOURCE_DIR = "data/pictures/artstation/cyberpunk"

# Инициализация CLIP
device = "cuda" if torch.cuda.is_available() else "cpu"
model, preprocess = clip.load("ViT-B/32", device=device)

def prepare_text_features(queries):
    """Создаёт нормализованные текстовые эмбеддинги для заданных запросов"""
    text_tokens = clip.tokenize(queries).to(device)
    with torch.no_grad():
        text_features = model.encode_text(text_tokens)
    return text_features / text_features.norm(dim=-1, keepdim=True)

def classify_files(categories: dict[str, dict]):
    """
    Сортирует изображения по категориям. Несортированные уходят в others/.
    :param categories: словарь вида {категория: {queries: [...], threshold: float}}
    """
    # Подготовим текстовые эмбеддинги для всех категорий
    cat_features = {}
    for cat, cfg in categories.items():
        os.makedirs(os.path.join(SOURCE_DIR, cat), exist_ok=True)
        cat_features[cat] = {
            "features": prepare_text_features(cfg["queries"]),
            "threshold": cfg["threshold"]
        }

    others_dir = os.path.join(SOURCE_DIR, "others")
    os.makedirs(others_dir, exist_ok=True)

    for file in os.listdir(SOURCE_DIR):
        path = os.path.join(SOURCE_DIR, file)
        if not os.path.isfile(path):
            continue
        # пропускаем уже отсортированные
        if os.path.dirname(path) != SOURCE_DIR:
            continue

        try:
            image = preprocess(Image.open(path).convert("RGB")).unsqueeze(0).to(device)
            with torch.no_grad():
                image_features = model.encode_image(image)
            image_features /= image_features.norm(dim=-1, keepdim=True)

            best_cat = None
            best_sim = 0.0

            # проверяем по всем категориям
            for cat, data in cat_features.items():
                similarity = (image_features @ data["features"].T).max().item()
                if similarity >= data["threshold"] and similarity > best_sim:
                    best_sim = similarity
                    best_cat = cat

            if best_cat:
                print(f"[+] {file} -> {best_sim:.3f} (перемещён в {best_cat}/)")
                shutil.move(path, os.path.join(SOURCE_DIR, best_cat, file))
            else:
                print(f"[ ] {file} -> никуда не подошёл (в others/)")
                shutil.move(path, os.path.join(others_dir, file))

        except Exception as e:
            print(f"[!] Ошибка с файлом {file}: {e}")

def main():
    categories = {
        "girls": {
            "queries": ["girl", "female", "woman", "female character", "old woman", "young woman"],
            "threshold": 0.25
        },
        "weapons": {
            "queries": ["gun", "weapon", "sword", "rifle", "pistol"],
            "threshold": 0.24
        },
        "robots": {
            "queries": ["robot", "cyborg", "android", "mecha"],
            "threshold": 0.25
        },
        "city": {
            "queries": ["cityscape", "cyberpunk city", "urban"],
            "threshold": 0.30
        },
        "vehicles": {
            "queries": ["car", "motorcycle", "truck", "vehicle", "sport car"],
            "threshold": 0.26
        }
    }

    classify_files(categories)

if __name__ == "__main__":
    main()
