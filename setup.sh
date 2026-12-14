#!/usr/bin/env bash
# Install user-local inference dependencies and save validated paths for ros2 launch.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
data=${PALM_HOME:-$HOME/.local/share/g1_palm_detector}
sdk=${UNITREE_SDK:-$HOME/unitree_sdk2_python}
urdf=${PALM_URDF:-$HOME/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf}
model=${PALM_MODEL:-$data/models/hand_landmarker.task}
# Reuse the detector environment without installing packages into it.
if [[ -z ${PALM_PYTHON:-} && -x $HOME/miniconda3/envs/g1-palm/bin/python ]]; then
    PALM_PYTHON="$HOME/miniconda3/envs/g1-palm/bin/python"
fi
python=${PALM_PYTHON:-$data/python/bin/python3.12}
telemetry=${PALM_TELEMETRY_PYTHON:-/usr/bin/python3}

fail() { printf 'Ошибка настройки G1: %s\n' "$*" >&2; exit 1; }
[[ $# == 0 || ( $# == 1 && $1 == --configure-only ) ]] ||
    fail 'Использование: bash setup.sh [--configure-only]'
[[ -d $sdk/unitree_sdk2py ]] || fail "Не найден SDK в $sdk. Проверьте UNITREE_SDK."
[[ -r $urdf ]] || fail "Нет файла $urdf. Укажите PALM_URDF."
/usr/bin/python3 -c 'import rclpy, message_filters, tf2_ros, sensor_msgs.msg, std_msgs.msg, geometry_msgs.msg, numpy, cv2' ||
    fail 'Проверьте зависимости ROS и source /opt/ros/humble/setup.bash'
/usr/bin/python3 - "$urdf" <<'PY'
import sys, xml.etree.ElementTree as ET
if ET.parse(sys.argv[1]).getroot().get("name") != "g1_29dof_rev_1_0_with_inspire_hand_FTP":
    sys.exit("URDF не соответствует поддерживаемой модели G1 с кистями Inspire FTP")
PY
mkdir -p "$data"
telemetry_ready() {
    PYTHONPATH="$sdk${PYTHONPATH:+:$PYTHONPATH}" "$telemetry" -B -c '
from unitree_sdk2py.core.channel import ChannelSubscriber
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowState_'
}

if [[ $# == 0 ]]; then
    if ! telemetry_ready 2>/dev/null && [[ -z ${PALM_TELEMETRY_PYTHON:-} ]]; then
        telemetry="$data/telemetry/bin/python"
        export CYCLONEDDS_HOME="$data/dds"
        if ! telemetry_ready 2>/dev/null; then
            /usr/bin/python3 -m venv --system-site-packages "$data/telemetry"
            if [[ ! -d $data/cyclonedds/.git ]]; then
                git clone --depth 1 --branch releases/0.10.x \
                    https://github.com/eclipse-cyclonedds/cyclonedds.git "$data/cyclonedds"
            fi
            cmake -S "$data/cyclonedds" -B "$data/dds-build" \
                -DCMAKE_INSTALL_PREFIX="$data/dds" -DCMAKE_BUILD_TYPE=Release
            cmake --build "$data/dds-build" --target install --parallel 2
            "$telemetry" -m pip install 'cyclonedds==0.10.2'
        fi
    fi
    if [[ -z ${PALM_PYTHON:-} ]]; then
        [[ $(uname -m) == aarch64 ]] || fail 'Для x86_64 укажите PALM_PYTHON с установленным MediaPipe.'
        if [[ ! -x $python ]]; then
            archive='cpython-3.12.16+20261026-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz'
            curl --http1.1 -fL --retry 3 --retry-all-errors \
                "https://github.com/astral-sh/python-build-standalone/releases/download/20261026/$archive" \
                -o "$data/$archive"
            printf '%s  %s\n' bb4b6392670c5d3f93876996fcaa19858a4a413a0c7720144c18b0d6f1f0db2d \
                "$data/$archive" | sha256sum -c -
            tar -xzf "$data/$archive" -C "$data"
        fi
        env -u PYTHONPATH "$python" -s -m pip install --only-binary=:all: -r requirements-g1.txt
    fi
    if [[ -z ${PALM_MODEL:-} && ! -s $model ]]; then
        bash fetch-model.sh "$data/models"
    fi
fi

telemetry_ready || fail "Не удалось импортировать Unitree SDK через $telemetry"
[[ -x $python && -s $model ]] || fail 'Проверьте PALM_PYTHON и PALM_MODEL.'
PYTHONPATH="${PALM_SITE:-}" "$python" -s -B -c 'import cv2, numpy, mediapipe as mp; print("MediaPipe", mp.__version__); print(mp.tasks.vision.HandLandmarker)'
/usr/bin/python3 - "$data/config.json" "$python" "$model" "$urdf" "$sdk" "$telemetry" <<'PY'
import json, os, sys
from pathlib import Path
config = Path(sys.argv[1])
# Keep symlinks to virtual environment interpreters intact.
paths = dict(zip(("python", "model", "urdf", "sdk", "telemetry_python"),
                 map(os.path.abspath, sys.argv[2:])))
paths["site"] = os.environ.get("PALM_SITE", "")
paths["dds"] = os.environ.get("CYCLONEDDS_HOME", "")
config.write_text(json.dumps(paths, indent=2) + "\n")
print("Проверены зависимости и пути. Настройки сохранены в", config)
PY
