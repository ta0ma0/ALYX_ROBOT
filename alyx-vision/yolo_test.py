import cv2
import numpy as np
import time
import os

# --- НАСТРОЙКИ ---
CAMERA_INDEX = 0             # Индекс вашей веб-камеры (0 для встроенной, 1 для внешней и т.д.)
CAMERA_WIDTH = 640           # Желаемое разрешение захвата с камеры по ширине
CAMERA_HEIGHT = 480          # Желаемое разрешение захвата с камеры по высоте

INPUT_SIZE = 640             # Размер изображения для TFLite модели (например, 320 или 640 для YOLOv8)
CONF_THRESHOLD = 0.45        # Минимальная уверенность для детекции объекта (0.0 - 1.0)
NMS_THRESHOLD = 0.25         # Порог для Non-Maximum Suppression (подавления дублирующихся рамок)

MODEL_PATH = "Yolo-v8-Detection.tflite" # Имя вашего TFLite файла модели
CLASSES_FILE = "coco_classes.txt"    # Файл с названиями классов COCO
TARGET_CLASS = 'person'      # Какой класс мы ищем для определения присутствия

# Для стабилизации определения присутствия
REQUIRED_DETECTION_CONFIRMS = 3  # Сколько кадров подряд нужно обнаружить целевой объект
REQUIRED_ABSENCE_CONFIRMS = 5    # Сколько кадров подряд нужно не обнаруживать целевой объект

# Для отображения (если есть монитор)
SHOW_FEED = False # Установите в True, если хотите видеть видео с детекциями

# --- ВЫБОР БИБЛИОТЕКИ TFLITE ---
try:
    import tensorflow as tf
    interpreter_lib = tf.lite
    interpreter_class = tf.lite.Interpreter
    print("Используется полный TensorFlow для TFLite.")
except ImportError:
    try:
        import tflite_runtime.interpreter as tflite
        interpreter_lib = tflite # Это чтобы получить доступ к tflite.OpsSet, если нужно
        interpreter_class = tflite.Interpreter
        print("Используется tflite_runtime для TFLite.")
    except ImportError:
        print("Ошибка: Не найден TensorFlow или tflite_runtime.")
        print("Пожалуйста, установите 'tensorflow' или 'tflite_runtime' (см. инструкции).")
        exit()

# --- Загрузка названий классов ---
if not os.path.exists(CLASSES_FILE):
    print(f"Ошибка: Файл классов '{CLASSES_FILE}' не найден.")
    print("Создайте coco_classes.txt с названиями классов COCO (каждый на новой строке).")
    exit()

with open(CLASSES_FILE, 'r') as f:
    class_names = [line.strip() for line in f.readlines()]
    print(f"Загружено {len(class_names)} классов.")
    if TARGET_CLASS not in class_names:
        print(f"Предупреждение: Целевой класс '{TARGET_CLASS}' не найден в coco_classes.txt.")

# --- Загрузка TFLite модели ---
if not os.path.exists(MODEL_PATH):
    print(f"Ошибка: TFLite модель '{MODEL_PATH}' не найдена.")
    print(f"Скачайте YOLOv8n TFLite модель (например, '{MODEL_PATH}') и положите в ту же папку.")
    exit()

try:
    # Если у вас есть Edge TPU, можете попробовать добавить делегат:
    # interpreters.load_delegate(libedgetpu.shared_library_path())
    # Если вы используете модель, оптимизированную для Edge TPU
    interpreter = interpreter_class(model_path=MODEL_PATH) 
    
    interpreter.allocate_tensors()
except Exception as e:
    print(f"Ошибка при загрузке или аллокации TFLite модели: {e}")
    exit()

input_details = interpreter.get_input_details()
output_details = interpreter.get_output_details()

# Проверяем, какой порядок каналов ожидает модель: (batch, height, width, channels) или (batch, channels, height, width)
input_shape = input_details[0]['shape']
print(f"Ожидаемый входной шейп модели: {input_shape}")

if input_shape[1] == 3: # (batch, channels, height, width)
    model_input_channels = input_shape[1]
    model_input_height = input_shape[2]
    model_input_width = input_shape[3]
    print("Модель ожидает формат (batch, channels, height, width)")
else: # Предполагаем (batch, height, width, channels)
    model_input_height = input_shape[1]
    model_input_width = input_shape[2]
    model_input_channels = input_shape[3]
    print("Модель ожидает формат (batch, height, width, channels)")

# Проверка на соответствие INPUT_SIZE
if model_input_height != INPUT_SIZE or model_input_width != INPUT_SIZE:
    print(f"Предупреждение: INPUT_SIZE ({INPUT_SIZE}) не соответствует ожидаемому моделью ({model_input_height}x{model_input_width}).")
    print(f"Модель будет принимать изображение {model_input_height}x{model_input_width} независимо от INPUT_SIZE.")
    print("Рекомендуется установить INPUT_SIZE = model_input_height для корректного масштабирования.")
    INPUT_SIZE = model_input_height # Автоматически корректируем INPUT_SIZE

print(f"Модель принимает изображения размером: {model_input_width}x{model_input_height}")
print(f"Тип входных данных: {input_details[0]['dtype']}")

# Проверка, что модель ожидает uint8, если она квантованная целочисленно
if input_details[0]['dtype'] == np.uint8:
    input_quantization = input_details[0]['quantization_parameters']
    # zero_point и scales в input_quantization могут быть пустыми, если модель не квантована.
    # Для uint8 (которое обычно [0, 255]), часто масштабирование не требуется, или оно равно 1.0/255.0
    input_mean = input_quantization.get('zero_point', 0)
    input_std = input_quantization.get('scales', 1.0)
    print(f"Входные данные модели: uint8, zero_point={input_mean}, scales={input_std}")
else:
    input_mean = 0.0 # Для float32, обычно [0, 1] или [-1, 1]
    input_std = 1.0  # (img - mean) / std. Для [0, 1] это (img - 0) / 255.0
    print("Входные данные модели: float32 (не квантованные)")

# --- Вспомогательные функции ---
def preprocess_frame(frame, input_h, input_w, input_dtype, model_expects_chw=False):
    """
    Изменение размера и подготовка кадра для YOLO.
    Обрабатывает как float32, так и uint8 (квантованные) входные модели.
    frame: np.array (H, W, C) BGR
    Возвращает: np.array (1, H, W, C) или (1, C, H, W)
    """
    # YOLO обычно ожидает RGB
    input_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    input_frame = cv2.resize(input_frame, (input_w, input_h), interpolation=cv2.INTER_LINEAR)
    
    if input_dtype == np.uint8:
        input_frame = np.asarray(input_frame, dtype=np.uint8) 
    else: # float32
        input_frame = input_frame.astype(np.float32) / 255.0 # Нормализация к [0, 1]
        
    if model_expects_chw: # Если модель ожидает (batch, channels, height, width)
        input_frame = np.transpose(input_frame, (2, 0, 1)) # Переставляем порядок осей: (C, H, W)

    input_frame = np.expand_dims(input_frame, axis=0) # Добавляем размерность батча
    return input_frame

def postprocess_yolo_output(output_data, original_frame_shape, class_names, 
                            confidence_threshold=CONF_THRESHOLD, nms_threshold=NMS_THRESHOLD):
    """
    Обработка выхода YOLOv8 TFLite модели.
    Формат выхода YOLOv8 TFLite (Ultralytics) обычно: (1, 84, N_DETECTIONS)
    где 84 = x, y, w, h (центр) + 80 классов
    N_DETECTIONS = количество anchor boxes (часто 8400 для 320x320, 25200 для 640x640)
    """
    
    predictions = np.squeeze(output_data) # Должно быть (84, N_DETECTIONS)
    
    # Транспонируем, чтобы получить (N_DETECTIONS, 84)
    # Если выход сразу (N_DETECTIONS, 84), то транспонирование не нужно.
    # Вывод Ultralytics часто (84, N_DETECTIONS)
    if predictions.shape[0] == 84: # Проверяем, если количество фич (84) на месте
        predictions = predictions.T # Транспонируем, чтобы получить (N_DETECTIONS, 84)

    # Проверка на квантование выходных данных, если модель была квантована
    if output_details[0]['dtype'] == np.uint8:
        # Для квантованных моделей выходы нужно деквантовать
        output_scale = output_details[0]['quantization_parameters']['scales'][0]
        output_zero_point = output_details[0]['quantization_parameters']['zero_point'][0]
        predictions = (predictions.astype(np.float32) - output_zero_point) * output_scale
    elif output_details[0]['dtype'] == np.int8: # Может быть и int8
        output_scale = output_details[0]['quantization_parameters']['scales'][0]
        output_zero_point = output_details[0]['quantization_parameters']['zero_point'][0]
        predictions = (predictions.astype(np.float32) - output_zero_point) * output_scale

    boxes, class_ids, confidences = [], [], []

    # Размеры оригинального кадра для масштабирования
    original_h, original_w = original_frame_shape[0], original_frame_shape[1]
    
    # Модельный размер (INPUT_SIZE)
    model_h, model_w = model_input_height, model_input_width

    for pred in predictions:
        # Для YOLOv8, последние 80 значений - это вероятности классов,
        # и нет отдельного "objectness score", класс score уже комбинированный
        scores = pred[4:]
        class_id = np.argmax(scores)
        confidence = scores[class_id]
        
        if confidence >= confidence_threshold:
            x_center, y_center, w, h = pred[0], pred[1], pred[2], pred[3]

            # Масштабируем box из (model_w x model_h) в (original_w x original_h)
            # YOLOv8 дает координаты относительно модели, необходимо их масштабировать
            x = int((x_center - w / 2) * (original_w / model_w))
            y = int((y_center - h / 2) * (original_h / model_h))
            width = int(w * (original_w / model_w))
            height = int(h * (original_h / model_h))

            # Клипируем значения, чтобы они не выходили за рамки изображения
            x = max(0, x)
            y = max(0, y)
            width = min(original_w - x, width)
            height = min(original_h - y, height)

            boxes.append([x, y, width, height])
            class_ids.append(class_id)
            confidences.append(float(confidence))

    # Применение Non-Maximum Suppression (NMS)
    # NMSBoxes ожидает (x, y, w, h)
    indices = cv2.dnn.NMSBoxes(boxes, confidences, confidence_threshold, nms_threshold)
    
    final_boxes, final_class_ids, final_confidences = [], [], []
    if len(indices) > 0:
        for i in indices.flatten():
            final_boxes.append(boxes[i])
            final_class_ids.append(class_ids[i])
            final_confidences.append(confidences[i])

    return final_boxes, final_class_ids, final_confidences


def draw_detections(frame, boxes, class_ids, confidences, class_names):
    """Отображение детекций на кадре."""
    for i in range(len(boxes)):
        x, y, w, h = boxes[i]
        label_text = class_names[class_ids[i]]
        score_text = f"{confidences[i]:.2f}"
        
        color = (0, 255, 0) # Зеленый
        if class_names[class_ids[i]] == TARGET_CLASS:
            color = (0, 255, 255) # Желтый для целевого класса
        
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        cv2.putText(frame, f"{label_text} {score_text}", (x, y - 10), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    return frame

# --- Основной цикл ---
if __name__ == "__main__":
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print(f"Ошибка: Не удалось открыть камеру {CAMERA_INDEX}")
        exit()

    # Попытка установить желаемое разрешение захвата
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH) 
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    
    # Проверка, какое разрешение на самом деле установилось
    actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Реальный захват с камеры: {actual_width}x{actual_height}")
    if actual_width != CAMERA_WIDTH or actual_height != CAMERA_HEIGHT:
        print(f"Предупреждение: Не удалось установить желаемое разрешение {CAMERA_WIDTH}x{CAMERA_HEIGHT}.")
        print(f"Будет использоваться {actual_width}x{actual_height}.")


    presence_status = False
    last_presence_status = False
    
    presence_confirm_counter = 0
    absence_confirm_counter = 0
    
    model_expects_chw = (input_shape[1] == 3 and input_shape[3] == INPUT_SIZE) # Формат (N, C, H, W)

    print(f"Начинаю мониторинг с YOLOv8-nano... (Целевой класс: '{TARGET_CLASS}')")

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Не удалось получить кадр. Попытка переподключиться к камере...")
                cap.release()
                time.sleep(1) # Ждем перед попыткой повторного открытия
                cap = cv2.VideoCapture(CAMERA_INDEX)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH) 
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
                if not cap.isOpened():
                    print("Не удалось повторно открыть камеру. Выход.")
                    break
                continue

            original_h, original_w, _ = frame.shape
            
            # Предварительная обработка кадра
            start_preprocess_time = time.time()
            input_tensor = preprocess_frame(frame.copy(), model_input_height, model_input_width, 
                                            input_details[0]['dtype'], model_expects_chw)
            end_preprocess_time = time.time()

            # --- Инференс модели ---
            start_infer_time = time.time()
            interpreter.set_tensor(input_details[0]['index'], input_tensor)
            interpreter.invoke()
            output_data = interpreter.get_tensor(output_details[0]['index'])
            end_infer_time = time.time()

            # Постобработка и NMS
            start_postprocess_time = time.time()
            boxes, class_ids, confidences = postprocess_yolo_output(
                output_data, (original_h, original_w), class_names, CONF_THRESHOLD, NMS_THRESHOLD
            )
            end_postprocess_time = time.time()

            # --- Логика определения присутствия ---
            found_target_class = False
            for i, class_id in enumerate(class_ids):
                if class_names[class_id] == TARGET_CLASS:
                    # Дополнительная проверка, чтобы объект был достаточно большим и находился в "интересной" зоне
                    # (например, в центральной части кадра), если хотите.
                    # x, y, w, h = boxes[i]
                    # if w > XXX and h > YYY:
                    found_target_class = True
                    break
            
            current_presence = False
            if found_target_class:
                presence_confirm_counter += 1
                absence_confirm_counter = 0
                if presence_confirm_counter >= REQUIRED_DETECTION_CONFIRMS:
                    current_presence = True
            else:
                absence_confirm_counter += 1
                presence_confirm_counter = 0
                if absence_confirm_counter < REQUIRED_ABSENCE_CONFIRMS:
                    # Если объект только что пропал, даем ему немного "погоды" (Required absence confirms)
                    # чтобы избежать ложных срабатываний
                    current_presence = presence_status # Сохраняем предыдущее состояние, пока не убедимся
                else:
                    current_presence = False # Убедились, что отсутствует

            if current_presence and not last_presence_status:
                print(f"--- Обнаружено ваше присутствие за столом (YOLO)! ({time.strftime('%H:%M:%S')}) ---")
                # !!! Здесь ваш агент может выполнить "полезное действие" !!!
            elif not current_presence and last_presence_status:
                print(f"--- Вы покинули рабочий стол (YOLO). ({time.strftime('%H:%M:%S')}) ---")
                # !!! Здесь ваш агент может выполнить действие, когда вы уходите !!!

            last_presence_status = current_presence

            # --- Визуализация (для отладки/отображения) ---
            if SHOW_FEED:
                debug_frame = draw_detections(frame, boxes, class_ids, confidences, class_names)
                status_text = "Присутствует" if current_presence else "Отсутствует"
                cv2.putText(debug_frame, f"Статус: {status_text}", (10, 30), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
                
                # Добавляем информацию о скорости
                fps = 1.0 / (end_infer_time - start_infer_time) # FPS по инференсу
                cv2.putText(debug_frame, f"FPS: {fps:.1f}", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2) # Красный цвет
                                
                cv2.imshow("YOLOv8 Detection", debug_frame)
            
            # Сохранение последнего кадра для отладки
            # cv2.imwrite("yolo_debug_last_frame.jpg", frame) 
            # Только для отладки, если хотите видеть, что модель видит

            # Если SHOW_FEED = True, необходимо обработать нажатие клавиши для выхода
            if SHOW_FEED and cv2.waitKey(1) & 0xFF == ord('q'):
                break
            
            # Печать времени выполнения для понимания производительности
            # print(f"Speed: { (end_preprocess_time - start_preprocess_time)*1000:.1f}ms preprocess, "
            #       f"{ (end_infer_time - start_infer_time)*1000:.1f}ms inference, "
            #       f"{ (end_postprocess_time - start_postprocess_time)*1000:.1f}ms postprocess. Total: "
            #       f"{ (end_postprocess_time - start_preprocess_time)*1000:.1f}ms")


    except KeyboardInterrupt:
        print("Мониторинг прерван пользователем.")
    finally:
        cap.release()
        if SHOW_FEED:
            cv2.destroyAllWindows()
        print("Завершение работы.")

