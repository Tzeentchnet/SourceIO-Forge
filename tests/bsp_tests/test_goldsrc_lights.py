"""GoldSrc lights, checked against CreateDirectLights and ReadLightFile of Valve's public qrad sources."""
import io

import numpy as np
import pytest

from SourceIO.library.goldsrc.rad import convert_light_value, get_light_cones, get_light_direction, parse_rad

HALF = 0.5 ** 0.5


def test_colour_order():
    assert convert_light_value([255, 128, 0, 255])[:3] == pytest.approx((1, 128 / 255, 0))
    assert convert_light_value([255, 128, 0])[:3] == pytest.approx((1, 128 / 255, 0))
    assert convert_light_value([51])[:3] == pytest.approx((0.2, 0.2, 0.2))
    with pytest.raises(ValueError):
        convert_light_value([1, 2])


def test_missing_brightness_means_255():
    assert convert_light_value([255, 128, 0]) == pytest.approx(convert_light_value([255, 128, 0, 255]))
    assert convert_light_value([200]) == pytest.approx(convert_light_value([200, 200, 200, 255]))


def test_rad_file():
    data = (b"// comment\r\n\r\n~light1 255 128 0 1000\r\n+0~grey\t51\r\nbad 1 2\r\nworse red green blue\r\n"
            b"plain 0 0 255 // note\r\ncaf\xe9 1 1 1\r\n")
    lights = parse_rad(io.BytesIO(data))
    assert {name: tuple(light[:3]) for name, light in lights.items()} == {
        '~LIGHT1': (1, 128 / 255, 0), '+0~GREY': (0.2, 0.2, 0.2), 'PLAIN': (0, 0, 1),
        'CAF\ufffd': (1 / 255, 1 / 255, 1 / 255)}


@pytest.mark.parametrize('entity, expected', [
    ({}, (1, 0, 0)),
    ({'pitch': '-90'}, (0, 0, -1)),
    ({'pitch': '-45', 'angles': '0 90 0'}, (0, HALF, -HALF)),
    ({'angles': '-45 180 0'}, (-HALF, 0, -HALF)),
    # A specific pitch or angle wins over angles, unless it is 0.
    ({'pitch': '-90', 'angles': '45 30 0'}, (0, 0, -1)),
    ({'angle': '90', 'angles': '0 180 0'}, (0, 1, 0)),
    ({'angle': '0', 'pitch': '0', 'angles': '-45 180 0'}, (-HALF, 0, -HALF)),
    ({'angle': '-1'}, (0, 0, 1)),
    ({'angle': '-2'}, (0, 0, -1)),
])
def test_direction(entity, expected):
    np.testing.assert_allclose(get_light_direction(entity), expected, atol=1e-6)


def test_direction_to_a_target():
    entity = {'origin': '10 0 0', 'pitch': '-90'}
    np.testing.assert_allclose(get_light_direction(entity, (10, 5, 0)), (0, 1, 0), atol=1e-6)
    np.testing.assert_allclose(get_light_direction(entity, (10, 0, 0)), (0, 0, -1), atol=1e-6)


@pytest.mark.parametrize('entity, expected', [
    ({}, (10, 10)), ({'_cone': '30'}, (30, 30)), ({'_cone': '30', '_cone2': '45'}, (30, 45)),
    ({'_cone': '30', '_cone2': '5'}, (30, 30)), ({'_cone': '0', '_cone2': '0'}, (10, 10)),
])
def test_cones(entity, expected):
    assert get_light_cones(entity) == expected
