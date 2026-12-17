"""Camera and colour settings for the existing transparent character artwork."""
from functools import lru_cache
from math import ceil
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

# BG02 looks down from the stair, with a railing in the foreground. The hall's
# eye-level view is used for conversations instead of placing actors on it.
CONVERSATION_VIEWS = {'BG02': 'BG01'}
NIGHT_VIEWS = {'BG04', 'BG05', 'BG49'}
EVENING_VIEWS = {'BG01', 'BG02', 'BG15', 'BG16', 'BG18', 'BG47', 'BG57', 'BG69', 'BG70', 'BG82', 'BG90', 'BG92'}
COOL_DAY_VIEWS = {'BG13', 'BG14', 'BG19', 'BG21', 'BG30', 'BG84', 'BG87'}
# Coordinates are in stage heights. Mark a clear patch of floor in each
# camera and set the projected height of the original 1536-pixel sprite.
class FloorMark(NamedTuple):
    x: float
    y: float
    projection: float


FLOOR_MARKS = {
    'BG01': FloorMark(-.028, .838, .718),
    'BG13': FloorMark(-.030, .831, .697),
    'BG14': FloorMark(-.028, .835, .697),
    'BG15': FloorMark(-.018, .823, .685),
    'BG16': FloorMark(.022, .823, .685),
    'BG18': FloorMark(.018, .823, .685),
    'BG19': FloorMark(-.014, .829, .693),
    'BG30': FloorMark(-.012, .829, .693),
    'BG35': FloorMark(.034, .815, .656),
    'BG36': FloorMark(.037, .823, .669),
    'BG43': FloorMark(-.026, .823, .681),
}
STANDING_HEIGHT = {'Илья': 1., 'Аркадий': 1.02, 'Вера': .965, 'Никита': .985, 'Софья': .955, 'Тамара': .94}
GROUND_PAD = 62
SOURCE_HEIGHT = 1536

# Each direction is viewed from the current camera. The three gains start at
# the lit edge of the figure and then grade toward the fill on its other side.
WINDOW_LEFT = ((1.057, 1.054, 1.080), (.915, .941, .956))
EVENING_LEFT = ((1.105, 1.047, .990), (.872, .933, 1.018))
EVENING_RIGHT = ((.906, .946, .987), (1.085, 1.04, .985))
NIGHT_LEFT = ((1.003, 1.078, 1.16), (.813, .881, .987))
ROOM_LIGHT = {
    'wl': WINDOW_LEFT,
    'wr': WINDOW_LEFT[::-1],
    'el': EVENING_LEFT,
    'er': EVENING_RIGHT,
    'nl': NIGHT_LEFT,
    'nr': NIGHT_LEFT[::-1],
    'hl': ((1.115, 1.057, .989), (.851, .925, 1.028)),
    'cd': ((1.023, 1.025, 1.035), (.961, .968, .980)),
    'ce': ((1.055, 1.025, .983), (.974, .994, 1.027)),
    'door': ((.91, .986, 1.105), (1.097, 1.021, .906)),
}
ROOM_LIGHT_KEYS = {
    **dict.fromkeys(('BG01', 'BG02', 'BG05'), 'hl'),
    **dict.fromkeys(('BG15', 'BG16', 'BG57', 'BG69', 'BG70', 'BG82', 'BG92'), 'el'),
    'BG24': 'door',
    **dict.fromkeys(('BG18', 'BG47'), 'er'),
    **dict.fromkeys(('BG04',), 'nl'),
    'BG49': 'nr',
    **dict.fromkeys(('BG13', 'BG14', 'BG43', 'BG84', 'BG87', 'BG88'), 'wr'),
    **dict.fromkeys(('BG42','BG66','BG19', 'BG21', 'BG30', 'BG31', 'BG35', 'BG36', 'BG46', 'BG58', 'BG60',
                     'BG68', 'BG74', 'BG75', 'BG76', 'BG78', 'BG79', 'BG80', 'BG81', 'BG83',
                     'BG85', 'BG86', 'BG91'), 'wl'),
    'BG89': 'cd',
    'BG90': 'ce',
}
SEATED_POSES = {'I04', 'A04', 'V04', 'N04', 'S04'}

# Each seat uses the furniture already painted into its room. These views are
# at least 10:16, so the renderer's cover crop leaves their vertical scale intact.
TABLE_CAMERAS = {
    **dict.fromkeys(('BG74', 'BG75', 'BG78', 'BG79', 'BG80'), 'BG81'),
    **dict.fromkeys(('BG69', 'BG70'), 'BG82'),
    **dict.fromkeys(('BG31', 'BG35'), 'BG83'),
    'BG87': 'BG84',
    **dict.fromkeys(('BG58', 'BG60', 'BG66', 'BG68'), 'BG85'),
    'BG76': 'BG86',
}
TABLE_EDGE = {'BG83': .710, 'BG84': .602, 'BG85': .817}
SINGLE_CHAIR_POSES = {'BG83': 'I04', 'BG84': 'I04', 'BG85': 'A04'}
DINING_COUNTERSHOTS = {'BG81': 'BG89', 'BG82': 'BG90'}
DINING_HEAD_SHOTS = {'BG81': 'BG91', 'BG82': 'BG92'}
DINING_VIEWS = {'BG81', 'BG82', 'BG86', 'BG89', 'BG90', 'BG91', 'BG92'}
DINING_FOCUS = {'BG81': .44, 'BG82': .44, 'BG86': .44, 'BG91': .5, 'BG92': .5}
DINING_EVENING = {'BG69', 'BG70', 'BG82', 'BG90', 'BG92'}
DINING_DAY = (DINING_VIEWS | {'BG74', 'BG75', 'BG76', 'BG78', 'BG79', 'BG80'}) - DINING_EVENING
TABLE_VIEWS = DINING_VIEWS | TABLE_EDGE.keys()


class TableSeat(NamedTuple):
    x: float       # Horizontal offset from the center of the window, in stage heights
    rim_y: float   # Height of the far edge of the table at this seat
    zoom: float
    slope: float = 0.0


# Ilya and Vera sit on the window side, Arkady at the far end. Nikita and
# Sofya are across from them on the sideboard side. Light and props change
# between scenes, but each person keeps this chair and its projection.
DINING_SEATS = {
    'I04': TableSeat(-.160, .836, .98),
    'V04': TableSeat(.160, .836, .99),
    'A04': TableSeat(0., .842, 1.06),
    'N04': TableSeat(-.151, .766, .99),
    'S04': TableSeat(.149, .766, .99),
}
SIDEBOARD_POSES = {'N04', 'S04'}
PRIVATE_DINING_POSES = {'I04', 'V04'}
SEATED_ROWS = {'I04': 879, 'A04': 878, 'V04': 855, 'N04': 846, 'S04': 842}
LOW_TABLE = 'BG85'
LOW_TABLE_EXTRA_ROWS = 220
FULL_SOURCE_WIDTH = 1024

# Shared per character, so an emotion change cannot change the colour grade.
SATURATION = {'Илья': .82, 'Аркадий': .90, 'Вера': .81, 'Никита': 1., 'Софья': .84, 'Тамара': .82}


def lighting_for(bg):
    if bg == 'BG24':
        return 'cool_day'
    if bg in DINING_EVENING:
        return 'dining_evening'
    if bg in DINING_DAY:
        return 'dining_day'
    if bg in NIGHT_VIEWS:
        return 'night'
    if bg in EVENING_VIEWS:
        return 'evening'
    if bg in COOL_DAY_VIEWS:
        return 'cool_day'
    return 'day'


def framing_for(asset, bg):
    if asset['pose'] in SEATED_POSES:
        return 'seated'
    if asset['crop'] == 'full' and bg in FLOOR_MARKS:
        return 'full'
    return 'close'


def seated_camera(pose, bg):
    if pose not in SEATED_POSES:
        return None
    camera = TABLE_CAMERAS.get(bg)
    if bg == 'BG80' and pose == 'I04':
        return None  # Ilya addresses the group from the end of the table.
    if camera in SINGLE_CHAIR_POSES and pose != SINGLE_CHAIR_POSES[camera]:
        return None
    if camera == 'BG86' and pose not in PRIVATE_DINING_POSES:
        return None
    if pose == 'A04':
        return DINING_HEAD_SHOTS.get(camera, camera)
    if pose in SIDEBOARD_POSES:
        return DINING_COUNTERSHOTS.get(camera, camera)
    return camera


def dialogue_camera(pose, bg):
    return seated_camera(pose, bg) or bg


def table_seat(pose, camera):
    if camera in DINING_VIEWS:
        return DINING_SEATS[pose]
    return TableSeat(0, TABLE_EDGE[camera], 1.13)


def seated_crop_bottom(row, slope):
    return ceil(row + abs(slope) * FULL_SOURCE_WIDTH / 2)


def seated_image(full_source, top, row, slope, mirrored=False):
    with Image.open(full_source) as image:
        assert image.width == FULL_SOURCE_WIDTH, full_source
        portrait = image.convert('RGBA').crop((0, top, image.width, seated_crop_bottom(row, slope)))
    if mirrored:
        portrait = portrait.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if slope:
        # The table is farther away on one side in the oblique dining view.
        # The mask follows the plane of the wood, leaving the approved figure
        # intact above that edge.
        width, height = portrait.size
        center = row - top - 1
        half_rise = slope * width / 2
        mask = Image.new('L', (width, height))
        ImageDraw.Draw(mask).polygon(
            [(0, 0), (width - 1, 0), (width - 1, center + half_rise), (0, center - half_rise)],
            fill=255,
        )
        portrait.putalpha(ImageChops.multiply(portrait.getchannel('A'), mask))
    return portrait


@lru_cache(maxsize=None)
def silhouette_floor(source):
    with Image.open(source) as original:
        return opaque_shape(original).getbbox()[3]


def opaque_shape(portrait):
    return portrait.getchannel('A').point(lambda value: 255 if value >= 128 else 0)


def shoe_profiles(alpha, floor):
    """Trace each shoe from below, keeping its own position on the floor."""
    strip_top = max(0, floor - round(alpha.height * .10))
    strip = alpha.crop((0, strip_top, alpha.width, floor))
    left, _, right, _ = strip.getbbox()
    center = (left + right) // 2
    search = (right - left) // 7
    pixels = strip.load()
    split = min(range(center - search, center + search + 1),
                key=lambda x: (sum(bool(pixels[x, y]) for y in range(strip.height)),
                               abs(x - center)))
    for start, stop in ((left, split), (split, right)):
        profile = {}
        for x in range(start, stop):
            for y in range(strip.height - 1, -1, -1):
                if pixels[x, y]:
                    profile[x] = strip_top + y
                    break
        if not profile:
            continue
        deepest = max(profile.values())
        # Exclude the vertical edges of the leg and the upper part of the shoe.
        depth = (stop - start) * .32 + 12
        yield [(x, y) for x, y in profile.items() if y >= deepest - depth]


def shoe_support(profile):
    """Bridge the arch between heel and toe along the projected floor."""
    hull = []
    for x, y in profile:
        while len(hull) >= 2:
            u, v = hull[-2]
            a, b = hull[-1]
            if (a - u) * (y - v) < (b - v) * (x - u):
                break
            hull.pop()
        hull.append((x, y))
    return hull


def ground_full_portrait(portrait, light):
    """Add narrow contact at the sole and a short diffuse shadow on the floor."""
    alpha = opaque_shape(portrait)
    width, height = portrait.size
    floor = alpha.getbbox()[3]
    canvas = (width, height + GROUND_PAD)
    contact = Image.new('L', canvas)
    ambient = Image.new('L', canvas)
    draw_contact = ImageDraw.Draw(contact)
    draw_ambient = ImageDraw.Draw(ambient)
    direction = -1 if light in {'wr', 'er', 'nr'} else 1
    for profile in shoe_profiles(alpha, floor):
        support = shoe_support(profile)
        if len(support) < 2:
            continue
        draw_ambient.line([(x + direction * 8, y + 8) for x, y in support], fill=106, width=32)
        segment = 0
        start, stop = support[0][0], support[-1][0]
        for x, y in profile:
            while x > support[segment + 1][0]:
                segment += 1
            a, b = support[segment]
            u, v = support[segment + 1]
            projected = b + (v - b) * (x - a) / (u - a)
            proximity = max(0., 1 - (projected - y) / 15)
            edge = min(1., (x - start + 1) / 9, (stop - x + 1) / 9)
            # The dark seam starts inside the antialiased outsole. The arch
            # retains its gap above the soft shadow on the floor.
            opacity = round(216 * proximity * edge)
            draw_contact.line((x, y - 3, x, y + 9), fill=opacity)
    shadow = ImageChops.screen(ambient.filter(ImageFilter.GaussianBlur(12)),
                              contact.filter(ImageFilter.GaussianBlur(2.8)))
    layer = Image.new('RGBA', canvas, (20, 18, 18))
    layer.putalpha(shadow)
    layer.alpha_composite(portrait)
    return layer


@lru_cache(maxsize=32)
def light_mix(size):
    # Amplify the side light across the central part of the source canvas;
    # the transparent margin is wider than the actor's shoulders.
    width, height = size
    row = Image.new('L', (width, 1))
    row.putdata([round(255 * min(1, max(0, (x/width - .20)/.60))) for x in range(width)])
    return row.resize((width, height))


@lru_cache(maxsize=32)
def lower_fill(size):
    width, height = size
    column = Image.new('L', (1, height))
    column.putdata([round(190 * (y/height)**1.7) for y in range(height)])
    return column.resize((width, height))


def vera_seated_palette(image):
    """Match the new V04 angle to the approved chestnut hair and burgundy."""
    red, green, blue = image.convert('RGB').split()
    # Hair and skin have a warm red-green separation. Keep their ramps
    # continuous where highlights run from the hairline into the forehead.
    warmth = ImageChops.subtract(green, blue).point(lambda value: min(255, value*28))
    shadow = red.point(lambda value: max(0, min(255, (145-value)*5)))
    hair = ImageChops.multiply(warmth, shadow)
    brow = Image.new('L', image.size)
    ImageDraw.Draw(brow).rectangle((0, 0, image.width, 294), fill=255)
    hair = ImageChops.multiply(hair, brow.filter(ImageFilter.GaussianBlur(12)))
    skin = ImageChops.multiply(warmth, red.point(lambda value: max(0, min(255, (value-115)*8))))
    burgundy = ImageChops.subtract(blue, green).point(lambda value: min(255, value*60))
    burgundy = ImageChops.multiply(burgundy, ImageChops.subtract(red, green).point(
        lambda value: max(0, min(255, (value-18)*12))))

    def adjusted(channel, mask, change):
        return Image.composite(channel.point(lambda value: max(0, min(255, value+change))), channel, mask)

    red = adjusted(adjusted(red, hair, 8), skin, 2)
    green = adjusted(adjusted(adjusted(green, hair, 5), skin, -1), burgundy, 1)
    blue = adjusted(adjusted(adjusted(blue, hair, 2), skin, -4), burgundy, -4)
    return Image.merge('RGB', (red, green, blue))


def grade_character(source, destination, character, lighting, seating=None, grounded=False, room_light=None, reverse=False):
    """Grade the original cutout and crop seated portraits at the table edge."""
    keep_nikita = character == 'Никита' and lighting == 'day'
    if keep_nikita and seating is None and not grounded and room_light is None and not reverse:
        destination.write_bytes(source.read_bytes())
        return
    if seating:
        image = seated_image(*seating)
    else:
        with Image.open(source) as original:
            image = original.convert('RGBA')
    if reverse:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    revised_vera = source.name == 'vera.png' and source.parent.name == 'december_art'
    rgb = vera_seated_palette(image) if revised_vera else image.convert('RGB')
    saturation = SATURATION[character] * (.89 if lighting == 'threshold' else 1.)
    rgb = ImageEnhance.Color(rgb).enhance(saturation)
    # A fixed pivot keeps the operation independent of the pose's silhouette.
    exposure, contrast, tint = {
            'day': (.93, .935, (.998, 1., 1.002)),
            'cool_day': (.905, .93, (.985, 1., 1.013)),
            'evening': (.87, .93, (1.015, 1., .980)),
            'gallery_evening': (.81, .93, (1.015, 1., .985)),
            'dining_day': (.91, .935, (1.011, 1., .980)),
            'dining_evening': (.83, .93, (1.026, 1.006, .961)),
            'night': (.66, .92, (.950, .987, 1.037)),
            'threshold': (.724, .92, (.989, .985, 1.005)),
    }[lighting] if not keep_nikita else (.98, 1., (1., 1., 1.))
    left, right = ROOM_LIGHT.get(room_light, ((1., 1., 1.), (1., 1., 1.)))
    strength = .55 if keep_nikita else (.82 if lighting=='night' else .58)
    # The gallery/study's ceiling light and the hall's windows reach the
    # upper body more strongly than the lower part of a standing figure.
    channels = []
    for channel, tint_gain, left_gain, right_gain in zip(rgb.split(), tint, left, right):
        def curve(gain):
            factor = tint_gain * exposure * (1 + (gain - 1) * strength)
            return [round(max(0, min(255, ((value - 128) * contrast + 128) * factor))) for value in range(256)]

        lit = Image.composite(channel.point(curve(right_gain)), channel.point(curve(left_gain)), light_mix(image.size))
        if grounded:
            lit = Image.composite(lit.point([round(value * .87) for value in range(256)]), lit, lower_fill(image.size))
        channels.append(lit)
    image = Image.merge('RGBA', (*channels, image.getchannel('A')))
    if grounded:
        image = ground_full_portrait(image, room_light)
    image.save(destination)
