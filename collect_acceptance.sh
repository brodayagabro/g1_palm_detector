#!/usr/bin/env bash
set -euo pipefail

app=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
bundle=$(dirname -- "$app")
urdf=${PALM_URDF:-$HOME/g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf}
sdk=${UNITREE_SDK:-$HOME/unitree_sdk2_python}
model=${PALM_MODEL:-$bundle/models/hand_landmarker.task}
python=${PALM_PYTHON:-$bundle/python/bin/python3.12}
telemetry_python=${PALM_TELEMETRY_PYTHON:-/usr/bin/python3}
capture="$app/ros_rgbd_capture.py"
mode=${1-}
prior=${2-}
positions=(1 2 3)

fail() {
    printf 'Захват отменён: %s\n' "$*" >&2
    exit 1
}

if [[ $mode == --once || $mode == --live || $mode == --ros ]]; then
    run=''
    exec 3>&1
    exec 1>&2
    pose_pid=''
    finish_capture() {
        local result=$?
        if [[ -n $pose_pid ]]; then
            kill "$pose_pid" 2>/dev/null || true
            wait "$pose_pid" 2>/dev/null || true
        fi
        if [[ -n $run ]]; then
            rm -rf -- "$run" || true
        fi
        if (( result != 0 )) && [[ $mode == --once ]]; then
            printf '{"frame_id":"base_link","status":"error"}\n' >&3
        fi
    }
    trap finish_capture EXIT
fi

case "$mode" in
    ""|--probe|--once|--live|--ros) [[ $# -le 1 ]] || fail 'лишние аргументы' ;;
    --replay|--replace-third) [[ $# -eq 2 && -d $prior ]] || fail 'укажите папку существующего прогона' ;;
    *) fail 'допустимы --ros, --once, --live, --probe, --replay RUN и --replace-third RUN' ;;
esac
if [[ $mode == --replace-third ]]; then positions=(3); fi
if [[ -n $prior ]]; then
    prior=$(realpath -- "$prior")
    for i in 1 2 3; do
        [[ $mode == --replace-third && $i == 3 ]] && continue
        [[ -r $prior/pose$i.rgbd && -r $prior/pose$i.waist.json ]] ||
            fail "в предыдущем прогоне нет записи положения $i"
    done
fi
if [[ $mode != --replay ]]; then
    [[ -r $capture ]] || fail 'нет скрипта захвата ROS RGB-D'
    /usr/bin/python3 -c 'import rclpy, message_filters, tf2_ros, sensor_msgs.msg, numpy' ||
        fail 'проверьте зависимости и подключите окружение ROS 2 Humble'
fi
if [[ $mode == --probe ]]; then
    /usr/bin/python3 -B "$capture" 1 | /usr/bin/python3 -B "$app/palm.py" probe
    exit
fi
[[ -x $python && -r $urdf && -r $model ]] ||
    fail 'отсутствует Python, URDF или модель ладони'

if [[ $mode == --once || $mode == --live || $mode == --ros ]]; then
    run=$(mktemp -d "$app/once.XXXXXX")
else
    run=$(mktemp -d "$app/run.XXXXXX")
    printf 'Результаты сохраняются в %s\n' "$run"
fi

zone=(--zone-min 0.29 -0.17 0.11 --zone-max 0.47 0.18 0.285)
options=(PYTHONPATH="$bundle/site" PYTHONNOUSERSITE=1 MPLCONFIGDIR="$run/mpl-cache")
options+=(OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1)

if [[ $mode != --replay ]]; then
    [[ -d $sdk/unitree_sdk2py ]] || fail 'не найден установленный Unitree SDK'
    # The recorder starts ROS capture as a child. Preserve the sourced ROS Python paths.
    sdk_path="$sdk${PYTHONPATH:+:$PYTHONPATH}"
    if [[ $mode == --live || $mode == --ros ]]; then
        PYTHONPATH="$sdk_path" "$telemetry_python" -B "$app/waist_live.py" "$run/waist.json" &
        pose_pid=$!
        for (( attempt=0; attempt<25; attempt++ )); do
            [[ -s $run/waist.json ]] && break
            sleep 0.2
        done
        [[ -s $run/waist.json ]] || fail 'не получена телеметрия пояса'
        live=(--model "$model" --urdf "$urdf" --waist "$run/waist.json")
        if [[ $mode == --ros ]]; then
            /usr/bin/python3 -B "$app/palm_node.py" "$python" "$run/mpl-cache" "${live[@]}" "${zone[@]}"
            exit
        fi
        nice -n 10 /usr/bin/python3 -B "$capture" 0 |
            nice -n 10 env "${options[@]}" "$python" -B "$app/live_palm.py" "${live[@]}" "${zone[@]}" >&3
        exit
    fi
    recorder=(timeout --kill-after=3s 34s nice -n 15 env PYTHONPATH="$sdk_path"
              "$telemetry_python" -B "$app/record_pose.py" --capture "$capture")
    if [[ $mode == --once ]]; then
        "${recorder[@]}" --frames 1 "$run/palm.rgbd"
    else
        prompts=(
            'Ладонь перед роботом, немного слева от его центра'
            'Сместите ладонь ещё влево не менее чем на 5 см'
            'Перенесите ладонь на 8–10 см ближе к G1 относительно первой позы и немного поверните её к камере'
        )
        for i in "${positions[@]}"; do
            if ! read -r -t 20 -p "Положение $i. ${prompts[i-1]}. Enter запускает запись. "; then
                printf '\nВремя ожидания истекло или запись отменена\n' >&2
                exit 1
            fi
            printf 'Удерживайте положение до надписи «Кадры записаны».\n'
            "${recorder[@]}" --frames 30 "$run/pose$i.rgbd"
            printf 'Кадры записаны.\n'
        done
    fi
fi

palm() {
    timeout --kill-after=3s 110s nice -n 15 env "${options[@]}" "$python" -B "$app/palm.py" "$@"
}

if [[ $mode == --once ]]; then
    palm nominal --input "$run/palm.rgbd" --urdf "$urdf" --telemetry "$run/palm.waist.json" "${zone[@]}" "$run/calibration.json" > /dev/null
    result=$(palm detect --input "$run/palm.rgbd" --model "$model" --calibration "$run/calibration.json")
    [[ -n $result && $result != *$'\n'* ]] || fail 'для одного кадра ожидалась одна строка результата'
    printf '%s\n' "$result" >&3
    exit
fi

for i in 1 2 3; do
    clip="$run/pose$i"
    src="$clip"
    if [[ $mode == --replay || ( $mode == --replace-third && $i != 3 ) ]]; then
        src="$prior/pose$i"
    fi
    palm nominal --input "$src.rgbd" --urdf "$urdf" --telemetry "$src.waist.json" "${zone[@]}" "$clip.calibration.json" > "$clip.geometry.json"
    palm detect --input "$src.rgbd" --model "$model" --calibration "$clip.calibration.json" > "$clip.jsonl"
done
palm check "$run/pose1.jsonl" "$run/pose2.jsonl" "$run/pose3.jsonl"
