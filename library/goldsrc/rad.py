import numpy as np

from ...logger import SourceLogMan
from ..utils.math_utilities import parse_hammer_vector

logger = SourceLogMan().get_logger('GoldSrc::Rad')

ANGLE_UP = -1
ANGLE_DOWN = -2


def parse_rad(rad_file):
    light_info = {}
    for line in rad_file.readlines():
        line = line.decode('utf-8', 'replace').split('//')[0]
        if not line.strip():
            continue
        mat_name, *light_data = line.split()
        try:
            light_info[mat_name.upper()] = list(convert_light_value([float(c) for c in light_data[:4]]))
        except ValueError:
            logger.warn(f'Ignoring bad texture light {line.strip()!r}')
    return light_info


def convert_light_value(light_data):
    """Convert "R G B [brightness]" or a single grey value to an RGB colour (0..1) and Blender watts.

    HLRAD scales the colour by brightness / 255, so leaving the brightness out is the same as giving 255.
    """
    if len(light_data) == 4:
        r, g, b, radius = light_data
    elif len(light_data) == 3:
        r, g, b = light_data
        radius = 255
    elif len(light_data) == 1:
        r = g = b = light_data[0]
        radius = 255
    else:
        raise ValueError(f'Expected 1, 3 or 4 light values, got {len(light_data)}')
    l1 = max((r, g, b)) / 255
    l1 *= radius
    l1 = (l1 ** 2) / 10

    return r / 255, g / 255, b / 255, l1 / 100


def get_light_direction(entity: dict[str, str], target_origin=None) -> np.ndarray:
    """Unit vector a light_spot or light_environment shines along, as the HLRAD compiler works it out."""
    if target_origin is not None:
        direction = np.asarray(target_origin) - parse_hammer_vector(entity.get('origin', '0 0 0'))
        length = np.linalg.norm(direction)
        if length > 0:
            return direction / length
    angles = parse_hammer_vector(entity.get('angles', '0 0 0'))
    # "angle" is the yaw and "pitch" the pitch; both fall back to "angles" when they are missing or 0.
    yaw = float(entity.get('angle') or 0)
    if yaw == ANGLE_UP:
        return np.array((0.0, 0.0, 1.0))
    if yaw == ANGLE_DOWN:
        return np.array((0.0, 0.0, -1.0))
    yaw = np.deg2rad(yaw or angles[1])
    pitch = np.deg2rad(float(entity.get('pitch') or 0) or angles[0])
    return np.array((np.cos(yaw) * np.cos(pitch), np.sin(yaw) * np.cos(pitch), np.sin(pitch)))


def get_light_cones(entity: dict[str, str]) -> tuple[float, float]:
    """Half angles in degrees of a spot light's fully lit core and of its outer edge."""
    inner = float(entity.get('_cone') or 0) or 10.0
    outer = float(entity.get('_cone2') or 0) or inner
    return inner, max(inner, outer)
