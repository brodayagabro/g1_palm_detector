"""G1RGBD02 aligned RGB-D format shared with g1_cup_detector (5769a8e)."""

import json
import struct
from dataclasses import dataclass

import numpy as np


MAGIC = b"G1RGBD02"
MAX_FRAME_AGE_MS = 1500


@dataclass(frozen=True)
class ColorProfile:
    frame_id: str
    k: tuple
    d: tuple
    distortion_model: str

    def __post_init__(self):
        if (not self.frame_id or len(self.k) != 9 or not np.isfinite(self.k).all()
                or min(self.k[0], self.k[4]) <= 0 or not np.isfinite(self.d).all()):
            raise ValueError("Некорректная калибровка RGB-камеры")
        if any(self.d):
            supported = {"plumb_bob": (4, 5), "rational_polynomial": (8, 12, 14)}
            if len(self.d) not in supported.get(self.distortion_model, ()):
                raise ValueError(f"Неизвестная модель дисторсии: {self.distortion_model}")

    def pixel_rays(self, width, height):
        """Precompute color optical rays at unit Z, in row-major pixel order."""
        pixels = np.indices((height, width), dtype=np.float32)[::-1].reshape(2, -1).T.copy()
        rays = np.ones((len(pixels), 3), dtype=np.float32)
        if any(self.d):
            import cv2
            k = np.array(self.k, dtype=float).reshape(3, 3)
            rays[:, :2] = cv2.undistortPoints(
                pixels[:, None, :], k, np.array(self.d, dtype=float)
            ).reshape(-1, 2)
        else:
            rays[:, 0] = (pixels[:, 0] - self.k[2]) / self.k[0]
            rays[:, 1] = (pixels[:, 1] - self.k[5]) / self.k[4]
        return pixels, rays


def validate_extrinsics(values):
    extrinsics = np.asarray(values, dtype=float)
    if extrinsics.shape != (12,) or not np.isfinite(extrinsics).all():
        raise ValueError("Некорректный TF глубина–RGB")
    rotation = extrinsics[:9].reshape((3, 3), order="F")
    if (not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-5)
            or not np.isclose(np.linalg.det(rotation), 1.0, atol=1e-5)):
        raise ValueError("Некорректное вращение глубина–RGB")
    return extrinsics


def write_aligned_header(output, width, height, profile, depth_to_color):
    metadata = dict(vars(profile), depth_to_color=validate_extrinsics(depth_to_color).tolist())
    header = json.dumps(metadata, allow_nan=False).encode()
    output.write(MAGIC + struct.pack("<3I", width, height, len(header)) + header)


def write_aligned_frame(output, timestamp_ms, rgb, depth_m):
    output.write(struct.pack("<d", timestamp_ms))
    output.write(memoryview(np.ascontiguousarray(rgb, dtype=np.uint8)).cast("B"))
    output.write(memoryview(np.ascontiguousarray(depth_m, dtype="<f4")).cast("B"))
    output.flush()
