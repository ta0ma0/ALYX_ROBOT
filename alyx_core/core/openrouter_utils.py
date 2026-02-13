import requests
from dotenv import load_dotenv
from prompts.alyx_generic import PROMPT_ALYX1
import os
import json


BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

OPEN_ROUTER_API = os.getenv("OPEN_ROUTER_API")
MODEL_NAME = os.getenv("OPEN_ROUTER_MODEL", "google/gemini-2.5-flash")

API_URL = "https://openrouter.ai/api/v1/chat/completions"


def generate_response_openrouter(prompt_text: str, max_tokens: int = 2000) -> str:
    """
    Генерирует ответ от модели через OpenRouter API.
    Возвращает строку в формате, совместимом с другими модулями.
    """
    try:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPEN_ROUTER_API}",
            # Эти заголовки опциональны, можно подставить свои значения
            "HTTP-Referer": "http://localhost",  
            "X-Title": "ALYX-Agent"
        }

        payload = {
            "model": MODEL_NAME,
            "messages": [
                {
                    "role": "user",
                    "content": PROMPT_ALYX1 + "\n\n" + prompt_text
                }
            ],
            "max_tokens": max_tokens
        }

        response = requests.post(API_URL, headers=headers, data=json.dumps(payload), timeout=60)

        if response.status_code != 200:
            print(f"Ошибка OpenRouter API {response.status_code}: {response.text}")
            return ""

        data = response.json()

        # OpenRouter возвращает OpenAI-совместимый формат
        if "choices" in data and isinstance(data["choices"], list) and data["choices"]:
            msg = data["choices"][0].get("message", {})

            if "content" in msg:
                return msg["content"].strip()

        print(f"OpenRouter API вернул неожиданный формат: {data}")
        return ""

    except Exception as e:
        print(f"Ошибка при взаимодействии с OpenRouter API: {e}")
        return ""
