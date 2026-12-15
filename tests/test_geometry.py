import numpy as np
import pytest

from road_to_donk.geometry import angular_error, forward_vectors, in_frustum


def test_angular_error_known_angles():
    eye = np.zeros((4, 3))
    pitch = np.zeros(4)
    yaw = np.zeros(4)  # menatap +X
    tgt = np.array([[100, 0, 0], [100, 100, 0], [100, 0, 100], [0, -100, 0]], float)
    theta, d_yaw, d_pitch = angular_error(pitch, yaw, eye, tgt)
    assert theta == pytest.approx([0, 45, 45, 90])
    assert d_yaw == pytest.approx([0, 45, 0, -90])
    # target di atas crosshair -> crosshair di bawah target -> d_pitch negatif
    assert d_pitch == pytest.approx([0, 0, -45, 0])


def test_angular_error_wraps_yaw():
    eye = np.zeros((1, 3))
    theta, d_yaw, _ = angular_error(np.zeros(1), np.array([179.0]), eye, np.array([[-100.0, -1.75, 0]]))
    assert abs(d_yaw[0]) < 3  # -179 vs 179 adalah 2 derajat, bukan 358
    assert theta[0] < 3


def test_pitch_positive_looks_down():
    f, _, _ = forward_vectors(np.array([30.0]), np.array([0.0]))
    assert f[0, 2] < 0


@pytest.mark.parametrize(
    "d, inside",
    [
        ((100, 0, 0), True),
        ((100, 99, 0), True),  # 44.7 deg horizontal
        ((100, 101, 0), False),  # 45.3 deg, di luar 4:3
        ((-100, 0, 0), False),  # di belakang
        ((100, 0, 74), True),  # tan 0.74 < 0.75 vertikal
        ((100, 0, 76), False),
    ],
)
def test_in_frustum_4_3(d, inside):
    f, r, u = forward_vectors(np.zeros(1), np.zeros(1))
    assert bool(in_frustum(np.array([d], float), f, r, u)[0]) is inside
