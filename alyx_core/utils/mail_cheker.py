import imaplib
import email
from email.header import decode_header
from email.message import Message
from typing import List, Tuple
from datetime import datetime
import os
from dotenv import load_dotenv


BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

IMAP_SERVER = os.getenv("IMAP_SERVER")
IMAP_PORT = os.getenv("IMAP_PORT")
EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASS = os.getenv("EMAIL_PASS")

# --- Проверка переменных окружения ---
REQUIRED_VARS = {"IMAP_SERVER": IMAP_SERVER, "IMAP_PORT": IMAP_PORT, "EMAIL_USER": EMAIL_USER, "EMAIL_PASS": EMAIL_PASS}
missing_vars = [key for key, value in REQUIRED_VARS.items() if value is None]
if missing_vars:
    raise EnvironmentError(
        f"Критические переменные окружения не найдены в .env файле: {', '.join(missing_vars)}"
    )



def decode_mime_words(s: str) -> str:
    """Decodes MIME-encoded words into a string."""
    decoded_parts = decode_header(s)
    decoded_string = ''
    for part, charset in decoded_parts:
        if charset:
            try:
                decoded_string += part.decode(charset)
            except UnicodeDecodeError:
                decoded_string += part.decode('latin-1', errors='replace')
        else:
            decoded_string += part.decode() if isinstance(part, bytes) else part
    return decoded_string.strip()


def get_email_body(msg: email.message.Message) -> str:
    """
    Extracts the text content from an email.Message object.
    Prefers plain-text over HTML.
    """
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition"))
            if content_type == "text/plain" and "attachment" not in content_disposition:
                try:
                    charset = part.get_content_charset()
                    body = part.get_payload(decode=True).decode(charset if charset else 'utf-8')
                    break
                except Exception as e:
                    print(f"Error decoding plain-text part: {e}")
                    continue
    else:
        try:
            charset = msg.get_content_charset()
            body = msg.get_payload(decode=True).decode(charset if charset else 'utf-8')
        except Exception as e:
            print(f"Error decoding non-multipart email: {e}")
            body = ""
    return body.strip()


def process_unseen_emails(
    imap_server: str,
    imap_port: int,
    email_user: str,
    email_pass: str,
    folder: str = 'INBOX'
) -> List[Tuple[bytes, Message, str]]:
    """
    Connects to the IMAP server, finds unseen emails,
    and returns them as a list of (email_id, Message, body_text) tuples.
    """
    mail = imaplib.IMAP4(imap_server, imap_port)
    emails_to_process = []

    try:
        mail.login(email_user, email_pass)
        mail.select(folder)

        status, messages = mail.search(None, 'UNSEEN')
        if not messages[0]:
            print("No unseen emails found.")
            return []

        email_ids = messages[0].split()
        print(f"Found {len(email_ids)} unseen emails.")

        for email_id in email_ids:
            try:
                status, data = mail.fetch(email_id, '(RFC822)')
                raw_email = data[0][1]
                msg = email.message_from_bytes(raw_email)
                email_content = get_email_body(msg)
                subject = decode_mime_words(msg['Subject'])
                
                emails_to_process.append((email_id, msg, subject, email_content))
                
                print(f"--- Processing email with ID: {email_id.decode()} ---")
                print(f"From: {decode_mime_words(msg['From'])}")
                print(f"Subject: {decode_mime_words(msg['Subject'])}")
                print(f"Content: {email_content[:150]}...")

            except Exception as e:
                print(f"Error processing email ID {email_id.decode()}: {e}")
                continue

    except imaplib.IMAP4.error as e:
        print(f"IMAP Error: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
    finally:
        # Don't logout, this should be handled in the main function to allow marking as seen
        pass
    
    return emails_to_process


def main():
    # Example usage


    print("Checking mailbox...")
    
    new_emails = process_unseen_emails(
        IMAP_SERVER, IMAP_PORT, EMAIL_USER, EMAIL_PASS
    )

    return new_emails


if __name__ == "__main__":
    main()