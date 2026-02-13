import requests
import json
import os
from dotenv import load_dotenv


import sys

# Добавляем корневую папку проекта в PYTHONPATH
sys.path.append(BASE_DIR)
from prompts.alyx_generic import PROMPT_ALYX_OBSERVATION, PROMPT_ALYX_LETTER_THEME
# from alyx_core import generate_response_ollama
# from actions.letter_theme import generate_theme_letter_ollama
from tools.mars_photo import get_latest_mars_photo
from utils.mail_sender import send_images_email
from alyx_db.dal import ALYXMemory


SAVE_DIR = "tools/data/photos/mars"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
USER_NAME = os.getenv("USER_NAME", "")


load_dotenv(ENV_PATH)

NASA_API_KEY = os.getenv("NASA_API_KEY")



# URL NASA InSight Weather API
url = f"https://api.nasa.gov/insight_weather/?api_key={NASA_API_KEY}&feedtype=json&ver=1.0"

# Имя файла для сохранения
output_file = "tools/data/mars_weather.json"

def fetch_and_save_weather():
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()  # проверяем успешность запроса
        data = response.json()

        # сохраняем в файл в читаемом виде
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

        print(f"✅ Данные успешно сохранены в {output_file}")

    except requests.exceptions.RequestException as e:
        print(f"⚠ Ошибка при запросе: {e}")





def parse_mars_weather(file_path="mars_weather.json"):
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Получаем список солов
    sol_keys = data.get("sol_keys", [])
    if not sol_keys:
        print("❌ Нет данных о Солнцах (sol_keys пуст).")
        return

    # Берём последний Сол (актуальные данные)
    latest_sol = sol_keys[-1]
    sol_data = data.get(latest_sol, {})

    # Достаём показатели (с проверками)
    temperature = sol_data.get("AT", {}).get("av", None)
    pressure = sol_data.get("PRE", {}).get("av", None)
    wind_speed = sol_data.get("HWS", {}).get("av", None)
    wind_dir = sol_data.get("WD", {}).get("most_common", {}).get("compass_point", None)
    season = sol_data.get("Season", None)

      # Формируем многострочный текст
    report_lines = [f"📡 Погода на Марсе, Сол {latest_sol}:"]
    if temperature is not None:
        report_lines.append(f"🌡 Средняя температура: {temperature:.2f} °C")
    if pressure is not None:
        report_lines.append(f"📊 Давление: {pressure:.2f} Па")
    if wind_speed is not None:
        report_lines.append(f"💨 Средняя скорость ветра: {wind_speed:.2f} м/с")
    if wind_dir:
        report_lines.append(f"🧭 Направление ветра: {wind_dir}")
    if season:
        report_lines.append(f"🍂 Сезон: {season}")
    ALYXMemory().add_mars_weather(latest_sol, sol_data.get("First_UTC", None), temperature, pressure, wind_speed)
    report = "\n".join(report_lines)
    return report


def _observation():
    response = generate_response_ollama(PROMPT_ALYX_OBSERVATION + '\n\n' + parse_mars_weather(), max_tokens=500)
    return response

def letter_and_theme():
    # letter = _observation()
    letter = f"Привет {USER_NAME},  я заглянула к NASA сегодня на Марсе погода такая\n\n" + parse_mars_weather()
    # theme_letter = generate_theme_letter_ollama(PROMPT_ALYX_LETTER_THEME + '\n\n' + letter, max_tokens=20)
    theme_letter = "Новости с Марса"
    photo = get_latest_mars_photo("curiosity")
    return [theme_letter, letter, (photo["info"], photo["path"])]

def main():
    fetch_and_save_weather()
    theme, letter, (info, path) = letter_and_theme()
    send_images_email(theme, letter, [(path, info)])
    return True


if __name__ == "__main__":
    main()