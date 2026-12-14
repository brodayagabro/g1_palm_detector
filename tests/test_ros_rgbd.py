"""Run with /usr/bin/python3 -m unittest discover -s tests after sourcing ROS 2."""

import io
import struct
import unittest
from unittest.mock import Mock, patch

import numpy as np
from geometry_msgs.msg import Transform
from sensor_msgs.msg import CameraInfo, Image

from palm import Stream, zone_roi
from ros_rgbd_capture import RgbdCapture, aligned_images, depth_to_color_from_tf


def messages():
    rgb = Image(width=8, height=8, encoding="bgr8", step=25,
                data=(bytes([10, 20, 30]) * 8 + b"x") * 8)
    depth = Image(width=8, height=8, encoding="16UC1", step=16, is_bigendian=1,
                  data=struct.pack(">H", 500) * 64)
    info = CameraInfo(width=8, height=8, k=[100., 0., 4., 0., 100., 4., 0., 0., 1.])
    for msg in (rgb, depth, info):
        msg.header.stamp.sec = 100
        msg.header.frame_id = "camera_color_optical_frame"
    return rgb, depth, info


class RosFrames(unittest.TestCase):
    def test_roundtrip(self):
        capture = Mock(frames=0, last_stamp=0, profile=None, output=io.BytesIO())
        tf = Transform()
        tf.rotation.w = 1.
        tf.translation.x = 0.015
        capture.tf_buffer.lookup_transform.return_value.transform = tf
        rgb, depth, info = messages()
        with patch("ros_rgbd_capture.time.time_ns", return_value=100050000000):
            RgbdCapture.write_frame(capture, rgb, depth, info)
            capture.last_frame = 0
            RgbdCapture.write_frame(capture, rgb, depth, info)
        capture.output.seek(0)
        stream = Stream(capture.output)
        frame, = stream
        self.assertEqual(frame.timestamp_ms, 100000.)
        self.assertEqual(stream.profile["depth_to_color"][9], 0.015)
        np.testing.assert_array_equal(frame.rgb[1, 0], [30, 20, 10])
        # Already aligned. Translation belongs only in the mount transform.
        np.testing.assert_allclose(frame.surface([5, 3], 1, 0.25, 2), [.005, -.005, .5])
        self.assertIsNotNone(zone_roi(frame, (np.eye(4), [-1, -1, 0], [1, 1, 1])))

    def test_float_depth_and_rgb(self):
        rgb, depth, info = messages()
        rgb.encoding = "rgb8"
        depth.encoding, depth.step, depth.is_bigendian = "32FC1", 32, 0
        depth.data = struct.pack("<f", .75) * 64
        image, meters, _ = aligned_images(rgb, depth, info)
        np.testing.assert_array_equal(image[0, 0], [10, 20, 30])
        np.testing.assert_allclose(meters, .75)

    def test_bad_input(self):
        for field, value in [("width", 7), ("step", 8), ("encoding", "mono8")]:
            rgb, depth, info = messages()
            setattr(depth, field, value)
            with self.assertRaises(ValueError):
                aligned_images(rgb, depth, info)
        rgb, depth, info = messages()
        depth.header.frame_id = "unaligned_depth"
        with self.assertRaises(ValueError):
            aligned_images(rgb, depth, info)
        tf = Transform()
        tf.rotation.w = 0.
        with self.assertRaises(ValueError):
            depth_to_color_from_tf(tf)

    def test_legacy_recording(self):
        data = b"G1RGBD01" + struct.pack("<4I", 1, 1, 1, 1)
        data += struct.pack("<I5sI1s", 5, b"D435i", 1, b"1")
        data += struct.pack("<12f", *np.eye(3).ravel(), .01, 0., 0.)
        data += struct.pack("<d3s5f", 100., b"rgb", 0., 0., .5, 0., 0.)
        stream = Stream(io.BytesIO(data))
        stream.check_g1_camera()
        frame, = stream
        np.testing.assert_allclose(frame.vertices, [[0., 0., .5]])
        np.testing.assert_allclose(frame.translation, [.01, 0., 0.])
