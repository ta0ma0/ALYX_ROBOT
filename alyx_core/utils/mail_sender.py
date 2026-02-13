import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from email.message import Message
from email.header import decode_header, Header
from typing import Optional
from email.utils import parseaddr
import os
from dotenv import load_dotenv

load_dotenv()


SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")
RECIPIENT_USER = os.getenv("RECIPIENT_USER")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")

# print(SENDER_USER, SENDER_PASS, RECIPIENT_USER, SMTP_SERVER, SMTP_PORT)

def send_email_reply(
    original_msg: Message,
    reply_text: str,
    smtp_server: str,
    smtp_port: int,
    sender_user: str,
    sender_pass: str
) -> bool:
    """
    Отправляет ответное письмо на основе оригинала.

    Args:
        original_msg: Оригинальный объект email.Message.
        reply_text: Текст ответа от модели Ollama.
        smtp_server: Хост SMTP-сервера (например, 'localhost').
        smtp_port: Порт SMTP-сервера (обычно 587 или 25).
        sender_user: Имя пользователя отправителя (alyx@raspberrypi).
        sender_pass: Пароль отправителя.
    
    Returns:
        True, если письмо отправлено успешно, False в противном случае.
    """
    try:
    # Получаем данные из оригинального письма
    # Извлекаем только email-адрес из заголовка 'From'
        recipient_email = parseaddr(original_msg.get('From'))[1]

        original_subject_parts = decode_header(original_msg.get('Subject', ''))
        original_subject = "".join(
            part.decode(charset if charset else 'utf-8') if isinstance(part, bytes) else part
            for part, charset in original_subject_parts
        )
        
        # Формируем новую тему с префиксом 'Re:'
        if not original_subject.lower().startswith('re:'):
            reply_subject = f"Re: {original_subject}"
        else:
            reply_subject = original_subject

        # Создаем объект MIMEText для ответа
        msg = MIMEText(reply_text, 'plain', 'utf-8')
        msg['Subject'] = Header(reply_subject, 'utf-8')
        msg['From'] = sender_user
        msg['To'] = recipient_email
        
        # Устанавливаем In-Reply-To и References для корректного ведения переписки
        if 'Message-ID' in original_msg:
            msg['In-Reply-To'] = original_msg['Message-ID']
        
        if 'References' in original_msg:
            references = original_msg['References']
            if 'Message-ID' in original_msg:
                msg['References'] = f"{references} {original_msg['Message-ID']}"
            else:
                msg['References'] = references
        elif 'Message-ID' in original_msg:
            msg['References'] = original_msg['Message-ID']

        # Подключение к SMTP-серверу и отправка письма
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            # Для локального сервера Postfix обычно не требуется TLS/SSL
            # Если требуется, раскомментируйте следующие строки:
            # server.starttls() 
            # server.login(sender_user, sender_pass)

            print(f"Отправляю ответ на письмо от {recipient_email}...")
            server.sendmail(sender_user, [recipient_email], msg.as_string())
            print("Ответ успешно отправлен.")
            return True

    except Exception as e:
        print(f"Произошла ошибка при отправке письма: {e}")
        return False

def send_first_email(subject: str, body: str, img_path: str | None = None) -> bool:
    try:
        msg = MIMEMultipart("related")
        msg['Subject'] = Header(subject, 'utf-8')
        msg['From'] = SENDER_USER
        msg['To'] = RECIPIENT_USER

        alt = MIMEMultipart("alternative")
        msg.attach(alt)
        html_body = body.replace("\n", "<br>")
        html = f"<p>{html_body}</p>"
        if img_path:
            html += '<p><img src="cid:myimage"></p>'

        alt.attach(MIMEText(html, "html", "utf-8"))

        if img_path:
            with open(img_path, "rb") as f:
                img = MIMEImage(f.read(), _subtype="jpeg")
                img.add_header("Content-ID", "<myimage>")
                msg.attach(img)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            # server.starttls()
            # server.login(SENDER_USER, SENDER_PASS)
            server.sendmail(SENDER_USER, [RECIPIENT_USER], msg.as_string())

        print("Письмо успешно отправлено.")
        return True
    except Exception as e:
        print("Ошибка:", e)
        return False

def send_images_email(subject: str, body: str, images: list[tuple[str, str]]) -> bool:
    """
    Отправляет письмо с несколькими изображениями.
    images = [(img_path, full_link), ...]
    """
    try:
        msg = MIMEMultipart("related")
        msg['Subject'] = Header(subject, 'utf-8')
        msg['From'] = SENDER_USER
        msg['To'] = RECIPIENT_USER

        alt = MIMEMultipart("alternative")
        msg.attach(alt)

        html_body = body.replace("\n", "<br>")
        html = f"<p>{html_body}</p>"

        for idx, (img_path, full_link) in enumerate(images, start=1):
            cid = f"img{idx}"
            html += f"""
            <div style="margin:10px 0;">
                <p><a href="{full_link}" target="_blank">Оригинал работы</a></p>
                <img src="cid:{cid}" style="max-width:600px;"><br>
            </div>
            """

        alt.attach(MIMEText(html, "html", "utf-8"))

        # прикрепляем сами картинки
        for idx, (img_path, _) in enumerate(images, start=1):
            cid = f"img{idx}"
            with open(img_path, "rb") as f:
                img = MIMEImage(f.read(), _subtype="jpeg")
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=os.path.basename(img_path))
                msg.attach(img)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            # server.starttls()
            # server.login(SENDER_USER, SENDER_PASS)
            server.sendmail(SENDER_USER, [RECIPIENT_USER], msg.as_string())
            print("Письмо успешно отправлено.")
        return True
    except Exception as e:
        print("Ошибка:", e)
        return False

if __name__ == "__main__":
    send_first_email("Тема письма", "Текст письма")