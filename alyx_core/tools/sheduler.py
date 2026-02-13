from datetime import datetime, timedelta
import os
import random
import time
import logging
import sys
from dotenv import load_dotenv


BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка, где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
print(ENV_PATH)
load_dotenv(ENV_PATH)

LOG_LEVEL = os.getenv("ART_COLLECTIONER_LOGLEVEL", "INFO").upper()
LOG_FILE = os.getenv("ART_COLLECTIONER_LOGFILE", "")
ART_COLLECTIONER_SCHEDULE = os.getenv("ART_COLLECTIONER_SCHEDULE", "8-9")
ART_COLLECTIONER_PERIODS = os.getenv("ART_COLLECTIONER_PERIODS", "1")

logger = logging.getLogger("art_collectioner")
logger.setLevel(LOG_LEVEL)

def get_schedule(ART_COLLECTIONER_SCHEDULE, ART_COLLECTIONER_PERIODS):
    schedule = ART_COLLECTIONER_SCHEDULE
    period_days = int(ART_COLLECTIONER_PERIODS)

    start_h, end_h = map(int, schedule.split("-"))
    logger.info(f"Составляю расписание {start_h} - {end_h} по дням  {period_days} дней")
    return start_h, end_h, period_days


def wait_until_window(start_h, end_h, period_days):
    now = datetime.now()
    today_start = now.replace(hour=start_h, minute=0, second=0, microsecond=0)
    today_end = now.replace(hour=end_h, minute=0, second=0, microsecond=0)

    # если текущее время уже за окном — переносим на следующий запуск
    if now > today_end:
        today_start += timedelta(days=period_days)
        today_end += timedelta(days=period_days)

    # выбираем случайный момент в интервале
    delta = (today_end - today_start).seconds
    launch_time = today_start + timedelta(seconds=random.randint(0, delta))
    logger.info(f"Время запуска: {launch_time.strftime('%Y-%m-%d %H:%M')}")

    wait_sec = (launch_time - now).total_seconds()
    print(
        f"⏳ Ждём {wait_sec//60:.0f} мин ({launch_time.strftime('%Y-%m-%d %H:%M')}) до запуска"
    )
    time.sleep(wait_sec)
