import requests
import datetime
from dotenv import load_dotenv
import os
import sys
import math
import logging
from tools.sheduler import get_schedule, wait_until_window

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
# sys.path.append(BASE_DIR)
load_dotenv(ENV_PATH)
# --- Логирование ---
LOG_LEVEL = os.getenv("ART_COLLECTIONER_LOGLEVEL", "INFO").upper()
LOG_FILE = os.getenv("ART_COLLECTIONER_LOGFILE", "")

logger = logging.getLogger("art_collectioner")
logger.setLevel(LOG_LEVEL)

from prompts.alyx_generic import PROMPT_ALYX_ASTEROID, PROMPT_ALYX_LETTER_THEME

# from alyx_core import generate_response_ollama
# from actions.letter_theme import generate_theme_letter_ollama
from utils.mail_sender import send_first_email


NASA_API_KEY = os.getenv("NASA_API_KEY")
CRITICAL_DISTANCE_KM = os.getenv("CRITICAL_DISTANCE_KM")
CRITICAL_DIAMETER_M = os.getenv("CRITICAL_DIAMETER_M")

CRITICAL_DIAMETER_INFO = os.getenv("CRITICAL_DIAMETER_INFO")
CRITICAL_DISTANCE_INFO_KM = os.getenv("CRITICAL_DISTANCE_INFO_KM")

CRITICAL_DIAMETER_ALERT = os.getenv("CRITICAL_DIAMETER_ALERT")
CRITICAL_DISTANCE_ALERT_KM = os.getenv("CRITICAL_DISTANCE_ALERT_KM")

ASTEROIDS_SCANNER_SCHEDULE=os.getenv("ASTEROIDS_SCANNER_SCHEDULE", "8-9")
ASTEROIDS_SCANNER_PERIOD=os.getenv("ASTEROIDS_SCANNER_PERIOD", "1")



def parse_float(value):
    """Преобразует строку/число в float. Возвращает NaN при ошибке."""
    try:
        return float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return float("nan")


def classify_asteroid(diameter_m, distance_km, is_hazardous):
    """Возвращает уровень опасности: None | 'info' | 'alert'."""
    if not is_hazardous:
        return None

    if diameter_m >= parse_float(
        CRITICAL_DIAMETER_ALERT
    ) and distance_km <= parse_float(CRITICAL_DISTANCE_ALERT_KM):
        return "alert"
    elif diameter_m >= parse_float(
        CRITICAL_DIAMETER_INFO
    ) and distance_km <= parse_float(CRITICAL_DISTANCE_INFO_KM):
        return "info"
    logger.info("Classify asteroid")
    return None


def get_upcoming_asteroids(api_key=NASA_API_KEY, days=7):
    today = datetime.date.today()
    end_date = today + datetime.timedelta(days=days)

    url = (
        "https://api.nasa.gov/neo/rest/v1/feed"
        f"?start_date={today}&end_date={end_date}&api_key={api_key}"
    )
    proxies = {
        "http": "socks5h://localhost:1080",
        "https": "socks5h://localhost:1080",
    }
    try:
        resp = requests.get(url, timeout=25)
        logger.info(f"Requset to API without proxy: {resp.status_code}")
        if resp.status_code == 403:  # доступ запрещён → пробуем через прокси
            resp = requests.get(url, proxies=proxies, timeout=25)
            logger.info(f"Requset to API with proxy: {resp.status_code}")
    except requests.RequestException:
        # на случай сетевой ошибки сразу пробуем через прокси
        resp = requests.get(url, proxies=proxies, timeout=25)

    results = {"alert": [], "info": []}
    data = resp.json()

    for date, asteroids in data.get("near_earth_objects", {}).items():
        for a in asteroids:
            cad_list = a.get("close_approach_data", [])
            if not cad_list:
                continue

            for approach in cad_list:
                miss_km = parse_float(
                    approach.get("miss_distance", {}).get("kilometers")
                )
                diameter_max_m = parse_float(
                    a.get("estimated_diameter", {})
                    .get("meters", {})
                    .get("estimated_diameter_max")
                )

                if math.isnan(miss_km) or math.isnan(diameter_max_m):
                    continue

                hazard = a.get("is_potentially_hazardous_asteroid", False)
                level = classify_asteroid(diameter_max_m, miss_km, hazard)

                if level:
                    results[level].append(
                        {
                            "name": a.get("name"),
                            "date": approach.get("close_approach_date"),
                            "distance_km": miss_km,
                            "diameter_m": diameter_max_m,
                            "url": a.get("nasa_jpl_url"),
                        }
                    )
    return results


def generate_alert_email(results):
    """Формирует письмо для ALYX на основе найденных астероидов."""
    if not results["alert"] and not results["info"]:
        return None

    subject = "☄️ ALYX: Космическое сближение"
    body_lines = []

    if results["alert"]:
        body_lines.append("⚠️ СЕНСАЦИЯ: потенциально опасные астероиды:\n")
        for a in results["alert"]:
            body_lines.append(
                f"- {a['name']} ({a['diameter_m']:.0f} м), "
                f"{a['date']}, дистанция {a['distance_km']:.0f} км\n"
                f"Подробнее: {a['url']}\n"
            )

    if results["info"]:
        body_lines.append("\nℹ️ Интересные сближения:\n")
        for a in results["info"]:
            body_lines.append(
                f"- {a['name']} ({a['diameter_m']:.0f} м), "
                f"{a['date']}, дистанция {a['distance_km']:.0f} км\n\n"
                f"Подробнее: <a href='{a['url']}'>Подробнее</a>\n"
            )

    return subject, "\n".join(body_lines), a["url"]


def main():
    results = get_upcoming_asteroids()
    email = generate_alert_email(results)
    alyx_core_answer = generate_response_ollama(
        PROMPT_ALYX_ASTEROID + "\n\n" + email[1], max_tokens=2000
    )
    letter_theme = generate_theme_letter_ollama(
        PROMPT_ALYX_LETTER_THEME + "\n\n" + email[1], max_tokens=20
    )
    return letter_theme, email[2]


if __name__ == "__main__":
    start_h, end_h, period_days = get_schedule(
        ASTEROIDS_SCANNER_SCHEDULE, ASTEROIDS_SCANNER_PERIOD
    )
    logger.info(f"Start main {start_h} - {end_h} every {period_days} days")
    while True:
        wait_until_window(start_h, end_h, period_days)
        logger.info("Start main")
        results = get_upcoming_asteroids()
        email = generate_alert_email(results)
        if email:
            subject, body, link = email
            send_first_email(subject, body)
            logger.info("Send email")
        else:
            print("Ближайшие дни — без сенсаций.")
            logger.info("No asteroid for attentions.")
