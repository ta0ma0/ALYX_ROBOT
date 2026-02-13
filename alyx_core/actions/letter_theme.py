import ollama


OLLAMA_HOST = "http://192.168.2.71:11434"
MODEL_NAME = "llama3:8b"

def generate_theme_letter_ollama(prompt_text: str, max_tokens: int = 50) -> str:
    """
    Генерирует ответ от модели Ollama с помощью официальной библиотеки.

    Args:
        prompt_text: Текст запроса к модели.
        max_tokens: Максимальное количество токенов в ответе.

    Returns:
        Сгенерированный текст ответа.
    """
    try:
        # Установка клиента Ollama с указанным хостом
        client = ollama.Client(host=OLLAMA_HOST)

        # Вызов метода chat для взаимодействия с моделью
        response = client.chat(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt_text}],
            options={"num_predict": max_tokens, "num_gpu": 20},
            stream=False,
        )

        return response["message"]["content"].strip()

    except Exception as e:
        print(f"Произошла ошибка при взаимодействии с Ollama: {e}")
        return ""