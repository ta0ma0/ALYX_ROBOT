import requests
import random
import os
from dotenv import load_dotenv
import base64
import random

import sys

# Добавляем корневую папку проекта в PYTHONPATH
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BASE_DIR)
from prompts.alyx_generic import PROMPT_ALYX_OBSERVATION, PROMPT_ALYX_LETTER_THEME
from alyx_core import generate_response_ollama
from actions.letter_theme import generate_theme_letter_ollama

SAVE_DIR = "tools/data/photos/mars"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")

load_dotenv(ENV_PATH)

NASA_API_KEY = os.getenv("NASA_API_KEY")
BASE_URL = "https://api.nasa.gov/mars-photos/api/v1"


def get_latest_mars_photo(rover="curiosity"):
    # 1. Создаём директории если их нет
    os.makedirs(SAVE_DIR, exist_ok=True)

    # 2. Получаем манифест миссии
    manifest_url = f"{BASE_URL}/manifests/{rover}?api_key={NASA_API_KEY}"
    manifest_resp = requests.get(manifest_url).json()

    photo_manifest = manifest_resp.get("photo_manifest", {})
    max_sol = photo_manifest.get("max_sol")

    if not max_sol:
        return None

    # 3. Берём список камер с последнего sol
    sols_info = photo_manifest.get("photos", [])
    last_sol_info = next((s for s in sols_info if s["sol"] == max_sol), None)

    if not last_sol_info:
        return None

    available_cameras = last_sol_info.get("cameras", [])
    if not available_cameras:
        return None

    # случайная камера для разнообразия
    camera = random.choice(available_cameras)

    # 4. Запрашиваем фото с выбранной камеры
    photos_url = f"{BASE_URL}/rovers/{rover}/photos?sol={max_sol}&camera={camera}&api_key={NASA_API_KEY}"
    photos_resp = requests.get(photos_url).json()

    photos = photos_resp.get("photos", [])
    if not photos:
        return None

    # случайное фото из списка
    photo = random.choice(photos)

    # 5. Сохраняем фото локально
    img_url = photo["img_src"]
    filename = f"{rover}_{photo['sol']}_{camera.lower()}.jpg"
    filepath = os.path.join(SAVE_DIR, filename)

    img_data = requests.get(img_url).content
    with open(filepath, "wb") as f:
        f.write(img_data)

    # 6. Кодируем фото в base64
    with open(filepath, "rb") as f:
        img_base64 = base64.b64encode(f.read()).decode("utf-8")

    photo = {
        "rover": rover.capitalize(),
        "camera": camera.upper(),
        "earth_date": photo["earth_date"],
        "sol": photo["sol"],
        "img_src": img_url,
        "saved_path": filepath,
        "base64": img_base64,
    }

    return {
    "info": f"\n📸 Марсоход: {photo['rover']}, Камера: {photo['camera']}\n"
            f"Дата на Земле: {photo['earth_date']}, Sol: {photo['sol']}\n"
            f"Файл сохранён: {photo['saved_path']}\n"
            f"URL: {photo['img_src']}",
    "path": photo['saved_path'],
    "base64": photo['base64']}




if __name__ == "__main__":
    photo = get_latest_mars_photo("curiosity")
    if photo:
        send_first_email("Фото с Марса", photo["info"], photo["path"])
