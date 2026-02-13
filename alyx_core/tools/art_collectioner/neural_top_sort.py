import os
import glob
import shutil
import joblib
import torch
import clip
import numpy as np
import random
from PIL import Image
import csv
from dotenv import load_dotenv
import sys
import subprocess
import pathlib



current_file = pathlib.Path(__file__).resolve()
ROOT_DIR = current_file.parent.parent.parent
dotenv_path = ROOT_DIR / ".env"
load_dotenv(dotenv_path)
from utils.mail_sender import (
    send_images_email,
)  # Временно, для теста, функция отрпвки должна работать в alyx_triggers

# Пути
BASE_DIR = "data/pictures/artstation/cyberpunk"
SOURCE_DIR = "data/pictures/artstation/cyberpunk/new"
ARCHIVE_DIR = "data/pictures/artstation/cyberpunk/ai_best/archive"
NEW_DIR = "data/pictures/artstation/cyberpunk/new"
DEST_DIR = os.path.join(BASE_DIR, "ai_best")
MODEL_PATH = "models/alyx_taste_model.pkl"
ai_best_dir = "data/pictures/artstation/cyberpunk/ai_best"
logs_dir = "data/pictures/artstation/cyberpunk"  # где лежат csv
# Параметры
TOP_MAIN = int(os.getenv("TOP_MAIN", 10))  # сколько лучших обязательно берём
TOP_RANDOM = int(os.getenv("TOP_RANDOM", 3))  # сколько случайных берём из top 50
TOP_POOL = int(os.getenv("TOP_POOL", 50))  # размер пула для случайных выборов
SENT_LOG = os.path.join(BASE_DIR, "sent.log")
SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")
RECIPIENT_USER = os.getenv("RECIPIENT_USER")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")
# Загружаем модель
clf = joblib.load(MODEL_PATH)

# CLIP
device = "cuda" if torch.cuda.is_available() else "cpu"
model, preprocess = clip.load("ViT-B/32", device=device)

def load_sent_files() -> set[str]:
    """Считывает список уже отправленных файлов"""
    if not os.path.exists(SENT_LOG):
        return set()
    with open(SENT_LOG, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_sent_files(files: list[str]):
    """Добавляет новые отправленные файлы в лог"""
    with open(SENT_LOG, "a", encoding="utf-8") as f:
        for fname in files:
            f.write(fname + "\n")

def clear_new_dir(DIR):
    for f in os.listdir(DIR):
        path = os.path.join(DIR, f)
        try:
            if os.path.isfile(path) or os.path.islink(path):
                os.remove(path)
            elif os.path.isdir(path):
                import shutil
                shutil.rmtree(path)
        except Exception as e:
            print(f"⚠ Не удалось удалить {path}: {e}")

def get_embedding(path):
    try:
        image = preprocess(Image.open(path).convert("RGB")).unsqueeze(0).to(device)
        with torch.no_grad():
            features = model.encode_image(image)
            features = features / features.norm(dim=-1, keepdim=True)
        return features.cpu().numpy().flatten()
    except Exception as e:
        print(f"Ошибка с файлом {path}: {e}")
        return None

def copy_files_if_not_exist(source_dir, destination_dir):
    """
    Копирует файлы из source_dir в destination_dir, пропуская те, 
    которые уже существуют в destination_dir.

    Аргументы:
    - source_dir (str): Путь к исходной директории.
    - destination_dir (str): Путь к целевой директории.
    """
    # Создаем целевую директорию, если она не существует
    os.makedirs(destination_dir, exist_ok=True)

    # Получаем список всех файлов в исходной директории
    files_to_copy = os.listdir(source_dir)

    for filename in files_to_copy:
        source_path = os.path.join(source_dir, filename)
        destination_path = os.path.join(destination_dir, filename)

        # Проверяем, является ли путь файлом, и существует ли он в целевой директории
        if os.path.isfile(source_path) and not os.path.exists(destination_path):
            try:
                shutil.copy2(source_path, destination_path)
                print(f"Файл '{filename}' скопирован.")
            except Exception as e:
                print(f"Ошибка при копировании файла '{filename}': {e}")
        elif os.path.exists(destination_path):
            print(f"Файл '{filename}' уже существует, пропуск.")





def prepare_email_images(ai_best_dir: str, logs_dir: str) -> list[tuple[str, str]]:
    """
    Собирает список кортежей (img_path, full_link) для отправки писем.
    ai_best_dir — каталог с отобранными картинками
    logs_dir — каталог с csv логами
    """
    # 1. Считываем все CSV
    file_to_link = {}
    for csv_path in glob.glob(os.path.join(logs_dir, "*.csv")):
        try:
            with open(csv_path, newline="", encoding="utf-8") as f:
                reader = csv.reader(f)
                for row in reader:
                    if not row or len(row) < 2:
                        continue
                    filename, link = row[0].strip(), row[1].strip()
                    if filename and link:
                        file_to_link[filename] = link
        except Exception as e:
            print(f"Ошибка чтения {csv_path}: {e}")

    # 2. Формируем список кортежей
    images = []
    for fname in os.listdir(ai_best_dir):
        img_path = os.path.join(ai_best_dir, fname)
        if not os.path.isfile(img_path):
            continue
        link = file_to_link.get(fname, "")  # если нет ссылки — пустая строка
        images.append((img_path, link))

    return images


def main():
    os.makedirs(DEST_DIR, exist_ok=True)
    os.makedirs(NEW_DIR, exist_ok=True)
    copy_files_if_not_exist(DEST_DIR, ARCHIVE_DIR)
    clear_new_dir(DEST_DIR)

    image_extensions = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
    files = [
        f
        for f in glob.glob(os.path.join(NEW_DIR, "**"), recursive=True)
        if os.path.isfile(f) and f.lower().endswith(image_extensions)
    ]

    print(f"Найдено файлов: {len(files)}")

    if len(files) <= TOP_MAIN + TOP_RANDOM:
        print("Файлов меньше чем нужно для выборки, копируем всё")
        selected = files
    else:
        scored = []
        for f in files:
            emb = get_embedding(f)
            if emb is not None:
                proba = clf.predict_proba([emb])[0, 1]
                scored.append((f, proba))

        scored.sort(key=lambda x: x[1], reverse=True)
        best_main = scored[:TOP_MAIN]

        pool = scored[:TOP_POOL]
        pool_paths = [p for p, _ in pool if p not in [f for f, _ in best_main]]
        random_selected = random.sample(pool_paths, min(TOP_RANDOM, len(pool_paths)))

        selected = [f for f, _ in best_main] + random_selected

    # чистим папку назначения и копируем новые best
    clear_new_dir(DEST_DIR)
    for src in selected:
        dst = os.path.join(DEST_DIR, os.path.basename(src))
        try:
            shutil.copy2(src, dst)
            print(f"Скопировано: {src} -> {dst}")
        except Exception as e:
            print(f"Ошибка копирования {src}: {e}")

    print(f"\nГотово! Скопировано {len(selected)} изображений в {DEST_DIR}")

    # --- проверка на уже отправленные ---
    sent_files = load_sent_files()
    selected_names = [os.path.basename(f) for f in selected]
    new_files = [f for f in selected_names if f not in sent_files]

    if not new_files:
        print("⚠ Новых изображений нет — письмо не отправляется")
        return []

    # Собираем кортежи только для новых файлов
    images_for_email = []
    file_to_link = {}
    for csv_path in glob.glob(os.path.join(logs_dir, "*.csv")):
        try:
            with open(csv_path, newline="", encoding="utf-8") as f:
                reader = csv.reader(f)
                for row in reader:
                    if len(row) >= 2:
                        filename, link = row[0].strip(), row[1].strip()
                        if filename and link:
                            file_to_link[filename] = link
        except Exception as e:
            print(f"Ошибка чтения {csv_path}: {e}")

    for fname in new_files:
        img_path = os.path.join(DEST_DIR, fname)
        if os.path.isfile(img_path):
            images_for_email.append((img_path, file_to_link.get(fname, "")))

    # обновляем лог
    save_sent_files(new_files)

    print(f"Будет отправлено {len(images_for_email)} новых изображений")
    return images_for_email


if __name__ == "__main__":
    images_for_email = main()

    if images_for_email:
        send_images_email(
            subject="Новая подборка арта",
            body="Привет! Смотри что нашла сегодня:",
            images=images_for_email
        )
