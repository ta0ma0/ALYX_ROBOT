import cv2
import ncnn
import numpy as np
import time
import os
from datetime import datetime

# ================= НАСТРОЙКИ =================
MODEL_DIR = "yolo26n_ncnn_model"  # Папка с моделью
PARAM_FILE = "model.ncnn.param"
BIN_FILE = "model.ncnn.bin"
CLASSES_FILE = "coco_classes.txt" # Файл должен лежать рядом со скриптом
LOG_FILE = "detector.log"

CAMERA_ID = 0           # /dev/video0
TargetSize = 640        # Размер входа модели (стандарт для YOLOv8/11 - 640)
CheckInterval = 2.0     # Раз в сколько секунд проверять
ConfThreshold = 0.25    # Порог уверенности (0.25 - 0.5 норм)
NMSThreshold = 0.45     # Порог для удаления дубликатов рамок

# Имена слоев.
INPUT_LAYER = "in0"
OUTPUT_LAYER = "out0" 
# =============================================

def load_classes(path):
    if not os.path.exists(path):
        print(f"ВНИМАНИЕ: Файл {path} не найден. Использую заглушки.")
        return [f"Class_{i}" for i in range(800)]
    with open(path, 'r') as f:
        return [line.strip() for line in f.readlines()]

def get_letterbox_image(image, target_size):
    """
    Подгоняет изображение под квадрат (640х640) с сохранением пропорций.
    Добавляет серые полосы (padding).
    """
    ih, iw = image.shape[0:2]
    w, h = target_size, target_size
    scale = min(w / iw, h / ih)
    nw = int(iw * scale)
    nh = int(ih * scale)

    image_resized = cv2.resize(image, (nw, nh))
    
    # Создаем серый фон (цвет 114 - стандарт для YOLO)
    image_padded = np.full((h, w, 3), 114, dtype=np.uint8)
    
    # Центрируем изображение (или прижимаем к углу, YOLOv8 обычно ок с верхним левым, но центр лучше)
    dy = (h - nh) // 2
    dx = (w - nw) // 2
    
    image_padded[dy:dy+nh, dx:dx+nw, :] = image_resized
    
    return image_padded, scale, dx, dy

def log_status(text):
    """Пишет в консоль и в файл"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = f"[{timestamp}] {text}"
    print(msg)
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")

def main():
    # 1. Проверяем файлы
    param_path = os.path.join(MODEL_DIR, PARAM_FILE)
    bin_path = os.path.join(MODEL_DIR, BIN_FILE)
    
    if not os.path.exists(param_path) or not os.path.exists(bin_path):
        print("ОШИБКА: Не найдены файлы модели!")
        return

    # 2. Инициализация NCNN
    print("Загрузка NCNN модели...")
    net = ncnn.Net()
    net.opt.use_vulkan_compute = False # True если есть GPU (на Pi лучше False)
    net.opt.num_threads = 4            # Задействуем 4 ядра
    net.load_param(param_path)
    net.load_model(bin_path)
    
    classes = load_classes(CLASSES_FILE)
    
    # 3. Открываем камеру
    cap = cv2.VideoCapture(CAMERA_ID)
    if not cap.isOpened():
        log_status("ОШИБКА: Не удалось открыть камеру!")
        return

    # Задаем MJPG (часто помогает на старых камерах)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    last_check_time = 0
    print("Запуск цикла. Нажми Ctrl+C для выхода.")

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Сбой чтения кадра")
                time.sleep(1)
                continue

            current_time = time.time()
            
            # Если прошло 2 секунды
            if current_time - last_check_time > CheckInterval:
                last_check_time = current_time
                
                # --- PREPROCESSING ---
                t0 = time.time()
                input_img, scale, pad_x, pad_y = get_letterbox_image(frame, TargetSize)
                
                # Конвертация в ncnn Mat
                # YOLO требует нормализации 1/255.0, mean=0, std=1
                # ncnn.Mat.from_pixels принимает байты (BGR)
                mat_in = ncnn.Mat.from_pixels(input_img.data, ncnn.Mat.PixelType.PIXEL_BGR2RGB, input_img.shape[1], input_img.shape[0])
                
                # mean_vals=0, norm_vals=1/255.0
                mean_vals = [0.0, 0.0, 0.0]
                norm_vals = [1/255.0, 1/255.0, 1/255.0]
                mat_in.substract_mean_normalize(mean_vals, norm_vals)

                # --- INFERENCE ---
                ex = net.create_extractor()
                ex.input(INPUT_LAYER, mat_in)
                
                ret_val, mat_out = ex.extract(OUTPUT_LAYER)
                
                if ret_val != 0:
                    log_status("Ошибка инференса (проверьте имена входных слоев)")
                    continue

                t_infer = time.time() - t0 # Время чистого прогона + препроцесс
                
                # --- POSTPROCESSING ---
                # Выход YOLOv8 обычно (1, 84, 8400) -> 84 канала (4 box + 80 classes), 8400 якорей
                out_w = mat_out.w # 8400
                out_h = mat_out.h # 84
                
                data = np.array(mat_out) 
                
                # ВНИМАНИЕ: Формат вывода зависит от конвертации (PNNX vs ONNX2NCNN)
                # PNNX (Ultralytics) обычно: [cx, cy, w, h, class0...class79]
                
                try:
                    output = data.reshape(out_h, out_w).transpose() # Теперь (8400, 84)
                except ValueError:
                    # Fallback попытка, если размерности другие
                    output = data.reshape(-1, out_h)

                boxes = []
                confidences = []
                class_ids = []

                # Проходим по всем 8400 предсказаниям
                # В Numpy это можно сделать векторизованно, но для наглядности и простоты:
                
                # Оптимизация: берем только те, где макс. класс > порога
                # output[:, 4:] это вероятности классов
                scores = np.max(output[:, 4:], axis=1)
                mask = scores > ConfThreshold
                
                filtered_output = output[mask]
                filtered_scores = scores[mask]
                filtered_class_ids = np.argmax(filtered_output[:, 4:], axis=1)
                
                # Декодируем боксы
                for i in range(len(filtered_scores)):
                    cx, cy, w, h = filtered_output[i, :4]
                    
                    # Переводим в координаты исходного кадра (учитывая padding и scale)
                    x1 = (cx - w/2 - pad_x) / scale
                    y1 = (cy - h/2 - pad_y) / scale
                    w_orig = w / scale
                    h_orig = h / scale
                    
                    boxes.append([int(x1), int(y1), int(w_orig), int(h_orig)])
                    confidences.append(float(filtered_scores[i]))
                    class_ids.append(int(filtered_class_ids[i]))

                # NMS (Non-Maximum Suppression) - убираем дублирующиеся рамки
                indices = cv2.dnn.NMSBoxes(boxes, confidences, ConfThreshold, NMSThreshold)
                
                person_found = False
                detected_names = []
                
                if len(indices) > 0:
                    for i in indices.flatten():
                        c_id = class_ids[i]
                        name = classes[c_id] if c_id < len(classes) else "unknown"
                        detected_names.append(f"{name} ({int(confidences[i]*100)}%)")
                        if name == 'person':
                            person_found = True

                # --- ЛОГИРОВАНИЕ ---
                ms_time = t_infer * 1000
                det_str = ", ".join(detected_names) if detected_names else "empty"
                
                status_msg = f"Time: {ms_time:.1f}ms | Person: {'YES' if person_found else 'NO'} | Obj: [{det_str}]"
                log_status(status_msg)

            # Небольшая пауза, чтобы не грузить CPU пустым циклом (10ms)
            # time.sleep(0.01) 
            # но так как у нас cap.read() блокирующий, пауза не обязательна

    except KeyboardInterrupt:
        print("\nОстановка скрипта...")
    finally:
        cap.release()

if __name__ == "__main__":
    main()
