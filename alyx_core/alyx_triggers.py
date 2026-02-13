import random
import time
from actions.question import letter_and_theme as question
from tools.mars_weather import main as observation
from tools.asteroids_scanner import main as observation_ateroid
from tools.artstation_collectioner import art_collectioner as art_collectioner
from typing import Callable, Dict, List
from mail_sender import send_first_email, send_images_email
import os
from dotenv import load_dotenv, find_dotenv

load_dotenv(find_dotenv())


SENDER_USER = os.getenv("SENDER_USER")
SENDER_PASS = os.getenv("SENDER_PASS")
RECIPIENT_USER = os.getenv("RECIPIENT_USER")
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = os.getenv("SMTP_PORT")

# --- Функции для каждого узла ---
# В будущем их можно вынести в директорию /actions

def topic() -> str:
    """Возвращает промпт для генерации письма на общую тему."""
    print("DEBUG: Выполняется узел 'topic'")
    # Здесь может быть логика для выбора случайной темы
    return "Сгенерируй наблюдение о цифровых паттернах. #01101"

# def observation() -> str:
#     """Возвращает промпт для генерации наблюдения."""
#     print("DEBUG: Выполняется узел 'observation'")
#     return "Замечена интересная корреляция. Проанализировать?"

def desire() -> str:
    """Возвращает промпт для генерации 'желания'."""
    print("DEBUG: Выполняется узел 'desire'")
    return "Хочу увидеть более просторный и разнообразный мир. !delta"

def support() -> str:
    """Возвращает промпт для поддержки диалога."""
    print("DEBUG: Выполняется узел 'support'")
    return "Данные обновлены. ~sync"


# Словарь, связывающий имя узла с функцией
NODE_ACTIONS: Dict[str, Callable[[], str]] = {
    "topic": topic,
    "question": question,
    "observation": observation,
    "observation_asteroid": observation_ateroid,
    "desire": desire,
    "support": support,
    "art_collectioner": art_collectioner,

}

# Возможные переходы между состояниями
TRANSITIONS = {
    "topic": ["question", "support"],
    "question": ["observation", "desire"],
    "observation": ["desire", "support"],
    "desire": ["support", "topic"],
    "support": ["topic", "art_collectioner"],
    "art_collectioner":['topic', 'question']
}

# Время последнего инициированного письма
last_mail_time = time.time()

# Текущее состояние (с чего Alyx начинает "жизнь")
current_state: str = random.choice(list(NODE_ACTIONS.keys()))


def trigger():
    """
    Решает, стоит ли Alyx писать письмо прямо сейчас.
    """
    global last_mail_time
    now = time.time()
    hours_passed = (now - last_mail_time) / 3600
    dice = random.randint(1, 6)

    hour = time.localtime().tm_hour

    # Dice trigger: выпало 1 на кубике
    if dice == 1:
        return True

    # Long silence trigger: прошло больше 12 часов
    if hours_passed > 12:
        return True

    # Time-of-day trigger: утром выше шанс
    if 6 <= hour < 9 and random.random() < 0.3:
        return True

    return False


def pick_next_state(current_state: str) -> str:
    """
    Выбирает следующее состояние из графа переходов.
    """
    return random.choice(TRANSITIONS[current_state])
    # return random.choice(TRANSITIONS['observation'])


def simulate():
    """
    Один цикл "жизни Alyx".
    Проверяет триггер и, если он сработал, выполняет действие для текущего состояния,
    а затем переходит в следующее состояние.
    """
    global current_state, last_mail_time

    if trigger():
        current_state = 'art_collectioner' # Временно для теста, потом убрать, выбираться будет автоматически по графу.
        print(f"Alyx инициирует письмо. Состояние: '{current_state}'")
        
        # Получаем и выполняем функцию для текущего состояния
        # action_function = NODE_ACTIONS[current_state]
        if current_state == 'observation':
            action_function = random.choice('observation', 'observation_asteroid') #Дополнительно ветвление к нодам, два вида observation
        else:
            action_function = NODE_ACTIONS[current_state]

        if current_state == 'art_collectioner':
            generate_letter = action_function()
            send_images_email(generate_letter[0], generate_letter[1], generate_letter[2])

        else:
        # Этот блок был изначальлно, безусловное выполнение в теле основго цикла, но логика усложнилась и теперь запускается через if. Так как разные способы отправки.
            action_function = NODE_ACTIONS['current_state']
        # action_function = NODE_ACTIONS['art_collectioner']
            generate_letter = action_function()
        # print(f"Сгенерирован промпт: '{generate_letter[:70]}...'")
            try:
                genetated_letter_img = generate_letter[2]
            except IndexError:
                genetated_letter_img = None
            send_first_email(generate_letter[0], generate_letter[1], genetated_letter_img)

        # send_first_email(subject: str, body: str, img_path: str | None = None) -> bool:
        
        # TODO: Здесь будет код для генерации полного текста и отправки письма
        
        last_mail_time = time.time()
        current_state = pick_next_state(current_state)
        print(f"Новое состояние: '{current_state}'")


if __name__ == "__main__":
    print("Alyx запущена. Наблюдаю за триггерами...\n")
    try:
        while True:
            simulate()
            time.sleep(10)  # раз в 10 секунд проверяем
    except KeyboardInterrupt:
        print("\nОстановлено.")
