"""Verify the hall model and export the plan and pinhole floor marks."""

import json
from math import radians, tan
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
MODEL = json.loads((ROOT / "hall_model.json").read_text(encoding="utf-8-sig"))


def subtract(a, b):
    return tuple(first - second for first, second in zip(a, b))


def dot(a, b):
    return sum(first * second for first, second in zip(a, b))


def unit(vector):
    length = dot(vector, vector) ** 0.5
    return tuple(value / length for value in vector)


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def project(camera, point):
    forward = unit(subtract(camera["target"], camera["eye"]))
    right = unit(cross(forward, (0, 1, 0)))
    up = cross(right, forward)
    relative = subtract(point, camera["eye"])
    depth = dot(relative, forward)
    if depth <= 0:
        return None
    vertical_scale = 2 * tan(radians(camera["verticalFov"]) / 2)
    x = 0.5 + dot(relative, right) / (depth * vertical_scale * camera["aspect"])
    y = 0.5 - dot(relative, up) / (depth * vertical_scale)
    return {"x": round(x, 4), "y": round(y, 4), "depth": round(depth, 4)}


def rectangles_overlap(first, second):
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def write_projections():
    room, stair = MODEL["room"], MODEL["stair"]
    objects = MODEL["objects"]
    blockers = [objects[key]["plan"] for key in ("console", "bench", "chest", "chestBags")]
    blockers += [stair[key]["plan"] for key in ("lower", "landing", "upper", "upperLanding")]
    for rectangle in blockers:
        assert 0 <= rectangle[0] < rectangle[2] <= room["width"]
        assert 0 <= rectangle[1] < rectangle[3] <= room["depth"]
    for index, first in enumerate(blockers[:4]):
        assert not any(rectangles_overlap(first, second) for second in blockers[:4][index + 1:])
    assert stair["lower"]["plan"][1] == stair["landing"]["plan"][3]
    assert stair["landing"]["plan"][2] == stair["upper"]["plan"][0]
    gallery = MODEL["portals"]["gallery"]
    assert all(abs(local_x - 0.72 - hall_z) < 0.001 for local_x, hall_z in zip((3.525, 4.475), gallery["z"]))
    console = objects["console"]["plan"]
    runner = objects["runner"]["plan"]
    assert abs(console[2] - console[0] - 1.4) < 0.001
    assert abs(console[3] - console[1] - 0.55) < 0.001
    assert abs(room["depth"] - console[3] - 0.12) < 0.001
    assert console[0] < runner[0] < runner[2] < console[2]
    assert console[1] < runner[1] < runner[3] < console[3]
    for key in ("consoleBox", "consoleBooks", "consoleVase", "consoleCatalogue", "consolePhone"):
        part = objects[key]["plan"]
        assert console[0] <= part[0] < part[2] <= console[2]
        assert console[1] <= part[1] < part[3] <= console[3]
    data = {}
    for key, positions in MODEL["positions"].items():
        camera = MODEL["cameras"][key]
        data[key] = {"ids": camera["ids"], "aspect": camera["aspect"], "actors": {}}
        for name, location in positions.items():
            x, y, z = location
            assert 0.15 < x < room["width"] - 0.15 and 0.15 < z < room["depth"] - 0.15 and y == 0
            floor_space = (x - 0.14, z - 0.14, x + 0.14, z + 0.14)
            assert not any(rectangles_overlap(floor_space, blocker) for blocker in blockers), (key, name)
            height = MODEL["height"][name]
            head = project(camera, (x, height, z))
            feet = project(camera, location)
            assert head and feet, (key, name)
            data[key]["actors"][name] = {
                "world": location,
                "height": height,
                "head": head,
                "feet": feet,
                "stageHeightX": round((feet["x"] - 0.5) * camera["aspect"], 4),
                "projectedHeight": round(feet["y"] - head["y"], 4),
                "fullyFramed": all(0.08 <= point["x"] <= 0.92 and 0.06 <= point["y"] <= 0.92 for point in (head, feet)),
            }
    (ROOT / "hall_projections.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def draw_plan():
    regular = lambda size: ImageFont.truetype("arial.ttf", size)
    bold = lambda size: ImageFont.truetype("arialbd.ttf", size)
    image = Image.new("RGB", (1480, 1050), "#f4f2ee")
    draw = ImageDraw.Draw(image)
    dx, dz, scale = 216, 152, 165
    ink, wall, floor = "#292e31", "#4b4d4b", "#e7e4dc"

    def point(x, z):
        return dx + scale * x, dz + scale * z

    def rectangle(plan, fill, outline):
        x1, z1, x2, z2 = plan
        draw.rectangle((*point(x1, z1), *point(x2, z2)), fill=fill, outline=outline, width=3)

    def line(positions, color, width=3):
        draw.line([point(x, z) for x, z in positions], fill=color, width=width)

    def caption(x, z, value, size=23, color=ink):
        draw.text(point(x, z), value, fill=color, font=regular(size), anchor="mm")

    def arrow(start, end, color, width=4):
        line((start, end), color, width)
        vector = unit(subtract(end, start))
        left = (end[0] - 0.14 * vector[0] - 0.055 * vector[1], end[1] - 0.14 * vector[1] + 0.055 * vector[0])
        right = (end[0] - 0.14 * vector[0] + 0.055 * vector[1], end[1] - 0.14 * vector[1] - 0.055 * vector[0])
        draw.polygon([point(*end), point(*left), point(*right)], fill=color)

    draw.text((64, 46), "Холл · план и направления камер", font=bold(39), fill=ink)
    draw.text((65, 98), "6,40 × 4,30 м   ·   север сверху   ·   геометрия для сверки иллюстраций", font=regular(24), fill="#526264")
    room, stair = MODEL["room"], MODEL["stair"]
    rectangle((0, 0, room["width"], room["depth"]), floor, wall)
    for key in ("lower", "landing", "upper", "upperLanding"):
        rectangle(stair[key]["plan"], "#b3a08d" if "anding" in key else "#c5b6a4", "#745740")
    for index in range(stair["lower"]["treads"]):
        x1, z1, x2, _ = stair["lower"]["plan"]
        z = z1 + index * stair["lower"]["tread"]
        line(((x1, z), (x2, z)), "#745740", 2)
    for index in range(stair["upper"]["treads"]):
        x1, z1, _, z2 = stair["upper"]["plan"]
        x = x1 + index * stair["upper"]["tread"]
        line(((x, z1), (x, z2)), "#745740", 2)
    arrow((1.05, 1.56), (1.05, 0.45), "#793d26", 6)
    arrow((1.10, 0.45), (5.70, 0.45), "#793d26", 6)
    caption(1.05, 0.22, "Поворот", 20)
    caption(4.14, 0.21, "Верхний пролёт", 20)
    caption(0.91, 1.87, "Нижний пролёт", 20)
    entry, gallery = MODEL["portals"]["entry"], MODEL["portals"]["gallery"]
    line(((0, entry["z"][0]), (0, entry["z"][1])), "#638694", 8)
    line(((0, entry["leaf"]["z"][0]), (0, entry["leaf"]["z"][1])), "#533e30", 11)
    caption(-0.49, 2.77, "Вход", 24)
    line(((6.4, gallery["z"][0]), (6.4, gallery["z"][1])), floor, 7)
    line(((gallery["hinge"][0], gallery["hinge"][2]), (gallery["openLeafEnd"][0], gallery["openLeafEnd"][2])), "#533e30", 8)
    caption(7.0, 3.19, "Галерея", 24)
    for key, label in (("console", "Столик"), ("bench", "Банкетка"), ("chest", "Сундук"), ("chestBags", "Тюки"), ("entryMat", "")):
        plan = MODEL["objects"][key]["plan"]
        rectangle(plan, "#e1c4a4", "#8a5939")
        if label:
            caption((plan[0] + plan[2]) / 2, (plan[1] + plan[3]) / 2, label, 21 if key != "chestBags" else 14)
    line(((1.86, 4.31), (3.48, 4.31)), "#8a5939", 6)
    caption(2.67, 4.50, "Вешалка над банкеткой", 21)
    color = "#236476"
    labels = {"entry": "01", "console": "03", "gallery": "04/95/203", "furnitureWide": "225", "furnitureOblique": "226", "stair": "227/228"}
    for key, camera in MODEL["cameras"].items():
        if key == "stairDay":
            continue
        x, _, z = camera["eye"]
        tx, _, tz = camera["target"]
        vx, vz = unit((tx - x, tz - z))
        length = 0.35 if key == "gallery" else 0.57
        arrow((x, z), (x + length * vx, z + length * vz), color)
        dx_label, dz_label = {
            "gallery": (0.12, -0.15),
            "console": (0.08, 0.44),
            "furnitureOblique": (-0.22, -0.16),
        }.get(key, (0.18, 0.16))
        adjusted_x, adjusted_z = x + dx_label, z + dz_label
        caption(adjusted_x, adjusted_z, labels[key], 18, color)
    draw.text((63, 946), "Слева и справа на плане показаны западный вход и восточный порог галереи.", font=regular(23), fill=ink)
    draw.text((63, 984), "Цветные стрелки показывают оси камер, коричневые — направление подъёма.", font=regular(23), fill=ink)
    image.save(ROOT / "hall_plan.png")


if __name__ == "__main__":
    write_projections()
    draw_plan()
