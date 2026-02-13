# alyx-core/actions/game_announcer_action.py
import os
import time
import random
import wave
import logging
import subprocess
from dotenv import load_dotenv

# --- Инициализация путей для импортов ---
# Это позволит импортировать модули из alyx-core/core/ и alyx-core/prompts/
import sys
from pathlib import Path
# Добавляем корень проекта в sys.path
# BASE_DIR - это alyx-core/actions/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# ROOT_DIR - это alyx-project/
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, "../../")) # Две папки вверх от actions/

sys.path.append(ROOT_DIR) # Добавляем корень проекта

# Теперь импорты будут работать
from alyx_core.core.openrouter_utils import generate_response_openrouter as generate_response_llm
from alyx_core.prompts.alyx_generic import PROMPT_ALYX_GAMES # Используем ваш промпт

# Импорт Piper для озвучки
import wave
from piper import PiperVoice # Предполагается, что piper установлен в venv или глобально

# --- Конфигурация ---
# Путь к `.env` файлу
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

# Путь к модели голоса и конфигу
MODEL_PATH = os.path.join(ROOT_DIR, "models", "ru_RU-irina-medium.onnx")
TEMP_AUDIO_DIR = os.path.join(ROOT_DIR, "temp_audio") # Новая директория для временных файлов
os.makedirs(TEMP_AUDIO_DIR, exist_ok=True) # Создаем, если ее нет

# Настройка доступа к звуку для cron/systemd (важно для aplay/pulse)
# 1000 - это обычно UID пользователя pi
# Проверьте командой `id -u pi`
os.environ["PULSE_SERVER"] = "unix:/run/user/1000/pulse/native"

# Настройка логгера
logger = logging.getLogger("alyx.speech_action")
# Отключаем базовую настройку, если она уже настроена в API/app.py
# logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def play_audio_file(filepath):
    """
    Воспроизводит аудиофайл с помощью aplay.
    """
    try:
        logger.info(f"Воспроизведение аудио: {filepath}...")
        # Используем subprocess для вызова aplay, это надежнее os.system
        result = subprocess.run(["aplay", "-q", filepath], capture_output=True, text=True)
        
        if result.returncode != 0:
            logger.error(f"Ошибка aplay (код {result.returncode}): {result.stderr}")
            return False
        else:
            logger.info("Аудио воспроизведено успешно.")
            return True
    except FileNotFoundError:
        logger.error(f"Команда 'aplay' не найдена. Убедитесь, что она установлена. (sudo apt install alsa-utils)")
        return False
    except Exception as e:
        logger.error(f"Исключение при воспроизведении аудио: {e}", exc_info=True)
        return False

def generate_and_speak_game_greeting(game_name: str, user_ip_suffix: str = None):
    """
    Генерирует приветствие для игры с помощью LLM и озвучивает его.
    :param game_name: Название игры (например, "Valheim").
    :param user_ip_suffix: Последний октет IP-адреса пользователя для персонализации.
    """
    logger.info(f"Запущена функция generate_and_speak_game_greeting для игры: '{game_name}'")

    if not os.path.exists(MODEL_PATH):
        logger.error(f"Файл модели Piper не найден: {MODEL_PATH}")
        return False

    try:
        # 1. Генерация текста с LLM
        # Создаем промпт, сочетающий базовый промпт ALYX и информацию об игре
        greeting_prompt = f"{PROMPT_ALYX_GAMES}\nИгра, в которую начал играть пользователь: {game_name}. " \
                          f"Сгенерируй короткое и дружелюбное голосовое приветствие, желающее приятной игры. " \
                          f"Если известен IP, можно упомянуть его. IP: {user_ip_suffix if user_ip_suffix else 'неизвестен'}." \
                          f"Сообщи о запуске игры {game_name} и пожелай хорошей игры."

        logger.info(f"Отправляем запрос LLM для игры: {game_name}...")
        generated_text = generate_response_llm(greeting_prompt, max_tokens=150) # Coкращаем max_tokens для быстрых ответов
        
        if not generated_text:
            logger.warning("LLM вернула пустой ответ.")
            return False

        logger.info(f"Сгенерировано: '{generated_text[:100]}...'")

        # 2. Синтез речи (Piper)
        logger.info("Синтезируем голос с Piper...")
        voice = PiperVoice.load(MODEL_PATH)
        
        # Генерируем уникальное имя для временного файла, чтобы избежать конфликтов
        temp_audio_filename = f"alyx_greeting_{int(time.time())}_{random.randint(100, 999)}.wav"
        temp_audio_filepath = os.path.join(TEMP_AUDIO_DIR, temp_audio_filename)

        with wave.open(temp_audio_filepath, "wb") as wav_file:
            voice.synthesize_wav(generated_text, wav_file)
            
        # 3. Воспроизведение (aplay)
        success = play_audio_file(temp_audio_filepath)
        
        # 4. Уборка
        if os.path.exists(temp_audio_filepath):
            os.remove(temp_audio_filepath)
            logger.debug(f"Временный аудиофайл удален: {temp_audio_filepath}")
        
        return success

    except Exception as e:
        logger.error(f"Произошла ошибка в функции 'generate_and_speak_game_greeting': {e}", exc_info=True)
        # Если здесь какая-то проблема с LLM или Piper, можно сделать фоллбэк
        fallback_message = f"Приятной игры в {game_name}!"
        logger.warning(f"Используем фоллбэк: {fallback_message}")
        # Можно даже озвучить фоллбэк, если базовая система озвучки работает:
        # Здесь потребуется дублирование логики синтеза/воспроизведения или вынесение в отдельную функцию.
        # Для простоты, пока просто логируем.
        return False


# Этот блок main() больше не нужен, так как функция будет вызываться из Flask
# if __name__ == "__main__":
#     # Для тестирования
#     generate_and_speak_game_greeting("Counter-Strike 2", "15")

    