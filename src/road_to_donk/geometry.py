"""Geometri pandangan: vektor arah, frustum FOV, dan error sudut crosshair.

Konvensi Source: yaw 0 = +X, 90 = +Y; pitch positif = menunduk.
"""

from __future__ import annotations

import math

import numpy as np

from road_to_donk.config import HFOV_HALF_DEG, VFOV_HALF_DEG


def forward_vectors(pitch_deg: np.ndarray, yaw_deg: np.ndarray):
    """Basis pandangan (forward, right, up), masing-masing array (n, 3)."""
    p, y = np.radians(pitch_deg), np.radians(yaw_deg)
    f = np.stack([np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), -np.sin(p)], axis=1)
    r = np.stack([np.sin(y), -np.cos(y), np.zeros_like(y)], axis=1)
    u = np.cross(r, f)
    return f, r, u


def in_frustum(d: np.ndarray, f, r, u, hfov=HFOV_HALF_DEG, vfov=VFOV_HALF_DEG) -> np.ndarray:
    """True bila vektor d (mata -> titik) ada di dalam frustum pandangan."""
    xf = np.einsum("ij,ij->i", d, f)
    xr = np.einsum("ij,ij->i", d, r)
    xu = np.einsum("ij,ij->i", d, u)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (xf > 0) & (np.abs(xr / xf) <= math.tan(math.radians(hfov))) & (
            np.abs(xu / xf) <= math.tan(math.radians(vfov))
        )


def angular_error(pitch, yaw, eye, target):
    """Sudut antara crosshair dan titik target, dalam derajat (vektorisasi).

      d       = target - eye
      theta   = arccos(f . d / |d|)                       sudut total
      d_yaw   = wrap180(atan2(d_y, d_x) - yaw)            komponen horizontal
      d_pitch = -atan2(d_z, hypot(d_x, d_y)) - pitch      + = crosshair di atas target

    Mengembalikan (theta, d_yaw, d_pitch).
    """
    d = target - eye
    f, _, _ = forward_vectors(np.asarray(pitch, float), np.asarray(yaw, float))
    cos_t = np.einsum("ij,ij->i", f, d) / np.linalg.norm(d, axis=1)
    theta = np.degrees(np.arccos(np.clip(cos_t, -1, 1)))
    yaw_to = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    pitch_to = -np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
    d_yaw = (yaw_to - yaw + 180) % 360 - 180
    d_pitch = pitch_to - pitch
    return theta, d_yaw, d_pitch
