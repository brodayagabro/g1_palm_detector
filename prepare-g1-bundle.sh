#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $# -ne 1 ]]; then
    printf 'Использование: bash prepare-g1-bundle.sh НОВАЯ_ПАПКА\n' >&2
    exit 2
fi
python="${G1_BUILD_PYTHON:-/usr/bin/python3.12}"
"$python" -c 'import sys; assert sys.version_info[:2] == (3, 12), "Нужен Python 3.12 на ноутбуке"'
command -v uv > /dev/null
mkdir -- "$1"
bundle=$(realpath -- "$1")
mkdir -p -- "$bundle/app/launch"

archive='cpython-3.12.16+20261026-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz'
curl --http1.1 -fL --retry 3 --retry-all-errors --connect-timeout 15 \
    "https://github.com/astral-sh/python-build-standalone/releases/download/20261026/$archive" \
    -o "$bundle/$archive"
printf '%s  %s\n' bb4b6392670c5d3f93876996fcaa19858a4a413a0c7720144c18b0d6f1f0db2d "$bundle/$archive" | sha256sum -c -
tar -xzf "$bundle/$archive" -C "$bundle"
unlink "$bundle/$archive"

uv --no-cache pip install --python "$python" --python-version 3.12.16 \
    --python-platform aarch64-manylinux_2_31 --only-binary :all: \
    --target "$bundle/site" -r requirements-g1.txt
bash fetch-model.sh "$bundle/models"
cp -- aligned_rgbd.py ros_rgbd_capture.py collect_acceptance.sh g1_geometry.py \
    live_palm.py palm.py palm_node.py record_pose.py waist_live.py "$bundle/app/"
cp -- CMakeLists.txt package.xml env.sh setup.sh fetch-model.sh requirements-g1.txt README.md "$bundle/app/"
cp -- launch/palm.launch.py "$bundle/app/launch/"
printf '\nГотовый комплект: %s\n' "$bundle"
