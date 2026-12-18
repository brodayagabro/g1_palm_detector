#!/usr/bin/python3
"""ROS 2 node for the G1 palm detector. Start with ros2 launch g1_palm_detector palm.launch.py."""

from collections import deque
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.utilities import remove_ros_args
from std_msgs.msg import String

from aligned_rgbd import MAX_FRAME_AGE_MS
from ros_rgbd_capture import RgbdCapture


# --- Формат cv/hand_pos. Для другого сообщения измените только этот блок. ---
from geometry_msgs.msg import PointStamped

HAND_POS_TYPE = PointStamped


def make_hand_pos(x, y, z, stamp):
    """x, y, z — метры в base_link. stamp — время съёмки RGB (ROS Time)."""
    msg = HAND_POS_TYPE()
    msg.header.stamp = stamp
    msg.header.frame_id = "base_link"
    msg.point.x = x
    msg.point.y = y
    msg.point.z = z
    return msg
# --- Конец формата cv/hand_pos. ---


RGBD_TIMEOUT_S = 3.0


class PalmNode(RgbdCapture):
    def __init__(self, worker):
        super().__init__(worker.stdin, node_name="palm_detector")
        self.worker = worker
        self.hand_pos = self.create_publisher(HAND_POS_TYPE, "cv/hand_pos", 1)
        self.errors = self.create_publisher(String, "cv/error", 10)
        # Preserve the exact ROS stamp. The detector returns floating-point milliseconds.
        self.stamps = deque(maxlen=16)
        self.pending = b""
        self.last_error = None
        self.last_error_time = 0.0
        os.set_blocking(worker.stdout.fileno(), False)
        self.create_timer(0.02, self.read_results)
        self.get_logger().info(f"Ожидаю RGB-D. Выход: {self.hand_pos.topic_name}")

    def report_error(self, reason):
        now = time.monotonic()
        if reason == self.last_error and now - self.last_error_time < 5:
            return
        self.last_error, self.last_error_time = reason, now
        self.get_logger().error(reason)
        self.errors.publish(String(data=reason))

    def write_frame(self, rgb, depth, info):
        before = self.frames
        super().write_frame(rgb, depth, info)
        if self.frames != before:
            if self.last_error == "rgbd_timeout":
                self.last_error = None
                self.get_logger().info("Поток RGB-D восстановлен")
            self.stamps.append((self.last_stamp / 1_000_000, rgb.header.stamp))

    def read_results(self):
        if self.worker.poll() is not None:
            raise RuntimeError(f"Детектор завершился с кодом {self.worker.returncode}")
        gap = time.monotonic() - self.last_frame
        lost = self.frames > 0 and gap >= RGBD_TIMEOUT_S
        if lost:
            # Late results from before the outage must never match a new frame.
            self.stamps.clear()
            self.report_error("rgbd_timeout")
        elif not self.frames and gap > 5:
            self.report_error("Нет TF глубина–RGB" if self.waiting_for_tf
                              else "Нет синхронных RGB-D и CameraInfo")
        data = self.worker.stdout.read()
        if not data:
            return
        self.pending += data
        while b"\n" in self.pending:
            line, self.pending = self.pending.split(b"\n", 1)
            if not lost:
                self.handle_result(json.loads(line))

    def handle_result(self, row):
        status = row["status"]
        if status in ("stale_frame", "stale_pose"):
            self.report_error(status)
            return
        if status != "detected":
            return
        timestamp = row["timestamp_ms"]
        while self.stamps and self.stamps[0][0] < timestamp:
            self.stamps.popleft()
        if not self.stamps or self.stamps[0][0] != timestamp:
            return
        _, stamp = self.stamps.popleft()
        if not 0 <= time.time_ns() / 1_000_000 - timestamp <= MAX_FRAME_AGE_MS:
            self.report_error("stale_frame")
            return
        xyz = row["xyz_m"]
        if row["frame_id"] != "base_link" or len(xyz) != 3 or not all(map(math.isfinite, xyz)):
            self.report_error("Некорректные координаты ладони")
            return
        self.hand_pos.publish(make_hand_pos(*map(float, xyz), stamp))


def main():
    args = remove_ros_args()[1:]
    if len(args) < 3 or "--waist" not in args or "--model" not in args:
        sys.exit("Запуск: ros2 launch g1_palm_detector palm.launch.py")
    python, cache, *detector_args = args
    model = Path(detector_args[detector_args.index("--model") + 1])
    if not os.access(python, os.X_OK):
        sys.exit(f"Нет Python для MediaPipe: {python}. Проверьте PALM_PYTHON и шаг 3 README.")
    if not model.is_file() or not model.stat().st_size:
        sys.exit(f"Нет модели ладони: {model}. Выполните шаг 3.3 README или укажите model:=путь.")

    waist = Path(detector_args[detector_args.index("--waist") + 1])
    deadline = time.monotonic() + 8
    while not waist.is_file():
        if time.monotonic() >= deadline:
            sys.exit("Не получена телеметрия rt/lf/lowstate. Проверьте SDK и подключение к G1.")
        time.sleep(0.1)
    app = Path(__file__).resolve().parent
    env = dict(os.environ, PYTHONPATH=os.getenv("PALM_SITE", str(app.parent / "site")),
               PYTHONNOUSERSITE="1", MPLCONFIGDIR=cache, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    command = [python, "-B", str(app / "live_palm.py"), *detector_args]
    rclpy.init()
    node = None
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env=env) as worker:
            try:
                node = PalmNode(worker)
                rclpy.spin(node)
            finally:
                if worker.poll() is None:
                    worker.terminate()
                    try:
                        worker.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        worker.kill()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        if node is not None and rclpy.ok():
            node.report_error(str(error))
        else:
            print(error, file=sys.stderr)
        return 1
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
