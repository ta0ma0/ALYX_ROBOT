from core.openrouter_utils import (
    generate_response_openrouter as generate_response_ollama,
)
from core.memory_manager import MemoryManager
from utils.mail_cheker import main as check_mail
from utils.mail_sender import send_email_reply
import time
import imaplib
import os
import uuid
from dotenv import load_dotenv
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import logging

logger = logging.getLogger("alyx.answer")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")
SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")


memory_manager = MemoryManager()


def answer_for_letter(body_letter: str):
    try:
        answer = generate_response_ollama(body_letter, max_tokens=600)
    except Exception as e:
        print(f"Ошибка при генерации ответа: {e}")
        logger.error("Ошибка при генерации ответа", exc_info=True)
        answer = f'У меня проблема с подключением к языковой модели, не могу ответить. Ошибка: {e}'
        return answer

    return answer


def send_email_reply_mock(
    letter: dict, answer: str, smtp_server, smtp_port, sender_user, sender_pass
):
    """
    Мок отправки письма — просто печатает результат в консоль
    """
    print("\n--- MOCK EMAIL SEND ---")
    print(f"To: {letter['from']}")
    print(f"Subject: Re: {letter['subject']}")
    print(f"Original: {letter['body']}")
    print(f"Reply: {answer}")
    print("--- END ---\n")


def check_mail_mock():
    return [
        {
            "id": 1,
            "from": "ruslan@raspberrypi",
            "subject": "Тестовое письмо от Руслана",
            "body": "Привет ALYX, это тестовое письмо для проверки памяти и отправки ответов.",
        },
        {
            "id": 2,
            "from": "friend@example.com",
            "subject": "Второе тестовое письмо",
            "body": "Привет! Давай проверим, как ALYX обрабатывает несколько писем.",
        },
    ]


def clean_header(value: str) -> str:
    if not value:
        return ""
    return str(value).replace("\r", "").replace("\n", "").strip()

def alyx_letter_constructor(parsed: dict, answer_text: str) -> EmailMessage:
    """Создаёт псевдо-письмо ALYX для добавления в память Chroma."""
    alyx_msg = EmailMessage()

    alyx_msg["Message-ID"] = make_msgid(domain="raspberrypi")
    alyx_msg["Date"] = formatdate(localtime=True)
    alyx_msg["Subject"] = "Re: " + clean_header(parsed.get("subject"))
    alyx_msg["From"] = clean_header("alyx@raspberrypi")
    alyx_msg["To"] = clean_header(parsed.get("from"))
    alyx_msg["In-Reply-To"] = clean_header(parsed.get("message_id"))
    
    refs = parsed.get("references")
    if isinstance(refs, list):
        refs = " ".join(refs)
    alyx_msg["References"] = clean_header(refs or parsed.get("message_id"))

    alyx_msg.set_content(answer_text)

    return alyx_msg


if __name__ == "__main__":
    memory_manager = MemoryManager()

    while True:
        time.sleep(60)
        letters = check_mail()
        # letters = check_mail_mock()

        if letters:
            print("\nStarting email processing loop...")
            for email_id, msg, subject, body in letters:
                # ⬇️ Сохраняем входящее письмо в Chroma
                user_record_id = memory_manager.add_email_record(msg, role="user")

                # ⬇️ Генерируем ответ ALYX
                answer = answer_for_letter(body)

                # ⬇️ Отправляем письмо через SMTP
                send_email_reply(
                    msg,  # оригинальное сообщение (для заголовков reply)
                    answer,
                    SMTP_SERVER,
                    SMTP_PORT,
                    SENDER_USER,
                    SENDER_PASS,
                )

                # ⬇️ Сохраняем ответ ALYX в Chroma как часть того же треда
                parsed = memory_manager.parse_email(msg)
                alyx_metadata_msg = {
                    "Message-ID": f"<alyx-{uuid.uuid4()}@{SENDER_USER}>",  # генерим ID для ответа
                    "In-Reply-To": parsed["message_id"],
                    "References": parsed["references"] + [parsed["message_id"]],
                    "Subject": parsed["subject"],
                    "From": SENDER_USER,
                    "To": parsed["from"],
                }

                alyx_answ_pseudo_email = alyx_letter_constructor(parsed, answer)
                memory_manager.add_email_record(
                    alyx_answ_pseudo_email, role="alyx", extra_metadata=alyx_metadata_msg
                )



