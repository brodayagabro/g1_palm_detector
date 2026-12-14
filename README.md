# Детектор ладони Unitree G1 • ROS 2 Humble

Нода `/palm_detector` получает RGB и выровненную глубину от камеры головы, находит открытую ладонь с помощью MediaPipe и публикует её центр в `/cv/hand_pos`. Координаты заданы в метрах относительно `base_link`. Для пересчёта используются URDF и углы пояса из `rt/lf/lowstate`. Детектор работает на CPU и не отправляет команды движения.

## Обычный запуск на роботе

Если пакет уже собран и камера работает, откройте терминал на G1 и выполните

```bash
cd ~/g1/g1_palm_detector
source ./env.sh
ros2 launch g1_palm_detector palm.launch.py
```

Остановка — Ctrl+C. Launch-файл запускает детектор и чтение пояса. Камера работает отдельно.

## Первая установка на G1

Команды ниже выполняйте **на бортовом компьютере G1** в Bash под обычным пользователем. Пример рассчитан на ARM64, Ubuntu 22.04, ROS 2 Humble и G1 с кистями Inspire FTP. Для первой установки нужны интернет и доступ к репозиторию пакетов ROS 2. Docker не нужен.

### 1. Проверить систему и установить зависимости

```bash
uname -m
grep PRETTY_NAME /etc/os-release
ls /opt/ros/humble/setup.bash
```

Проверьте, что архитектура — `aarch64` и файл окружения Humble существует. Если ROS ещё не установлен, сначала установите [ROS 2 Humble для Ubuntu 22.04](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) с ROS Base. Команды `apt` ниже рассчитаны на настроенный репозиторий ROS 2.

```bash
sudo apt update
sudo apt install -y build-essential cmake git curl ca-certificates \
  python3-dev python3-venv python3-pip python3-numpy python3-opencv \
  python3-colcon-common-extensions libportaudio2 libgl1 libglib2.0-0 \
  ros-humble-ament-cmake ros-humble-ros2launch ros-humble-launch-ros \
  ros-humble-rclpy ros-humble-message-filters ros-humble-tf2-ros-py \
  ros-humble-geometry-msgs ros-humble-sensor-msgs ros-humble-std-msgs
```

### 2. Получить исходники в каталоге проекта

Если репозитория на G1 ещё нет, после публикации ветки `ros_node` выполните

```bash
mkdir -p ~/g1
git clone --branch ros_node https://github.com/Gor513/g1_palm_detector.git ~/g1/g1_palm_detector
```

**Если проект уже есть на роботе**, используйте существующий каталог. Для обновления из Git сначала проверьте `git status` и сохраните свои локальные изменения. В чистой рабочей копии выполните

```bash
cd ~/g1/g1_palm_detector
git fetch origin
git switch ros_node
git pull --ff-only origin ros_node
```

Если вы уже перенесли текущую версию вручную, пропустите команды Git. В любом случае проверьте файлы и подключите окружение.

```bash
cd ~/g1/g1_palm_detector
ls package.xml CMakeLists.txt launch/palm.launch.py setup.sh env.sh
source ./env.sh
echo "$ROS_DISTRO / $ROS_DOMAIN_ID"
```

Обычно выводится `humble / 0`. [env.sh](env.sh) подключает Humble, скрипты `~/ros2_humble/ros2-linux/setup.bash` и `~/unitree_ros2/setup.sh` при наличии, а после сборки и `install/local_setup.bash` из текущего проекта. Если камера в другом домене ROS, в каждом терминале после `source` задайте её `ROS_DOMAIN_ID`. Для чтения телеметрии через Unitree SDK используется DDS-домен 0.

### 3. Подготовить Unitree SDK и описание робота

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

Если файлы уже находятся в других каталогах, перед шагом 4 задайте `UNITREE_SDK` с абсолютным путём к каталогу, содержащему `unitree_sdk2py`, и `PALM_URDF` с полным путём к файлу.

### 4. Установить MediaPipe и модель

Запускайте скрипт без `sudo`, из обычной оболочки без активированной Conda или venv.

```bash
cd ~/g1/g1_palm_detector
source ./env.sh
bash setup.sh
cat ~/.local/share/g1_palm_detector/config.json
```

[setup.sh](setup.sh) проверяет ROS, SDK и URDF. Если системный Python не может импортировать SDK с Cyclone DDS, скрипт собирает Cyclone DDS и создаёт отдельное окружение для телеметрии. Затем он устанавливает локальный Python 3.12 для ARM64, зависимости из [requirements-g1.txt](requirements-g1.txt) и модель `hand_landmarker.task`. Скрипт проверяет SHA-256 Python и модели и сохраняет пути в `~/.local/share/g1_palm_detector/config.json`. Этот файл создаётся на самом роботе.

<details>
<summary>Если Python и модель уже установлены в старом комплекте G1</summary>

Вместо обычного `bash setup.sh` укажите каталог с `python`, `site` и `models`. Замените `g1-palm.XXXXXX` на имя своего каталога.

```bash
cd ~/g1/g1_palm_detector
source ./env.sh
old="$HOME/g1-palm.XXXXXX"
PALM_PYTHON="$old/python/bin/python3.12" PALM_SITE="$old/site" \
PALM_MODEL="$old/models/hand_landmarker.task" bash setup.sh --configure-only
```

Режим `--configure-only` проверяет существующие зависимости и сохраняет пути. Если для SDK используется отдельный Python с Cyclone DDS, укажите его через `PALM_TELEMETRY_PYTHON`.

</details>

### 5. Собрать пакет в корне репозитория

```bash
cd ~/g1/g1_palm_detector
source ./env.sh
colcon build --paths . --symlink-install
source ./install/local_setup.bash
ros2 pkg prefix g1_palm_detector
ros2 launch g1_palm_detector palm.launch.py --show-args
```

Ожидайте `1 package finished`, путь к пакету в `~/g1/g1_palm_detector/install` и список аргументов запуска. Проверьте пути к Python, модели, SDK и URDF. При `--symlink-install` после правок Python достаточно перезапустить ноду. При изменении состава пакета или CMake повторите сборку.

### 6. Проверить камеру головы

```bash
ros2 topic list | grep /camera/
```

Для работы нужны следующие топики и TF из `camera_depth_optical_frame` в оптический фрейм RGB.

| Топик | Данные |
| --- | --- |
| `/camera/camera/color/image_raw` | `sensor_msgs/msg/Image`, rgb8 или bgr8 |
| `/camera/camera/aligned_depth_to_color/image_raw` | `sensor_msgs/msg/Image`, 16UC1 в мм или 32FC1 в метрах |
| `/camera/camera/aligned_depth_to_color/camera_info` | `sensor_msgs/msg/CameraInfo` |

Если все три топика уже есть, переходите к проверке одного кадра. Если камера не запущена, откройте **отдельный терминал на G1**. При отсутствии пакета установите его командой `sudo apt install ros-humble-realsense2-camera`. Запустите драйвер и оставьте терминал открытым.

```bash
source ~/g1/g1_palm_detector/env.sh
ros2 launch realsense2_camera rs_launch.py \
  camera_namespace:=camera camera_name:=camera \
  enable_color:=true enable_depth:=true enable_sync:=true \
  align_depth.enable:=true publish_tf:=true \
  rgb_camera.color_profile:=640x480x15 depth_module.depth_profile:=640x480x15
```

В исходном терминале проверьте один кадр.

```bash
cd ~/g1/g1_palm_detector
bash collect_acceptance.sh --probe
```

Ожидается JSON с `"frames": 1` и ненулевым числом в `valid_depth_points`. Если префикс топиков отличается, например `/camera`, выполните `export PALM_CAMERA_NS=/camera` перед проверкой и запуском детектора.

### 7. Запустить детектор

```bash
cd ~/g1/g1_palm_detector
source ./env.sh
ros2 launch g1_palm_detector palm.launch.py
```

Оставьте терминал открытым. Дождитесь сообщения `Ожидаю RGB-D. Выход: /cv/hand_pos`. Аргументы запуска можно переопределить, например `ros2 launch g1_palm_detector palm.launch.py camera_ns:=/camera`.

### 8. Проверить публикацию

В новом терминале на G1 выполните

```bash
source ~/g1/g1_palm_detector/env.sh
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
| `Package 'g1_palm_detector' not found` | Выполните шаг 5 и подключите `env.sh` в текущем терминале. |
| Ошибка Python, модели или URDF | Проверьте пути в `ros2 launch g1_palm_detector palm.launch.py --show-args` и повторите шаг 4 на G1. |
| Нет `rt/lf/lowstate` | Проверьте штатную телеметрию, подключение SDK к сети робота и DDS-домен 0. |
| Нет RGB-D или TF | Проверьте префикс камеры, домен ROS и параметры `align_depth.enable` и `publish_tf`. |
| `stale_frame` | Проверьте часы камеры и детектора. Возраст кадра должен быть от 0 до 1,5 с. |
| `stale_pose` | Расхождение времени кадра и чтения пояса превысило 2 с. Проверьте синхронизацию часов и поступление телеметрии. |
| Топик есть, но точек нет | Проверьте рабочую зону и глубину. Нужна одна открытая ладонь при неподвижном поясе. |

## Как поменять формат cv/hand_pos

В начале [palm_node.py](palm_node.py) найдите блок **Формат cv/hand_pos**. В нём находятся импорт типа, `HAND_POS_TYPE` и функция `make_hand_pos(x, y, z, stamp)`. Для передачи только трёх координат замените блок целиком следующим кодом.

```python
from geometry_msgs.msg import Point

HAND_POS_TYPE = Point


def make_hand_pos(x, y, z, stamp):
    return HAND_POS_TYPE(x=x, y=y, z=z)
```

Перезапустите ноду и поменяйте тип у подписчиков. Пример с `Point` не передаёт время и систему координат. Для существующего подписчика `g1_handshake` оставьте `PointStamped`.
