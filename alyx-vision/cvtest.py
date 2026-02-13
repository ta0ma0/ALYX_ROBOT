import cv2
import time

# Замени '0' на номер твоего видеоустройства, если оно не первое
camera_port = 0
# Время ожидания для прогрева камеры (в секундах)
warmup_time = 2
# Имя файла для сохранения снимка
output_filename = "greeting_test_usb.jpg"

# Инициализация объекта VideoCapture
# cv2.CAP_ANY - универсальный бэкенд, но иногда может потребоваться
# указать конкретный (например, cv2.CAP_V4L2 для Linux)
cap = cv2.VideoCapture(camera_port)

if not cap.isOpened():
    print(f"Ошибка: Не удалось открыть камеру с портом {camera_port}")
else:
    print(f"Камера с портом {camera_port} успешно открыта.")

    # Ждем, чтобы камера прогрелась и настроилась
    print(f"Ждем {warmup_time} секунд для прогрева камеры...")
    time.sleep(warmup_time)

    # Читаем кадр из видеопотока
    ret, frame = cap.read()

    if ret:
        # Сохраняем кадр в файл
        cv2.imwrite(output_filename, frame)
        print(f"Снимок успешно сохранен как {output_filename}")
    else:
        print("Ошибка: Не удалось получить кадр с камеры.")

    # Освобождаем ресурсы
    cap.release()
    print("Ресурсы камеры освобождены.")

