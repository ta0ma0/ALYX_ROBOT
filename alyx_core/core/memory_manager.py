import os
import uuid
import json
import logging
import traceback
from datetime import datetime
from typing import List, Dict, Any, Optional
from core.openrouter_utils import generate_response_openrouter as generate_response_ollama
from dotenv import load_dotenv
import email
from email.header import decode_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime


import chromadb
from chromadb.utils import embedding_functions

"""В этом модуле реализована возможность "запоминания" данных из переписки. 
   Но не реализован механизм "воспоминания", над которым надо ещё поработать
"""

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # папка где лежит скрипт
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # поднимаемся на уровень выше
ENV_PATH = os.path.join(ROOT_DIR, ".env")
load_dotenv(ENV_PATH)

OPEN_ROUTER_API = os.getenv("OPEN_ROUTER_API")
MODEL_NAME = os.getenv("OPEN_ROUTER_MODEL", "google/gemini-2.5-flash")

API_URL = "https://openrouter.ai/api/v1/chat/completions"


logger = logging.getLogger("alyx.chroma.debug")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

DB_PATH = "../alyx_db/chroma_db/chroma.sqlite3"

def abs_path(p: str) -> str:
    return os.path.abspath(p)

# Создаём клиент
try:
    logger.info("Создаём chroma PersistentClient по пути: %s", DB_PATH)
    chroma_client = chromadb.PersistentClient(path=DB_PATH)
    logger.info("Chroma version: %s", getattr(chromadb, "__version__", "unknown"))
except Exception:
    logger.exception("Не удалось создать chroma PersistentClient")
    raise

# Попробуем получить/создать коллекцию
try:
    collection = chroma_client.get_or_create_collection(
        name="alyx_memory",
        metadata={"hnsw:space": "cosine"}
    )
    logger.info("Коллекция готова: %s", getattr(collection, "name", "alyx_memory"))
except Exception:
    logger.exception("Не удалось получить/создать коллекцию")
    raise

# Попытка инициализировать embedder (SentenceTransformer)
try:
    default_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )
    logger.info("Embedder инициализирован: %s", default_ef)
except Exception:
    logger.exception("Не удалось инициализировать SentenceTransformerEmbeddingFunction")
    default_ef = None

def decode_mime_words(s: Optional[str]) -> str:
    """Декодирует заголовки письма в нормальную строку."""
    if not s:
        return ""
    decoded = []
    for word, encoding in decode_header(s):
        if isinstance(word, bytes):
            decoded.append(word.decode(encoding or "utf-8", errors="ignore"))
        else:
            decoded.append(word)
    return "".join(decoded)


def get_email_body(msg: email.message.Message) -> str:
    """Извлекает текстовую часть письма (text/plain или text/html → text)."""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_dispo = str(part.get("Content-Disposition"))
            if content_type == "text/plain" and "attachment" not in content_dispo:
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
        # fallback: если только html
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
    else:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="ignore")
    return ""

class MemoryManager:
    def __init__(self):
        self.client = chroma_client
        self.collection = collection
        self.embedder = default_ef

    def _generate_metadata(self, text: str, source: str, role: str) -> Dict[str, Any]:
        logger.debug("Генерация метаданных для текста длиной %d", len(text))
        meta_from_llm = None
        if generate_response_ollama is not None:
            try:
                prompt = (
                    "Верни JSON с полями: topic, mood, tags (list), importance (0-1), "
                    "recall_type, summary для следующего текста:\n\n" + text[:800]
                )
                raw = generate_response_ollama(prompt)
                logger.debug("LLM вернула: %s", raw)
                meta_from_llm = json.loads(raw)
            except Exception:
                logger.debug("LLM не вернула корректный JSON, используем fallback", exc_info=True)

        if not isinstance(meta_from_llm, dict):
            meta_from_llm = {
                "topic": "general",
                "mood": "neutral",
                "tags": [],
                "importance": 0.5,
                "recall_type": "episodic",
                "summary": text[:150] + "..." if len(text) > 150 else text
            }

        meta_from_llm.update({
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": source,
            "role": role,
        })

        if isinstance(meta_from_llm.get("tags"), list):
            meta_from_llm["tags"] = ", ".join(meta_from_llm["tags"])

        logger.debug("Сформированные метаданные: %s", meta_from_llm)
        return meta_from_llm

    def add_record(self, text: str, source: str = "email", role: str = "alyx") -> str:
        record_id = str(uuid.uuid4())
        logger.info("Добавление записи id=%s len=%d", record_id, len(text))

        metadata = self._generate_metadata(text, source, role)

        if self.embedder is None:
            logger.error("Embedder не инициализирован — запись не будет добавлена")
            raise RuntimeError("Embedder not initialized")

        # Вычисляем эмбеддинг и логируем форму/тип
        try:
            emb_result = self.embedder([text])
            embedding = emb_result[0] if isinstance(emb_result, (list, tuple)) else emb_result
            try:
                emb_len = len(embedding)
            except Exception:
                emb_len = "unknown"
            logger.debug("Эмбеддинг: type=%s len=%s", type(embedding), emb_len)
        except Exception:
            logger.exception("Ошибка при вычислении эмбеддинга")
            raise

        # Пытаемся добавить в коллекцию
        try:
            self.collection.add(
                ids=[record_id],
                documents=[text],
                embeddings=[embedding],
                metadatas=[metadata],
            )
            logger.info("Вызов collection.add завершился успешно для id=%s", record_id)
        except Exception:
            logger.exception("Ошибка при collection.add (возможна несовместимость формата)")
            raise

        # Если доступен persist - вызвать
        try:
            if hasattr(self.client, "persist"):
                logger.debug("Вызываем client.persist() для сохранения на диск")
                self.client.persist()
                logger.info("client.persist() выполнен")
        except Exception:
            logger.exception("client.persist() выбросил исключение (не обязательно критично)")

        # Проверка наличия записи: сперва через get(ids=[...])
        try:
            logger.debug("Пытаемся подтвердить добавление через collection.get(ids=[...])")
            res = self.collection.get(ids=[record_id], include=["documents", "metadatas"])
            logger.debug("Результат get(ids): %r", res)

            found = bool(res.get("ids"))
            if found and record_id in res.get("ids", []):
                logger.info("Запись %s подтверждена в коллекции", record_id)
            else:
                logger.warning("Запись %s не найдена через get(ids) — попробуем query()", record_id)
                qres = self.collection.query(query_embeddings=[embedding], n_results=3, include=["ids", "distances"])
                logger.debug("Результат query после add: %r", qres)
        except Exception:
            logger.exception("Не удалось проверить запись (get/query упали) — см. traceback")

        return record_id

    def check_collections(self):
        logger.info("Диагностика: список коллекций и первые элементы")
        try:
            cols = self.client.list_collections()
            logger.info("Найдено коллекций: %d", len(cols))
            for c in cols:
                name = getattr(c, "name", str(c))
                logger.info(" - %s", name)
                try:
                    coll = self.client.get_collection(name)
                    sample = coll.get(limit=1, include=["ids", "documents", "metadatas"])
                    logger.info(" sample get -> %r", {k: sample.get(k) for k in ("ids", "documents", "metadatas")})
                except Exception:
                    logger.exception("Ошибка чтения содержимого коллекции %s", name)
        except Exception:
            logger.exception("Ошибка при list_collections()")

    import json

    def add_email_record(self, msg: email.message.Message, role: str = "user", extra_metadata: dict | None = None) -> str:
        parsed = self.parse_email(msg)
        record_id = str(uuid.uuid4())

        # 🧹 Безопасная сериализация references
        refs = parsed.get("references")
        if isinstance(refs, (list, tuple)):
            refs = json.dumps(refs)
        elif not isinstance(refs, str):
            refs = json.dumps([str(refs)])

        metadata = {
            "from": parsed.get("from"),
            "to": parsed.get("to"),
            "subject": parsed.get("subject"),
            "thread_id": parsed.get("thread_id"),
            "message_id": parsed.get("message_id"),
            "date": parsed.get("date"),
            "role": role,
            "references": refs,  # ✅ всегда строка
        }

        if extra_metadata:
            for k, v in extra_metadata.items():
                # приведение типов, чтобы Chroma не ругалась
                if isinstance(v, (list, dict)):
                    metadata[k] = json.dumps(v)
                else:
                    metadata[k] = v

        self.collection.add(
            ids=[record_id],
            documents=[parsed["body"]],
            metadatas=[metadata],
        )

        return record_id



    def parse_email(self, msg: email.message.Message) -> dict:
        from_ = msg.get("From")
        to = msg.get("To")
        subject = msg.get("Subject")

        message_id = msg.get("Message-ID")
        in_reply_to = msg.get("In-Reply-To")
        references = msg.get_all("References") or []

        # нормализация
        if isinstance(references, str):
            references = [references]

        thread_id = in_reply_to or (references[-1] if references else None) or message_id

        date_header = msg.get("Date")
        date = None
        if date_header:
            try:
                date = parsedate_to_datetime(date_header).isoformat()
            except Exception:
                date = date_header

        body = self._get_email_body(msg)

        return {
            "from": from_,
            "to": to,
            "subject": subject,
            "thread_id": str(thread_id) if thread_id else None,
            "message_id": str(message_id) if message_id else None,
            "date": date,
            "body": body,
            "references": references,  # оставляем как список
        }


    def _get_email_body(self, msg: email.message.Message) -> str:
        """Достаёт текстовую часть письма (без вложений)."""
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                if content_type == "text/plain":
                    try:
                        return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="ignore")
                    except Exception:
                        continue
        else:
            return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="ignore")
        return ""

    


    
