import sqlite3
import os
import re

# --- КОНСТАНТЫ ---
DB_NAME = './data/alyx_traffic.db'
OUTPUT_FILE = 'data/uniq_adresses.txt'
# Регулярное выражение для проверки, является ли строка корректным IPv4-адресом
# (хотя база данных должна хранить корректные данные, это добавит надежности)
IPV4_REGEX = re.compile(r'^(\d{1,3}\.){3}\d{1,3}$') 

def ensure_output_directory(filepath):
    """Создает директорию для выходного файла, если она не существует."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)

def extract_unique_ipv4_from_db(db_name: str, output_file: str):
    """
    Подключается к базе данных, извлекает уникальные dst_ip
    и записывает их в файл.
    """
    
    ensure_output_directory(output_file)
    
    print(f"Подключение к базе данных: {db_name}")
    try:
        conn = sqlite3.connect(db_name)
        cur = conn.cursor()
    except sqlite3.Error as e:
        print(f"Ошибка при подключении к базе данных: {e}")
        return

    # 1. Запрос к базе данных
    # Используем DISTINCT для получения только уникальных значений
    query = "SELECT DISTINCT dst_ip FROM connections WHERE dst_ip IS NOT NULL"
    
    try:
        cur.execute(query)
        # Извлекаем все результаты
        results = cur.fetchall()
        
    except sqlite3.OperationalError as e:
        print(f"Ошибка выполнения запроса (возможно, отсутствует таблица 'connections'): {e}")
        conn.close()
        return

    # 2. Обработка и запись в файл
    count = 0
    unique_ips = set()
    
    print(f"Найдено {len(results)} уникальных (до фильтрации) адресов.")
    
    with open(output_file, 'w') as f:
        for row in results:
            ip = row[0].strip() if row[0] else None
            
            # Проверка на корректность и уникальность (хотя DISTINCT уже был)
            if ip and IPV4_REGEX.match(ip) and ip not in unique_ips:
                f.write(ip + '\n')
                unique_ips.add(ip)
                count += 1
                
    # 3. Закрытие соединения
    conn.close()
    
    print("-" * 30)
    print(f"✅ Готово!")
    print(f"Уникальные IPv4 адреса записаны в: {output_file}")
    print(f"Всего записано адресов: {count}")
    print("-" * 30)

# --- ЗАПУСК СКРИПТА ---
if __name__ == "__main__":
    extract_unique_ipv4_from_db(DB_NAME, OUTPUT_FILE)