# Детектор ладони Unitree G1 • ROS 2 Humble

Нода `/palm_detector` получает RGB и выровненную глубину от камеры головы, находит открытую ладонь с помощью MediaPipe и публикует её центр в `/cv/hand_pos`. Координаты заданы в метрах относительно `base_link`. Для пересчёта используются URDF и углы пояса из `rt/lf/lowstate`.

## Обычный запуск на кексе

Если пакет уже собран, модель настроена и камера работает, откройте терминал на G1. Для ROS используйте системный Python. Если в начале строки терминала есть `(base)` или `(g1-palm)`, сначала выйдите из Conda, как описано в шаге 3.2.

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
ros2 launch g1_palm_detector palm.launch.py
```

Остановка — Ctrl+C. Launch-файл запускает детектор и чтение пояса. Камера работает отдельно.

## Зависимости для развёртывания на G1

| Компонент | Что требуется |
| --- | --- |
| Платформа | Бортовой компьютер G1 с Ubuntu 22.04 ARM64 (`aarch64`), Bash и [ROS 2 Humble](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html). Для загрузки исходников и модели нужны Git, `curl`, `sha256sum` и доступ в интернет. |
| Сборка ROS | `colcon`, CMake, `ament_cmake` и модуль `catkin_pkg` для системного `/usr/bin/python3` (Python 3.10). |
| ROS-нода и запуск | `rclpy`, `ament_index_python`, `ros2launch`, `launch`, `launch_ros`, `message_filters`, `tf2_ros_py` (импорт `tf2_ros`), `sensor_msgs`, `geometry_msgs`, `std_msgs`, NumPy и OpenCV (`cv2`). Зависимости пакета перечислены в [package.xml](package.xml). |
| Камера головы | RealSense D435i, SDK `librealsense2` и ROS-драйвер `realsense2_camera` из [официального репозитория realsense-ros](https://github.com/realsenseai/realsense-ros). Драйвер публикует RGB, выровненную глубину, `CameraInfo` и TF. Настройка описана в [шаге 5](#5-проверить-камеру-головы). |
| Телеметрия G1 | [Unitree SDK2 Python](https://github.com/unitreerobotics/unitree_sdk2_python), Python-модуль `cyclonedds` и доступ к `rt/lf/lowstate` в DDS-домене 0. Для запуска по умолчанию системный Python должен импортировать SDK и Cyclone DDS. |
| Геометрия | URDF `g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf` с креплением камеры `d435_link`. Для другой установки проверьте [пути к SDK и URDF](#если-на-другом-g1-нет-sdk-или-urdf). |
| Распознавание на CPU | Miniconda, окружение `g1-palm` с Python 3.12 и pip. Основные пакеты — `mediapipe==1.2.3`, `numpy==1.26.4` и `opencv-contrib-python==4.11.0.86`. Полный список версий — в [requirements-g1.txt](requirements-g1.txt). |
| Модель | Файл `hand_landmarker.task` в `~/.local/share/g1_palm_detector/models/`. Его загружает [setup.sh](setup.sh) на шаге 3.3. |

На кексе уже проверены системные зависимости ROS, драйвер камеры, SDK, Cyclone DDS, URDF и Miniconda. Начните с проверки окружения. Для этого варианта установки не нужны Docker, CUDA или `pyrealsense2` в окружении детектора.

## Первый запуск на G1

Все команды выполняйте на G1 в Bash под обычным пользователем. Для сборки и запуска ROS используйте системный Python. Окружение Conda нужно только для процесса распознавания.

### 1. Открыть репозиторий

На кексе рабочая копия с ROS-нодой находится в `~/cv_palm_detector/g1_palm_detector`. В старом каталоге `~/g1_palm_detector` может остаться версия без ROS. Проверьте путь и ветку.

```bash
cd ~/cv_palm_detector/g1_palm_detector
git status -sb
ls env.sh setup.sh package.xml launch/palm.launch.py
```

Если вы уже на ветке `ros_node` и файлы есть, переходите к шагу 2. Чтобы обновить эту ветку из [форка](https://github.com/brodayagabro/g1_palm_detector/tree/ros_node), сначала сохраните локальные изменения, затем выполните `git pull --ff-only origin ros_node`.

<details>
<summary>Если репозитория ещё нет</summary>

```bash
mkdir -p ~/cv_palm_detector
cd ~/cv_palm_detector
git clone --branch ros_node https://github.com/brodayagabro/g1_palm_detector.git
```

</details>

### 2. Проверить готовое окружение без установки

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
~/miniconda3/bin/conda --version
echo "$ROS_DISTRO / $ROS_DOMAIN_ID"
command -v colcon cmake git curl sha256sum
ros2 pkg prefix ament_cmake
ros2 pkg prefix realsense2_camera
/usr/bin/python3 -c 'import rclpy, ament_index_python, launch, launch_ros, message_filters, tf2_ros, sensor_msgs.msg, geometry_msgs.msg, std_msgs.msg, numpy, cv2'
PYTHONPATH="$HOME/unitree_sdk2_python:$PYTHONPATH" /usr/bin/python3 -c 'from unitree_sdk2py.core.channel import ChannelSubscriber; from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowState_'
ls ~/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf
/usr/bin/python3 -c 'from catkin_pkg.package import parse_package; print(parse_package("package.xml").name)'
```

Ожидаются `humble / 0`, пути к программам, пакетам и URDF, затем строка `g1_palm_detector`. При успешном импорте Python-модули ничего не выводят. Последняя команда проверяет, что системный Python может прочитать описание пакета. В ROS 2 Humble инструмент `ament_cmake` использует для этого модуль `catkin_pkg`.

[env.sh](env.sh) подключает Humble, окружение Unitree и локальную сборку пакета. Если камера в другом домене ROS, после `source` задайте её `ROS_DOMAIN_ID` во всех терминалах. Для телеметрии через SDK используется DDS-домен 0.

### 3. Установить MediaPipe через Conda

Откройте **новый терминал на G1**, пока без `source ./env.sh`. Если команда `conda activate` недоступна, выполните `source ~/miniconda3/etc/profile.d/conda.sh`.

**3.1. Создайте окружение один раз.** Если `g1-palm` уже есть, пропустите эту команду.

```bash
conda create -n g1-palm python=3.12 pip
```

**3.2. Установите зависимости и выйдите из Conda.**

```bash
cd ~/cv_palm_detector/g1_palm_detector
conda activate g1-palm
python -m pip install -r requirements-g1.txt
conda deactivate
conda deactivate
echo "CONDA_SHLVL=$CONDA_SHLVL"
command -v python3
```

При активации `g1-palm` поверх `base` первая команда `conda deactivate` возвращает в `base`. Вторая выходит из `base`. Перед сборкой проверьте, что `CONDA_SHLVL=0` и `python3` указывает на `/usr/bin/python3`. Если в новом терминале автоматически активируется `(base)`, для выхода из него достаточно одного `conda deactivate`.

**3.3. Скачайте модель и сохраните настройки.** Этот шаг нужен и после успешной установки MediaPipe. Пакет из pip содержит библиотеку. Файл модели `hand_landmarker.task` загружается отдельно.

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
PALM_PYTHON="$HOME/miniconda3/envs/g1-palm/bin/python" \
PALM_TELEMETRY_PYTHON=/usr/bin/python3 bash setup.sh
```

С указанными путями скрипт использует готовые интерпретаторы и пропускает установку Python, MediaPipe и Cyclone DDS. Он скачивает недостающую модель, проверяет зависимости и записывает пути в `config.json`. Дождитесь сообщения `Проверены зависимости и пути`. Проверьте оба файла.

```bash
ls -lh ~/.local/share/g1_palm_detector/{config.json,models/hand_landmarker.task}
```

Если пакет уже собран, после этого можно сразу перейти к шагу 6. Для запуска ноды активировать Conda больше не нужно.

### 4. Собрать ROS-пакет

Выполните при первой установке или после изменения состава пакета. Если пакет уже собран и ROS его видит, переходите к проверке камеры.

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
/usr/bin/colcon build --paths . --symlink-install \
  --cmake-args -DPython3_EXECUTABLE:FILEPATH=/usr/bin/python3
source ./install/local_setup.bash
```

Дождитесь `1 package finished`. Явный путь к системному Python заменяет сохранённый в CMake путь к Miniconda. Удалять `build` и `install` не требуется.

**Проверка уже собранного пакета** без повторной сборки и запуска нод

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
ros2 pkg prefix g1_palm_detector
ros2 launch g1_palm_detector palm.launch.py --show-args
```

Проверьте, что пакет найден в `~/cv_palm_detector/g1_palm_detector/install`. Аргумент `python` должен указывать на `miniconda3/envs/g1-palm/bin/python`, а `telemetry_python` — на `/usr/bin/python3`. Если видите `.local/share/g1_palm_detector/python/bin/python3.12` вместо Conda, проверьте шаг 3.3. Для изменения путей к модели и Python пересборка не требуется.

### 5. Проверить камеру головы

Если вы настраиваете камеру на другом G1, откройте [официальный репозиторий RealSense ROS 2](https://github.com/realsenseai/realsense-ros/tree/ros2-master). В нём есть [установка SDK и ROS-драйвера для Ubuntu](https://github.com/realsenseai/realsense-ros/blob/ros2-master/README.md#installation-on-ubuntu), [запуск ноды камеры](https://github.com/realsenseai/realsense-ros/blob/ros2-master/README.md#start-the-camera-node) и [описание параметров](https://github.com/realsenseai/realsense-ros/blob/ros2-master/README.md#parameters). Если драйвер собран из исходников, после `env.sh` подключите `install/local_setup.bash` из рабочей области драйвера.

**Сначала проверьте, запущена ли камера.** На кексе драйвер уже установлен.

```bash
source ~/cv_palm_detector/g1_palm_detector/env.sh
ros2 topic list | grep /camera/
```

Для работы нужны следующие топики и TF из `camera_depth_optical_frame` в оптический фрейм RGB.

| Топик | Данные |
| --- | --- |
| `/camera/camera/color/image_raw` | `sensor_msgs/msg/Image`, rgb8 или bgr8 |
| `/camera/camera/aligned_depth_to_color/image_raw` | `sensor_msgs/msg/Image`, 16UC1 в мм или 32FC1 в метрах |
| `/camera/camera/aligned_depth_to_color/camera_info` | `sensor_msgs/msg/CameraInfo` |

Если камера уже запущена, проверьте параметры и префикс топиков. Не запускайте второй экземпляр драйвера для той же камеры. Если нода камеры отсутствует, откройте **отдельный терминал на G1**. Пример для D435i использует 640×480 при 15 кадрах/с. Запустите драйвер и оставьте терминал открытым.

```bash
source ~/cv_palm_detector/g1_palm_detector/env.sh
ros2 launch realsense2_camera rs_launch.py \
  camera_namespace:=camera camera_name:=camera \
  enable_color:=true enable_depth:=true enable_sync:=true \
  align_depth.enable:=true publish_tf:=true \
  rgb_camera.color_profile:=640x480x15 depth_module.depth_profile:=640x480x15
```

**Проверьте параметры в исходном терминале.** При стандартных именах нода камеры называется `/camera/camera`.

```bash
ros2 param get /camera/camera enable_sync
ros2 param get /camera/camera align_depth.enable
ros2 param get /camera/camera publish_tf
```

Ожидаемое значение всех трёх параметров — `true`. Параметр `enable_sync` синхронизирует цвет и глубину, `align_depth.enable` совмещает пиксели глубины с RGB, а `publish_tf` публикует преобразование между оптическими фреймами. Детектор сопоставляет три сообщения с разбросом меток менее 30 мс. Он использует отдельные [топики изображений и калибровки](https://github.com/realsenseai/realsense-ros/blob/ros2-master/README.md#published-topics). Включать объединённый топик `rgbd` или облако точек не требуется.

**Проверьте один кадр через детектор.**

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
bash collect_acceptance.sh --probe
```

Ожидается JSON с `"frames": 1` и ненулевым числом в `valid_depth_points`. Если префикс топиков отличается, например `/camera`, выполните `export PALM_CAMERA_NS=/camera` перед проверкой и запуском детектора.

### 6. Запустить детектор

```bash
cd ~/cv_palm_detector/g1_palm_detector
source ./env.sh
ros2 launch g1_palm_detector palm.launch.py
```

Оставьте терминал открытым. Дождитесь сообщения `Ожидаю RGB-D. Выход: /cv/hand_pos`. Аргументы запуска можно переопределить, например `ros2 launch g1_palm_detector palm.launch.py camera_ns:=/camera`.

### 7. Проверить публикацию

В новом терминале на G1 выйдите из автоматически активированного `base`, если он есть, и выполните

```bash
source ~/cv_palm_detector/g1_palm_detector/env.sh
ros2 node info /palm_detector
ros2 topic info /cv/hand_pos --verbose
ros2 topic echo /cv/hand_pos --once
```

Покажите камере одну раскрытую ладонь при неподвижном корпусе. Команда `echo --once` ждёт первого распознавания.

| Выход | Тип | Содержимое |
| --- | --- | --- |
| `/cv/hand_pos` | `geometry_msgs/msg/PointStamped` | Координаты в метрах в `base_link` (pelvis), исходная метка времени RGB. Очередь 1, reliable, volatile. |
| `/cv/error` | `std_msgs/msg/String` | Ошибки потока и синхронизации |

Рабочая зона задана в [launch/palm.launch.py](launch/palm.launch.py) аргументами `--zone-min` и `--zone-max`. Относительно базы ось X направлена вперёд (0,29–0,47 м), Y влево (от −0,17 до 0,18 м), Z вверх (0,11–0,285 м). При потере ладони старая точка не повторяется.

## Диагностика

В терминале с подключённым окружением выполните `ros2 topic echo /cv/error`. Ошибки до создания ноды видны в терминале запуска.

| Симптом | Что проверить |
| --- | --- |
| `ModuleNotFoundError: No module named 'catkin_pkg'` | Если в ошибке указан `miniconda3/bin/python3`, CMake выбрал `base`. Проверьте выход из Conda по шагу 3.2 и системный Python по шагу 2. Для исправления кэша используйте команду шага 4. Устанавливать `catkin_pkg` в окружение MediaPipe не нужно. |
| `Package 'g1_palm_detector' not found` | Выполните шаг 4 и подключите `env.sh` в текущем терминале. |
| Ошибка Python, модели или URDF | Проверьте пути в `ros2 launch g1_palm_detector palm.launch.py --show-args` и повторите шаг 3.3 на G1. |
| Нет `rt/lf/lowstate` | Проверьте штатную телеметрию, подключение SDK к сети робота и DDS-домен 0. |
| Нет RGB-D или TF | Проверьте префикс камеры, домен ROS и параметры `align_depth.enable` и `publish_tf`. |
| `rgbd_timeout` | После начала работы 3 с нет синхронных RGB, глубины и CameraInfo. Нода ждёт данные и повторяет ошибку в `/cv/error` раз в 5 с. Публикация в `/cv/hand_pos` возобновится автоматически, когда на свежем кадре снова будет обнаружена ладонь. При смене разрешения или калибровки перезапустите детектор. |
| `stale_frame` | Проверьте часы камеры и детектора. Возраст кадра должен быть от 0 до 1,5 с. |
| `stale_pose` | Расхождение времени кадра и чтения пояса превысило 2 с. Проверьте синхронизацию часов и поступление телеметрии. |
| Топик есть, но точек нет | Проверьте рабочую зону и глубину. Нужна одна открытая ладонь при неподвижном поясе. |

## Если на другом G1 нет SDK или URDF

На кексе этот раздел можно пропустить. На другом роботе подготовьте файлы до проверки на шаге 2. Зависимости SDK и настройка Cyclone DDS описаны в [инструкции Unitree](https://github.com/unitreerobotics/unitree_sdk2_python#installation).

Если SDK уже есть в `~/unitree_sdk2_python`, команда ниже использует его.

```bash
if [ ! -d ~/unitree_sdk2_python ]; then
  git clone https://github.com/unitreerobotics/unitree_sdk2_python.git ~/unitree_sdk2_python
fi
ls -d ~/unitree_sdk2_python/unitree_sdk2py
```

Поддерживается модель `g1_29dof_rev_1_0_with_inspire_hand_FTP`. Для этой ревизии команда ниже скачает [файл URDF](https://github.com/RomanSentsov/unitreeG1_action_API/blob/0656bc5500975233eb66d97cee8ae83dd181b0ae/src/g1_robot_description/urdf/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf) и проверит SHA-256, если файла ещё нет. Существующий URDF сохраняется.

```bash
urdf="$HOME/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf"
if [ ! -e "$urdf" ]; then
  (
    set -e
    tmp=$(mktemp)
    trap 'unlink "$tmp"' EXIT
    curl -fL --retry 3 -o "$tmp" \
      https://raw.githubusercontent.com/RomanSentsov/unitreeG1_action_API/0656bc5500975233eb66d97cee8ae83dd181b0ae/src/g1_robot_description/urdf/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf
    printf '%s  %s\n' 716d3f521b14e4dacbb3461b16792c40d95b2838d23b62998cbbbf4ba4cb07ac "$tmp" | sha256sum -c -
    install -m 644 "$tmp" "$urdf"
  )
fi
ls -l "$urdf"
```

Для нестандартных путей подставьте их в проверку на шаге 2 и перед шагом 3.3 задайте `UNITREE_SDK` с абсолютным путём к каталогу, содержащему `unitree_sdk2py`, и `PALM_URDF` с полным путём к файлу.

## Как поменять формат cv/hand_pos

В начале [palm_node.py](palm_node.py) найдите блок **Формат cv/hand_pos**. В нём находятся импорт типа, `HAND_POS_TYPE` и функция `make_hand_pos(x, y, z, stamp)`. Для передачи только трёх координат замените блок целиком следующим кодом.

```python
from geometry_msgs.msg import Point

HAND_POS_TYPE = Point


def make_hand_pos(x, y, z, stamp):
    return HAND_POS_TYPE(x=x, y=y, z=z)
```

Перезапустите ноду и поменяйте тип у подписчиков. Пример с `Point` не передаёт время и систему координат. Для существующего подписчика `g1_handshake` оставьте `PointStamped`.
