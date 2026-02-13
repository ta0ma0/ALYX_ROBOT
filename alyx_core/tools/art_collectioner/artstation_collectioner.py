import os
import csv
import time
import requests
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import glob
from urllib.parse import urlparse, unquote
import re
import shutil
import platform
import random
import time
from datetime import datetime, timedelta
import logging
import sys
from tools.sheduler import get_schedule, wait_until_window, ART_COLLECTIONER_PERIODS, ART_COLLECTIONER_SCHEDULE
from tools.art_collectioner.girls_filter import main as girls_filter
from tools.art_collectioner.neural_top_sort import main as neurala_top_sort
from utils.mail_sender import send_images_email
from dotenv import load_dotenv
from webdriver_manager.firefox import GeckoDriverManager

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка, где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)


# --- Логирование ---
LOG_LEVEL = os.getenv("ART_COLLECTIONER_LOGLEVEL", "INFO").upper()
LOG_FILE = os.getenv("ART_COLLECTIONER_LOGFILE", "")

logger = logging.getLogger("art_collectioner")
logger.setLevel(LOG_LEVEL)

# формат логов: время, уровень, сообщение
formatter = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"
)

# вывод в stdout (для supervisorctl)
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(formatter)
logger.addHandler(stream_handler)

# опционально — файл
if LOG_FILE:
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)


# --- Настройки ---
URL = "https://www.artstation.com/search?sort_by=date&tags_include=cyberpunk&tags_exclude=2077,cyberpunk2077,cyberpunk%202077,CD%20Project%20RED,edgerunner,Lucy,concept,Concept%20Art,NFT,texturing,material,Texture"
SAVE_DIR = "data/pictures/artstation/cyberpunk"
WAIT_TIME = 90
NEW_DIR = os.path.join(SAVE_DIR, "new")

CHROME_DRIVER_PATH = "/usr/bin/chromedriver"
CHROME_DRIVER_PATH = "/usr/bin/chromedriver"
GECKODRIVER_PATH = "/usr/bin/geckodriver"
CHROME_BINARY_PATH = "/usr/bin/chromium-browser"

SOCKS5_PROXY = "127.0.0.1:1080"

os.makedirs(SAVE_DIR, exist_ok=True)
os.makedirs(NEW_DIR, exist_ok=True)

STOP_EXACT = {"4k", "pack", "volume", "Spectre", "Bundle", "Collection"}
STOP_PREFIX = {"vol"}
# print(ART_COLLECTIONER_PERIODS)

# --- Вспомогательные функции ---
def clear_new_dir():
    for f in os.listdir(NEW_DIR):
        path = os.path.join(NEW_DIR, f)
        try:
            if os.path.isfile(path) or os.path.islink(path):
                os.remove(path)
            elif os.path.isdir(path):
                shutil.rmtree(path)
        except Exception as e:
            print(f"⚠ Не удалось удалить {path}: {e}")
            logger.error(f"⚠ Не удалось удалить {path}: {e}")


def tokens_from_name_or_url(path_or_url: str):
    try:
        path = urlparse(path_or_url).path or path_or_url
    except Exception:
        path = path_or_url
    name = os.path.basename(unquote(path)).lower()
    name = re.sub(r"\.[a-z0-9]{1,6}$", "", name)
    return re.findall(r"[a-z0-9]+", name)


def is_commercial_bundle(
    path_or_url: str, *, title: str | None = None, alt: str | None = None
) -> bool:
    tokens = tokens_from_name_or_url(path_or_url)
    if title:
        tokens += re.findall(r"[a-z0-9]+", title.lower())
    if alt:
        tokens += re.findall(r"[a-z0-9]+", alt.lower())
    for t in tokens:
        if t in STOP_EXACT:
            return True
        for pref in STOP_PREFIX:
            if t.startswith(pref):
                return True
    raw = unquote(urlparse(path_or_url).path or path_or_url).lower()
    if re.search(
        r"(?:^|[^a-z0-9])(4k|vol(?:ume)?|pack)(?:[^a-z0-9]|$)", raw, flags=re.I
    ):
        return True
    return False


def autoscroll(pause, steps, webdriver_instance):
    print(f"Начинаю прокрутку страницы ({steps} шагов).")
    logger.info(f"Начинаю прокрутку страницы ({steps} шагов).")
    last_height = webdriver_instance.execute_script("return document.body.scrollHeight")
    for i in range(steps):
        webdriver_instance.execute_script(
            "window.scrollTo(0, document.body.scrollHeight);"
        )
        time.sleep(pause)
        new_height = webdriver_instance.execute_script(
            "return document.body.scrollHeight"
        )
        if new_height == last_height:
            print(f"Прокрутка остановлена на шаге {i+1}: достигнут конец страницы.")
            logger.info(
                f"Прокрутка остановлена на шаге {i+1}: достигнут конец страницы."
            )
            break
        last_height = new_height
    print("Прокрутка завершена.")
    logger.info("Прокрутка завершена.")


def initialize_driver_with_socks5():
    """Инициализирует Firefox с Geckodriver и SOCKS5 прокси."""
    print("Инициализация Firefox...")
    logger.info("Инициализация Firefox...")

    firefox_options = FirefoxOptions()

    # Настройки для Headless
    firefox_options.add_argument("--headless")
    firefox_options.add_argument("--window-size=1920,1080")

    # Настройка прокси (как в Варианте 1)
    firefox_options.set_preference("network.proxy.type", 1)
    firefox_options.set_preference("network.proxy.socks", SOCKS5_PROXY.split(":")[0])
    firefox_options.set_preference(
        "network.proxy.socks_port", int(SOCKS5_PROXY.split(":")[1])
    )
    firefox_options.set_preference("network.proxy.socks_version", 5)
    firefox_options.set_preference("network.proxy.socks_remote_dns", True)

    # Настройка пути к драйверу вручную
    service = FirefoxService(executable_path=GECKODRIVER_PATH)

    # Создание драйвера
    driver = webdriver.Firefox(service=service, options=firefox_options)

    return driver


def download_image(url: str, filepath: str, session: requests.Session):
    try:
        response = session.get(url, timeout=60, stream=True)
        response.raise_for_status()
        with open(filepath, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return True
    except Exception as e:
        print(f"   ❌ Ошибка при скачивании {os.path.basename(filepath)}: {e}")
        logger.error(f"   ❌ Ошибка при скачивании {os.path.basename(filepath)}: {e}")
        return False


def run_collection_logic(driver):
    session = requests.Session()
    session.proxies = {"http": SOCKS5_PROXY, "https": SOCKS5_PROXY}

    driver.set_page_load_timeout(180)
    driver.get(URL)
    print("Страница загружается, ожидаем 60 сек...")
    logger.info("Страница загружается, ожидаем 60 сек...")
    time.sleep(60)

    autoscroll(pause=10, steps=5, webdriver_instance=driver)

    try:
        WebDriverWait(driver, 120).until(
            lambda d: d.find_elements(By.CSS_SELECTOR, "projects-list-item")
        )
    except TimeoutException:
        print("Timeout ожидания элементов. Сохраняем дамп...")
        logger.error("Timeout ожидания элементов. Сохраняем дамп...")
        with open("headless_debug.html", "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        driver.save_screenshot("headless_debug.png")

    items = driver.find_elements(By.CSS_SELECTOR, "projects-list-item")
    print(f"Найдено элементов: {len(items)}")
    logger.info(f"Найдено элементов: {len(items)}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_filename = os.path.join(SAVE_DIR, f"artstation_cyberpunk_{timestamp}.csv")
    seen_links = set()
    for existing_csv in glob.glob(os.path.join(SAVE_DIR, "artstation_cyberpunk_*.csv")):
        with open(existing_csv, encoding="utf-8") as f:
            for line in f.readlines()[1:]:
                parts = line.strip().split(",")
                if len(parts) > 1:
                    seen_links.add(parts[1].strip().strip('"'))

    with open(csv_filename, mode="w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["filename", "full_link", "title", "author"])

        for i, item in enumerate(items):
            try:
                link_el = item.find_element(By.CSS_SELECTOR, "a.gallery-grid-link")
                full_link = link_el.get_attribute("href")

                img_el = item.find_element(
                    By.CSS_SELECTOR, "img.gallery-grid-background-image"
                )
                img_url = img_el.get_attribute("src")
                img_alt = img_el.get_attribute("alt")

                title_el = item.find_element(By.CSS_SELECTOR, ".gallery-grid-title")
                title = title_el.text.strip()

                author_el = item.find_element(
                    By.CSS_SELECTOR, ".gallery-grid-name span"
                )
                author = author_el.text.strip()

                if full_link in seen_links:
                    print(
                        f"[{i+1}/{len(items)}] Пропускаю уже скачанный арт: {full_link}"
                    )
                    logger.debug(
                        f"[{i+1}/{len(items)}] Пропускаю уже скачанный арт: {full_link}"
                    )
                    continue
                if is_commercial_bundle(img_url, title=title, alt=img_alt):
                    print(f"[{i+1}/{len(items)}] ⏭ Пропущено (bundle/pack): {title}")
                    logger.debug(
                        f"[{i+1}/{len(items)}] ⏭ Пропущено (bundle/pack): {title}"
                    )
                    continue

                safe_alt = "".join(
                    c if c.isalnum() or c in " _-" else "_" for c in img_alt
                )
                url_base_name = os.path.basename(urlparse(img_url).path)
                ext = os.path.splitext(url_base_name)[1] or ".jpg"

                filename = f"{safe_alt}_{timestamp}{ext}"
                filepath = os.path.join(SAVE_DIR, filename)
                new_filepath = os.path.join(NEW_DIR, filename)

                print(f"[{i+1}/{len(items)}] Сохраняю: {filename}")
                logger.debug(f"[{i+1}/{len(items)}] Сохраняю: {filename}")

                if download_image(img_url, filepath, session) and download_image(
                    img_url, new_filepath, session
                ):
                    writer.writerow([filename, full_link, title, author])
                    seen_links.add(full_link)
            except Exception as e:
                print(f"❌ Ошибка при обработке элемента {i+1}: {e}")
                logger.error(f"❌ Ошибка при обработке элемента {i+1}: {e}")
    return True


def art_collectioner():
    print("Очищаю папку NEW_DIR...")
    logger.info("Очищаю папку NEW_DIR...")
    clear_new_dir()
    print("Запускаю браузер через локальный SOCKS5...")
    logger.info("Запускаю браузер через локальный SOCKS5...")
    driver = None
    try:
        driver = initialize_driver_with_socks5()
        if run_collection_logic(driver):
            print("Сбор завершен успешно.")
            logger.info("Сбор завершен успешно.")
            return
            return []
        else:
            print("Сбор не завершен.")
            logger.info("Сбор не завершен.")
            return []
    finally:
        if driver:
            driver.quit()
        print("Работа завершена.")
        logger.info("Работа завершена.")




def main():
    start_h, end_h, period_days = get_schedule(ART_COLLECTIONER_SCHEDULE, ART_COLLECTIONER_PERIODS)

    while True:
        wait_until_window(start_h, end_h, period_days)
        images_for_email = art_collectioner()
        if os.path.isdir(NEW_DIR) and len(os.listdir(NEW_DIR)) > 0:
            try:
                girls_filter()
                images_for_email = neurala_top_sort()
                if images_for_email:
                    send_images_email(
                        subject="Новая подборка арта",
                        body="Привет! Вот что нашла:",
                        images=images_for_email,
                    )
            except Exception as e:
                print(f"Ошибка в post-обработке или отправке почты: {e}")

        # после запуска ждём до следующего окна (через period_days)
        # чтобы скрипт не крутился сразу второй раз
        tomorrow = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        next_day = tomorrow + timedelta(days=period_days)
        sleep_sec = (next_day - datetime.now()).total_seconds()
        print(f"🌙 Спим {sleep_sec//3600:.0f} ч до следующего запуска")
        time.sleep(sleep_sec)

if __name__ == "__main__":
    main()
#