import os
import time
import random
import wave
import logging
import subprocess
from dotenv import load_dotenv

# Импорт Piper для озвучки (предполагается, что piper установлен в venv или глобально)
from piper import PiperVoice
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
# Импорты из твоего проекта
from core.openrouter_utils import generate_response_openrouter as generate_response_llm
# Импорт промпта (предполагаем, что файл prompts/alyx_generic.py существует)
from prompts.alyx_generic import PROMPT_ALYX_SPEECH

# Настройка путей
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит этот скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # корень проекта
ENV_PATH = os.path.join(ROOT_DIR, ".env")

# Путь к модели голоса и конфигу (Обязательно проверь, где лежат файлы .onnx и .onnx.json!)
# Я предполагаю, что они лежат в папке models в корне проекта, но можно поменять путь.
MODEL_PATH = os.path.join(ROOT_DIR, "models", "ru_RU-irina-medium.onnx")
TEMP_AUDIO_FILE = os.path.join(BASE_DIR, "temp_speech.wav")

# Загрузка переменных окружения
load_dotenv(ENV_PATH)

# Настройка доступа к звуку для cron (очень важно для aplay/pulse)
# 1000 - это обычно UID пользователя pi, проверь командой `id -u pi` если сомневаешься
os.environ["PULSE_SERVER"] = "unix:/run/user/1000/pulse/native"

# Настройка логгера
logger = logging.getLogger("alyx.speech")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

def main():
    logger.info("Скрипт запущен. Начинаем фазу ожидания.")

    # 1. Случайная задержка (от 10 до 45 минут)
    # 10 мин = 600 сек, 45 мин = 2700 сек
    delay_seconds = random.randint(600, 2700)
    
    # Для отладки можно уменьшить время
    # delay_seconds = 5 
    
    wait_minutes = round(delay_seconds / 60, 1)
    logger.info(f"Ждем {wait_minutes} минут перед генерацией...")
    
    time.sleep(delay_seconds)

    # 2. Генерация текста
    logger.info("Время пришло! Генерируем текст...")
    try:
        # Передаем системный промпт как сообщение для генерации
        generated_text = generate_response_llm(PROMPT_ALYX_SPEECH, max_tokens=600)
        
        if not generated_text:
            logger.warning("LLM вернула пустой ответ.")
            return

        logger.info(f"Сгенерировано: {generated_text[:100]}...") # Логируем начало текста

        # 3. Синтез речи (Piper)
        logger.info("Синтезируем голос...")
        
        if not os.path.exists(MODEL_PATH):
            logger.error(f"Файл модели не найден: {MODEL_PATH}")
            return

        voice = PiperVoice.load(MODEL_PATH)
        
        with wave.open(TEMP_AUDIO_FILE, "wb") as wav_file:
            voice.synthesize_wav(generated_text, wav_file)
            
        # 4. Воспроизведение (aplay)
        logger.info("Воспроизведение...")
        # Используем subprocess для вызова aplay, это надежнее os.system
        result = subprocess.run(["aplay", "-q", TEMP_AUDIO_FILE], capture_output=True, text=True)
        
        if result.returncode != 0:
            logger.error(f"Ошибка aplay: {result.stderr}")
        else:
            logger.info("Аудио воспроизведено успешно.")

    except Exception as e:
        logger.error(f"Произошла ошибка в процессе: {e}", exc_info=True)
    
    finally:
        # Уборка: удаляем временный файл
        if os.path.exists(TEMP_AUDIO_FILE):
            os.remove(TEMP_AUDIO_FILE)
            logger.info("Временный файл удален.")

if __name__ == "__main__":
    main()
