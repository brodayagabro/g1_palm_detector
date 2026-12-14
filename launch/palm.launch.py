"""Start the ROS palm detector and the read-only G1 waist subscriber."""

import json
import os
from pathlib import Path

from ament_index_python.packages import get_package_prefix
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, Shutdown
from launch.logging import launch_config
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    package = "g1_palm_detector"
    app = Path(get_package_prefix(package)) / "lib" / package
    data = Path(os.getenv("PALM_HOME", Path.home() / ".local/share/g1_palm_detector"))
    config = data / "config.json"
    saved = json.loads(config.read_text()) if config.is_file() else {}
    conda_python = Path.home() / "miniconda3/envs/g1-palm/bin/python"
    default_python = conda_python if os.access(conda_python, os.X_OK) else data / "python/bin/python3.12"
    defaults = {
        "python": ("PALM_PYTHON", default_python),
        "model": ("PALM_MODEL", data / "models/hand_landmarker.task"),
        "urdf": ("PALM_URDF", Path.home() / "g1_29dof_rev_1_0_with_inspire_hand_FTP.urdf"),
        "sdk": ("UNITREE_SDK", Path.home() / "unitree_sdk2_python"),
        "telemetry_python": ("PALM_TELEMETRY_PYTHON", "/usr/bin/python3"),
        "camera_ns": ("PALM_CAMERA_NS", "/camera/camera"),
        "depth_frame": ("PALM_DEPTH_FRAME", "camera_depth_optical_frame"),
    }
    help_text = {
        "python": "Интерпретатор Python с MediaPipe",
        "model": "Путь к hand_landmarker.task",
        "urdf": "URDF робота G1 с кистями Inspire FTP",
        "sdk": "Каталог с unitree_sdk2py",
        "telemetry_python": "Интерпретатор Python с Cyclone DDS",
        "camera_ns": "Общий префикс топиков RGB, выровненной глубины и CameraInfo",
        "depth_frame": "Оптический фрейм глубины в TF",
    }
    arguments = [
        DeclareLaunchArgument(key, default_value=os.getenv(env, saved.get(key, str(default))),
                              description=help_text[key])
        for key, (env, default) in defaults.items()
    ]
    # Each launch gets its own directory, so an earlier session cannot supply the pose.
    run = Path(launch_config.log_dir)
    waist = str(run / "waist.json")
    telemetry_env = {"PYTHONPATH": [LaunchConfiguration("sdk"), os.pathsep,
                                    os.environ.get("PYTHONPATH", "")]}
    if saved.get("dds"):
        telemetry_env["CYCLONEDDS_HOME"] = saved["dds"]
    telemetry = ExecuteProcess(
        cmd=[LaunchConfiguration("telemetry_python"), "-B", str(app / "waist_live.py"), waist],
        additional_env=telemetry_env,
        output="screen", on_exit=Shutdown(reason="Чтение телеметрии пояса завершено"),
    )
    detector = Node(
        package=package, executable="palm_node.py", output="screen",
        arguments=[LaunchConfiguration("python"), str(run / "mpl-cache"),
                   "--model", LaunchConfiguration("model"), "--urdf", LaunchConfiguration("urdf"),
                   "--waist", waist, "--zone-min", "0.29", "-0.17", "0.11",
                   "--zone-max", "0.47", "0.18", "0.285"],
        additional_env={"PALM_SITE": os.getenv("PALM_SITE", saved.get("site", "")),
                        "PALM_CAMERA_NS": LaunchConfiguration("camera_ns"),
                        "PALM_DEPTH_FRAME": LaunchConfiguration("depth_frame")},
        on_exit=Shutdown(reason="Детектор ладони завершён"),
    )
    return LaunchDescription([*arguments, telemetry, detector])
