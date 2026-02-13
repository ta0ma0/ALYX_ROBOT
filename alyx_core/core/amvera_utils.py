import requests
from dotenv import load_dotenv
from prompts.alyx_generic import PROMPT_ALYX1
import os
# Устарело в будущем удалить

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

AMVERA_TOKEN = os.getenv("AMVERA_TOKEN")
MODEL_NAME = os.getenv("MODEL_NAME_AMVERA", "gpt-5")  # по умолчанию gpt-5
print(AMVERA_TOKEN, MODEL_NAME)

API_URL = "https://kong-proxy.yc.amvera.ru/api/v1/models/gpt"


def generate_response_ollama(prompt_text: str, max_tokens: int = 2000) -> str:
    """
    Генерирует ответ от модели GPT через Amvera API.
    Возвращает текст в том же формате строки, что и старая версия с Ollama.
    """
    try:
        headers = {
            "Content-Type": "application/json",
            "X-Auth-Token": f"Bearer {AMVERA_TOKEN}",
        }

        payload = {
            "model": MODEL_NAME,
            "messages": [
                {
                    "role": "user",
                    "text": PROMPT_ALYX1 + "\n\n" + prompt_text
                }
            ],
            # max_tokens можно добавить, если API поддерживает
        }

        response = requests.post(API_URL, headers=headers, json=payload, timeout=60)

        if response.status_code != 200:
            print(f"Ошибка API {response.status_code}: {response.text}")
            return ""

        data = response.json()

        # Проверяем стандартный формат OpenAI-подобного ответа
        if "choices" in data and isinstance(data["choices"], list) and data["choices"]:
            msg = data["choices"][0].get("message", {})

            # поддержка обоих форматов: "text" и "content"
            if "text" in msg:
                return msg["text"].strip()
            if "content" in msg:
                return msg["content"].strip()

        print(f"Amvera API вернул неожиданный формат: {data}")
        return ""

    except Exception as e:
        print(f"Ошибка при взаимодействии с Amvera API: {e}")
        return ""
