import ollama
from prompts.alyx_generic import PROMPT_ALYX1
from utils.mail_cheker import main as check_mail
from utils.mail_sender import send_email_reply
import time
import imaplib
import os
from dotenv import load_dotenv

load_dotenv()


SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")
RECIPIENT_USER = os.getenv("RECIPIENT_USER")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")

OLLAMA_HOST = "http://192.168.2.71:11434"
MODEL_NAME = "llama3:8b"
SYSTEM_PROMPT = PROMPT_ALYX1


def generate_response_ollama(prompt_text, max_tokens: int = 2000):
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


if __name__ == "__main__":
    index = 0
    SENDER_USER = "alyx"
    SENDER_PASS = "alyx123"
    IMAP_SERVER = "raspberrypi"
    IMAP_PORT = 143
    while True:

        time.sleep(10)
        new_emails = check_mail()
        if new_emails:
            print("\nStarting email processing loop...")

            # Connect to the mail server again to mark emails as seen
            mail = imaplib.IMAP4(IMAP_SERVER, IMAP_PORT)
            try:
                mail.login(SENDER_USER, SENDER_PASS)
                mail.select("INBOX")

                for email_id, original_msg, email_body in new_emails:
                    try:
                        print(
                            f"--- Calling Ollama for email ID: {email_id.decode()} ---"
                        )
                        response_text = generate_response_ollama(
                            SYSTEM_PROMPT + "\n\n" + email_body, max_tokens=600
                        )
                        send_email_reply(
                            original_msg,
                            response_text,
                            SMTP_SERVER,
                            SMTP_PORT,
                            SENDER_USER,
                            SENDER_PASS,
                        )
                        mail.store(email_id, "+FLAGS", "\\Seen")
                        print(f"Email {email_id.decode()} marked as seen.")
                    except Exception as e:
                        print(
                            f"Error during processing and response for email ID {email_id.decode()}: {e}"
                        )
                        continue

            finally: # This 'finally' block is associated with the 'try' block for mail login and selection.
                mail.logout() # Ensure logout happens even if errors occur during email processing.
        else: # This 'else' block is associated with 'if new_emails:'.
            print("\nEmail queue is empty. Will check again later.")
