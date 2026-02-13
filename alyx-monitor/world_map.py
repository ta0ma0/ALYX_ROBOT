import maxminddb
import csv
import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
import os
from collections import defaultdict

# --- КОНСТАНТЫ И ПУТИ ---
# Укажите фактический путь к скачанному SHP-файлу Natural Earth
# Например, если вы положили его в папку 'data/'
SHP_FILE_PATH = 'data/ne_110m_admin_0_countries.shp' 

# Пути к файлам данных
MMDB_PATH = 'data/GeoIP/GeoLite2-City.mmdb'
INPUT_IP_PATH = 'data/uniq_adresses.txt'
OUTPUT_CSV_PATH = 'coord_file.csv'
OUTPUT_IMG_PATH = 'world.jpg'

def get_unique_ips(input_path: str) -> list:
    """Считывает уникальные IP-адреса из входного файла."""
    unique_ips = set()
    try:
        with open(input_path, 'r') as f:
            # Используем set для автоматической уникализации
            for line in f:
                ip = line.strip()
                if ip:
                    unique_ips.add(ip)
        # Сортируем для детерминированного порядка, если это важно
        return sorted(list(unique_ips))
    except FileNotFoundError:
        print(f"Ошибка: Входной файл IP-адресов не найден: {input_path}")
        return []

def get_geo_data_from_mmdb(ip_list: list, db_path: str) -> list:
    """Получает координаты городов для списка IP-адресов."""
    cities_coords = []
    
    # Используем 'with' для автоматического закрытия базы данных MaxMind
    try:
        with maxminddb.open_database(db_path) as reader:
            for ip in ip_list:
                try:
                    data = reader.get(ip)
                    # Проверяем, что 'data' и необходимые ключи существуют
                    if data and 'city' in data and 'location' in data:
                        city = data.get('city', {}).get('names', {}).get('en')
                        lat = data.get('location', {}).get('latitude')
                        lon = data.get('location', {}).get('longitude')
                        
                        if city and lat is not None and lon is not None:
                            cities_coords.append([city, lat, lon])
                except Exception as e:
                    # Можно логировать ошибку для конкретного IP, если нужно
                    # print(f"Не удалось получить данные для IP {ip}: {e}")
                    continue
    except FileNotFoundError:
        print(f"Ошибка: База данных MaxMindDB не найдена: {db_path}")
        return []
        
    return cities_coords

def write_csv(data: list, output_path: str):
    """Записывает данные о координатах в CSV-файл."""
    if not data:
        print("Нет данных для записи в CSV.")
        return
        
    print(f"Запись {len(data)} записей в {output_path}...")
    try:
        with open(output_path, mode='w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file, delimiter=';')
            writer.writerow(['City', 'Latitude', 'Longitude'])
            writer.writerows(data)
    except IOError as e:
        print(f"Ошибка записи CSV файла: {e}")

def plot_world_map(csv_path: str, shp_path: str, img_path: str):
    """Загружает данные, строит карту и сохраняет изображение."""
    try:
        # 1. Загрузка данных координат
        data = pd.read_csv(csv_path, delimiter=';')
        
        # 2. Создание GeoDataFrame для городов
        cities_geo = gpd.GeoDataFrame(
            data, 
            geometry=gpd.points_from_xy(data['Longitude'], data['Latitude']),
            crs="EPSG:4326" # Указываем систему координат (WGS 84)
        )
        
        # 3. Загрузка данных карты мира
        # Исправлено: теперь используется SHP_FILE_PATH
        world = gpd.read_file(shp_path)
        
        # 4. Построение графика
        print("Построение карты...")
        fig, ax = plt.subplots(1, 1, figsize=(15, 9))
        
        # Фон (страны)
        world.plot(color="lightblue", edgecolor="black", ax=ax)
        
        # Точки (города)
        cities_geo.plot(color="yellow", markersize=10, ax=ax, label="Cities")
        
        # Настройки графика
        ax.set_axis_off()
        ax.set_title("Cities Mapped by IP Address Locations", fontsize=16)
        
        # Сохранение и отображение
        plt.tight_layout()
        plt.savefig(img_path)
        print(f"Карта сохранена как {img_path}")
        plt.show()

    except FileNotFoundError:
        print(f"Ошибка: Файл карты мира не найден. Проверьте путь: {shp_path}")
    except Exception as e:
        print(f"Произошла ошибка при построении карты: {e}")


# --- ГЛАВНАЯ ФУНКЦИЯ ПРОГРАММЫ ---
if __name__ == "__main__":
    # 1. Считываем уникальные IP-адреса
    print(f"Чтение IP-адресов из {INPUT_IP_PATH}...")
    unique_ips_list = get_unique_ips(INPUT_IP_PATH)
    
    if not unique_ips_list:
        print("Программа завершена.")
    else:
        print(f"Найдено {len(unique_ips_list)} уникальных IP-адресов.")
        
        # 2. Получаем геоданные
        print(f"Получение координат из MaxMind DB...")
        coordinates_data = get_geo_data_from_mmdb(unique_ips_list, MMDB_PATH)
        
        # 3. Записываем в CSV
        write_csv(coordinates_data, OUTPUT_CSV_PATH)

        # 4. Строим карту (только если CSV был успешно создан и содержит данные)
        if os.path.exists(OUTPUT_CSV_PATH) and os.path.getsize(OUTPUT_CSV_PATH) > 0:
            plot_world_map(OUTPUT_CSV_PATH, SHP_FILE_PATH, OUTPUT_IMG_PATH)