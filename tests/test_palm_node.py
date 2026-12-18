"""ROS transport test. All application topics are remapped away from the robot."""

import io
import json
import os
import time
import unittest
from unittest.mock import Mock

import rclpy
from geometry_msgs.msg import PointStamped, TransformStamped
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import String

from live_palm import latest_frames
from palm import Stream
from palm_node import PalmNode
from ros_rgbd_capture import CAMERA_INFO_TOPIC, COLOR_TOPIC, DEPTH_OPTICAL_FRAME, DEPTH_TOPIC
from test_ros_rgbd import messages


class WorkerTest(unittest.TestCase):
    def test_wait_past_camera_timeout(self):
        def stream():
            yield "before"
            time.sleep(3.3)
            yield "after"

        self.assertEqual(list(latest_frames(stream())), ["before", "after"])


class PalmTopicTest(unittest.TestCase):
    def setUp(self):
        prefix = f"/palm_test_{os.getpid()}"
        topics = [COLOR_TOPIC, DEPTH_TOPIC, CAMERA_INFO_TOPIC, "cv/hand_pos", "cv/error"]
        args = ["--ros-args"]
        for i, topic in enumerate(topics):
            args.extend(["-r", f"{topic}:={prefix}/topic_{i}"])
        rclpy.init(args=args)
        self.addCleanup(rclpy.try_shutdown)
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, write_fd)
        self.write_fd = write_fd
        self.frames = io.BytesIO()
        worker = Mock(stdin=self.frames, stdout=os.fdopen(read_fd, "rb"))
        worker.poll.return_value = None
        self.addCleanup(worker.stdout.close)
        self.node = PalmNode(worker)
        self.addCleanup(self.node.destroy_node)
        self.points, self.errors = [], []
        self.node.create_subscription(PointStamped, "cv/hand_pos", self.points.append, 1)
        self.node.create_subscription(String, "cv/error", self.errors.append, 10)

    def spin_until(self, condition):
        deadline = time.monotonic() + 3
        while not condition() and time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.02)
        self.assertTrue(condition())

    def camera_publishers(self):
        rgb, depth, info = messages()
        tf = TransformStamped()
        tf.header.frame_id = rgb.header.frame_id
        tf.child_frame_id = DEPTH_OPTICAL_FRAME
        tf.transform.rotation.w = 1.
        self.node.tf_buffer.set_transform_static(tf, "test")
        pubs = [(self.node.create_publisher(type(msg), topic, qos_profile_sensor_data), msg)
                for topic, msg in ((COLOR_TOPIC, rgb), (DEPTH_TOPIC, depth),
                                   (CAMERA_INFO_TOPIC, info))]
        self.spin_until(lambda: all(pub.get_subscription_count() for pub, _ in pubs)
                        and self.node.hand_pos.get_subscription_count() > 0
                        and self.node.errors.get_subscription_count() > 0)
        return pubs

    def send_frame(self, pubs):
        count = self.node.frames
        stamp = self.node.get_clock().now().to_msg()
        for pub, msg in pubs:
            msg.header.stamp = stamp
            pub.publish(msg)
        self.spin_until(lambda: self.node.frames == count + 1)
        return stamp

    def test_from_camera_to_point(self):
        stamp = self.send_frame(self.camera_publishers())
        frame, = Stream(io.BytesIO(self.frames.getvalue()))
        # Replace only the inference result. Capture and both DDS topics are real.
        result = dict(status="detected", timestamp_ms=frame.timestamp_ms,
                      frame_id="base_link", xyz_m=[.4, -.1, .2])
        payload = json.dumps(result).encode() + b"\n"
        os.write(self.write_fd, payload[:10])
        self.node.read_results()
        self.assertFalse(self.points)
        os.write(self.write_fd, payload[10:])
        self.spin_until(lambda: len(self.points) == 1)
        point = self.points[0]
        self.assertEqual(point.header.stamp, stamp)
        self.assertEqual(point.header.frame_id, "base_link")
        self.assertEqual([point.point.x, point.point.y, point.point.z], result["xyz_m"])
        os.write(self.write_fd, payload + b'{"status":"stale_pose"}\n')
        self.spin_until(lambda: bool(self.errors))
        self.assertEqual(self.errors[0].data, "stale_pose")
        self.assertEqual(len(self.points), 1)

    def test_rgbd_outage_and_recovery(self):
        pubs = self.camera_publishers()
        self.send_frame(pubs)
        old = dict(status="detected", timestamp_ms=self.node.stamps[-1][0],
                   frame_id="base_link", xyz_m=[.4, -.1, .2])
        # Advance only the watchdog so a delayed result would still pass the age check.
        self.node.last_frame -= 3.1
        self.spin_until(lambda: bool(self.errors))
        self.assertEqual(self.errors[0].data, "rgbd_timeout")
        self.assertFalse(self.node.stamps)
        os.write(self.write_fd, json.dumps(old).encode() + b"\n")
        self.node.read_results()
        self.assertFalse(self.points)

        stamp = self.send_frame(pubs)
        fresh = dict(old, timestamp_ms=self.node.stamps[-1][0])
        for result in (old, fresh):
            os.write(self.write_fd, json.dumps(result).encode() + b"\n")
        self.spin_until(lambda: bool(self.points))
        self.assertEqual([p.header.stamp for p in self.points], [stamp])
        self.assertEqual(len(self.errors), 1)
        # A separate outage must be reported even inside the previous throttle window.
        self.node.last_frame -= 3.1
        self.spin_until(lambda: len(self.errors) == 2)
        self.assertEqual(self.errors[1].data, "rgbd_timeout")

    def test_skip_missing_or_invalid_points(self):
        stamp = self.node.get_clock().now().to_msg()
        row = dict(status="detected", frame_id="base_link", timestamp_ms=time.time_ns()/1e6,
                   xyz_m=[.4, -.1, .2])
        with unittest.mock.patch.object(self.node.hand_pos, "publish") as publish:
            for change in (dict(status="no_hand"), dict(status="multiple_palms"),
                           dict(status="no_depth"), dict(xyz_m=[.4, float("nan"), .2]),
                           dict(frame_id="camera"), dict(timestamp_ms=row["timestamp_ms"]-2000)):
                sample = dict(row, **change)
                self.node.stamps.clear()
                self.node.stamps.append((sample["timestamp_ms"], stamp))
                self.node.handle_result(sample)
            publish.assert_not_called()
