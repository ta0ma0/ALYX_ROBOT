import ollama
from dotenv import load_dotenv
from prompts.alyx_generic import PROMPT_ALYX1
import os


BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

OLLAMA_HOST = os.getenv("OLLAMA_HOST")
MODEL_NAME = os.getenv("MODEL_NAME")




def generate_response_ollama(prompt_text: str, max_tokens: int = 2000) -> str:
    """
    Генерирует ответ от модели Ollama с помощью официальной библиотеки.
    """
    try:
        client = ollama.Client(host=OLLAMA_HOST)

        response = client.chat(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": PROMPT_ALYX1 + '\n\n' + prompt_text}],
            options={"num_predict": max_tokens, "num_gpu": 20},
            stream=False,
        )

        # ollama>=0.2.0 возвращает объект ChatResponse
        if hasattr(response, "message") and hasattr(response.message, "content"):
            return response.message.content.strip()

        # старый формат dict
        if isinstance(response, dict) and "message" in response:
            return response["message"]["content"].strip()

        print(f"Ollama вернул неожиданный формат: {type(response)} → {response}")
        return ""

    except Exception as e:
        print(f"Ошибка при взаимодействии с Ollama: {e}")
        return ""

