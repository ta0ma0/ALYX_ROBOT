import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.message import Message
from email.header import decode_header, Header
from typing import Optional
from email.utils import parseaddr
import os
from dotenv import load_dotenv
import requests
import random
import base64
from email.mime.image import MIMEImage

import sys


load_dotenv()

SAVE_DIR = "tools/data/photos/mars"
SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")
RECIPIENT_USER = os.getenv("RECIPIENT_USER")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")

load_dotenv(ENV_PATH)

NASA_API_KEY = os.getenv("NASA_API_KEY")
BASE_URL = "https://api.nasa.gov/mars-photos/api/v1"


def send_first_email(subject: str, body: str, img_path: str | None = None) -> bool:
    try:
        msg = MIMEMultipart("related")
        msg['Subject'] = Header(subject, 'utf-8')
        msg['From'] = SENDER_USER
        msg['To'] = RECIPIENT_USER

        alt = MIMEMultipart("alternative")
        msg.attach(alt)

        html = f"<p>{body}</p>"
        if img_path:
            html += '<p><img src="cid:myimage"></p>'

        alt.attach(MIMEText(html, "html", "utf-8"))

        if img_path:
            with open(img_path, "rb") as f:
                img = MIMEImage(f.read(), _subtype="jpeg")
                img.add_header("Content-ID", "<myimage>")
                msg.attach(img)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            # server.starttls()
            # server.login(SENDER_USER, SENDER_PASS)
            server.sendmail(SENDER_USER, [RECIPIENT_USER], msg.as_string())

        print("Письмо успешно отправлено.")
        return True
    except Exception as e:
        print("Ошибка:", e)
        return False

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
    "info": f"📸 Марсоход: {photo['rover']}, Камера: {photo['camera']}\n"
            f"Дата на Земле: {photo['earth_date']}, Sol: {photo['sol']}\n"
            f"Файл сохранён: {photo['saved_path']}\n"
            f"URL: {photo['img_src']}",
    "path": photo['saved_path'],
    "base64": photo['base64']}

if __name__ == "__main__":
    photo = get_latest_mars_photo("curiosity")
    if photo:
        send_first_email("Фото с Марса", photo["info"], photo["path"])
