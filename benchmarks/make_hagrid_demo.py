"""Render the HandWave demo from real HaGRID photos.

HandWave itself looks at every photo. The gesture it finds then controls the small
music player drawn beside it, with HandWave's default actions.

Only a square around the hand is shown. A photo is skipped when a face detector finds a
face that touches this square. The detector can miss a face, so look at every picture of
the contact sheet (``--sheet``) before you publish the result.

The output is an adaptation of HaGRID images and carries the HaGRID licence, not this
repository's MIT licence. See docs/demo/NOTICE.md.

    python -m benchmarks.make_hagrid_demo --data-dir %LOCALAPPDATA%\\HandWave\\datasets\\hagrid-sample-30k-384p
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from handwave.actions.action_definition import MEDIA_ACTIONS
from handwave.config.gesture_config import DEFAULT_GESTURE_BINDINGS
from handwave.gestures.gesture_engine import GestureEngine

W, H, S = 800, 400, 2  # size, and how much larger it is drawn before shrinking
FPS = 12
BG, CARD, LINE, INK, MUTED, GREEN = "#eef5f1", "#ffffff", "#d3e0d9", "#14231c", "#5b6e65", "#15803d"
FONTS = Path(__file__).resolve().parents[1] / "handwave" / "assets" / "fonts"
# label in the data set, and what HandWave must see for the photo to be used
STORY = [("palm", "Open Palm"), ("like", "Thumbs Up"), ("like", "Thumbs Up"), ("peace", "Peace Sign"),
         ("rock", "Unknown"), ("dislike", "Thumbs Down"), ("palm", "Open Palm")]
SONGS = ["Paper Boats", "Second Window", "Low Tide"]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    files = sorted(FONTS.glob("*.ttf"))
    wanted = [f for f in files if ("SemiBold" in f.name or "Bold" in f.name) == bold]
    return ImageFont.truetype(str((wanted or files)[0]), size * S)


def square_around(box, width: int, height: int) -> tuple[int, int, int] | None:
    """A square with some space around the hand, or None when it does not fit in the photo."""
    x, y, w, h = box[0] * width, box[1] * height, box[2] * width, box[3] * height
    side = int(max(w, h) * 1.45)
    if side > min(width, height) or side < 70:
        return None
    left = int(min(max(0, x + w / 2 - side / 2), width - side))
    top = int(min(max(0, y + h / 2 - side / 2), height - side))
    return left, top, side


class Photos:
    """Finds photos that HandWave reads as the story needs, without a face near the hand."""

    def __init__(self, data_dir: Path, seed: int) -> None:
        self.paths = {p.stem: p for p in data_dir.rglob("*.jpg")}
        self.boxes = {}
        for file in data_dir.rglob("*.json"):
            for image_id, entry in json.loads(file.read_text(encoding="utf-8")).items():
                if file.stem in entry.get("labels", []):
                    self.boxes[(image_id, file.stem)] = entry["bboxes"][entry["labels"].index(file.stem)]
        self.order = sorted(key for key in self.boxes if key[0] in self.paths)
        random.Random(seed).shuffle(self.order)
        self.used: set[str] = set()
        detection = mp.solutions.face_detection.FaceDetection
        self.faces = [detection(model_selection=m, min_detection_confidence=0.3) for m in (0, 1)]

    def take(self, label: str, gesture: str, skip: set[str]):
        for image_id, found_label in self.order:
            if found_label != label or image_id in self.used | skip:
                continue
            photo = cv2.imread(str(self.paths[image_id]))
            height, width = photo.shape[:2]
            square = square_around(self.boxes[(image_id, label)], width, height)
            if square is None or self._face_touches(photo, square):
                continue
            left, top, side = square
            crop = cv2.resize(photo[top:top + side, left:left + side], (340 * S, 340 * S), interpolation=cv2.INTER_CUBIC)
            engine = GestureEngine(overlay_enabled=False, two_hand_probe=False)
            _, result = engine.process(crop.copy())
            engine.close()
            if result.landmarks is None or (result.name or "Unknown") != gesture:
                continue
            self.used.add(image_id)
            points = [(p.x, p.y) for p in result.landmarks.get_landmarks()]
            return image_id, Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), points
        raise SystemExit(f"No suitable photo for {label}")

    def _face_touches(self, photo: np.ndarray, square: tuple[int, int, int]) -> bool:
        height, width = photo.shape[:2]
        left, top, side = square
        rgb = cv2.cvtColor(photo, cv2.COLOR_BGR2RGB)
        found = False
        for detector in self.faces:
            for face in detector.process(rgb).detections or []:
                found = True
                b = face.location_data.relative_bounding_box
                x0, y0 = (b.xmin - b.width * .3) * width, (b.ymin - b.height * .5) * height
                x1, y1 = (b.xmin + b.width * 1.3) * width, (b.ymin + b.height * 1.3) * height
                if x0 < left + side and x1 > left and y0 < top + side and y1 > top:
                    return True
        return not found  # a photo of a person without a detected face is not trusted


def ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def draw_hand(draw: ImageDraw.ImageDraw, points, x0: int, y0: int, size: int, grow: float) -> None:
    """Bones grow from the wrist to the fingertips."""
    for a, b in mp.solutions.hands.HAND_CONNECTIONS:
        start = max(a % 4 if a else 0, 0) / 5
        part = ease((grow - start * .6) / .5)
        if part <= 0:
            continue
        ax, ay, bx, by = *points[a], *points[b]
        p = (x0 + ax * size, y0 + ay * size)
        q = (x0 + (ax + (bx - ax) * part) * size, y0 + (ay + (by - ay) * part) * size)
        draw.line((p, q), fill="#ffffff", width=5 * S)
        draw.line((p, q), fill=GREEN, width=3 * S)
    if grow >= 1:
        for x, y in points:
            x, y, r = x0 + x * size, y0 + y * size, 4 * S
            draw.ellipse((x - r, y - r, x + r, y + r), fill="#ffffff", outline=GREEN, width=2 * S)


def draw_player(draw: ImageDraw.ImageDraw, state: dict, heading: str, action: str, strong: float) -> None:
    x = 384 * S
    draw.text((x, 26 * S), "HandWave sees", font=font(13), fill=MUTED)
    draw.text((x, 44 * S), heading, font=font(28, True), fill=GREEN if action else INK)
    draw.text((x, 90 * S), action or "Nothing happens", font=font(16), fill=INK if strong > .5 else MUTED)
    box = (x, 138 * S, (W - 24) * S, (H - 30) * S)
    draw.rounded_rectangle(box, radius=14 * S, fill=CARD, outline=LINE, width=S)
    left, right = x + 22 * S, (W - 46) * S
    draw.text((left, 156 * S), SONGS[state["song"] % len(SONGS)], font=font(20, True), fill=INK)
    draw.text((left, 186 * S), "Now playing" if state["playing"] else "Paused", font=font(13), fill=MUTED)
    y = 226 * S
    draw.rounded_rectangle((left, y, right, y + 6 * S), radius=3 * S, fill=LINE)
    draw.rounded_rectangle((left, y, left + 6 * S + (right - left - 6 * S) * state["position"], y + 6 * S), radius=3 * S, fill=GREEN)
    cx, cy, r = (left + right) / 2, 278 * S, 24 * S
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)
    if state["playing"]:
        for side in (-1, 1):
            draw.rounded_rectangle((cx + side * 6 * S - 3 * S, cy - 9 * S, cx + side * 6 * S + 3 * S, cy + 9 * S), radius=S, fill="#ffffff")
    else:
        draw.polygon(((cx - 6 * S, cy - 10 * S), (cx - 6 * S, cy + 10 * S), (cx + 11 * S, cy)), fill="#ffffff")
    for side in (-1, 1):
        ax = cx + side * 62 * S
        draw.polygon(((ax - side * 7 * S, cy - 8 * S), (ax - side * 7 * S, cy + 8 * S), (ax + side * 5 * S, cy)), fill=INK)
        draw.rectangle(sorted_box(ax + side * 6 * S, cy - 8 * S, ax + side * 9 * S, cy + 8 * S), fill=INK)
    draw.text((left, 322 * S), "Volume", font=font(13), fill=MUTED)
    vx, y = left + 66 * S, 330 * S
    draw.rounded_rectangle((vx, y, right, y + 6 * S), radius=3 * S, fill=LINE)
    knob = vx + (right - vx) * state["volume"]
    draw.rounded_rectangle((vx, y, knob, y + 6 * S), radius=3 * S, fill=GREEN)
    draw.ellipse((knob - 7 * S, y - 4 * S, knob + 7 * S, y + 10 * S), fill="#ffffff", outline=GREEN, width=2 * S)


def sorted_box(x0, y0, x1, y1):
    return min(x0, x1), y0, max(x0, x1), y1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("docs/demo"))
    parser.add_argument("--seconds", type=float, default=2.0, help="time for each photo")
    parser.add_argument("--seed", type=int, default=4)
    parser.add_argument("--skip", nargs="*", default=[], help="ids of photos that you do not want")
    parser.add_argument("--sheet", type=Path, help="save all chosen crops in one picture, to check them")
    args = parser.parse_args()

    photos = Photos(args.data_dir, args.seed)
    chosen = [(gesture, *photos.take(label, gesture, set(args.skip))) for label, gesture in STORY]
    if args.sheet:
        sheet = Image.new("RGB", (340 * 4, 340 * 2), "white")
        for i, (_, image_id, crop, _) in enumerate(chosen):
            sheet.paste(crop.resize((340, 340)), (340 * (i % 4), 340 * (i // 4)))
            print(i, image_id)
        sheet.save(args.sheet)

    state = {"playing": False, "volume": .35, "song": 0, "position": .12}
    frames: list[Image.Image] = []
    count = round(args.seconds * FPS)
    size = 340 * S
    for index, (gesture, _, crop, points) in enumerate(chosen):
        name = DEFAULT_GESTURE_BINDINGS.get(gesture, "none")
        action = MEDIA_ACTIONS.get(name, "") if isinstance(name, str) and name != "none" else ""
        before = chosen[index - 1][2]
        start, target = dict(state), dict(state)
        if action == "Play / Pause":
            target["playing"] = not state["playing"]
        elif action == "Next Track":
            target.update(song=state["song"] + 1, position=0.0)
        elif action in ("Volume Up", "Volume Down"):
            target["volume"] += .2 if action == "Volume Up" else -.3
        for f in range(count):
            t = f / FPS
            acted = t >= .95
            if acted:
                state.update(playing=target["playing"], song=target["song"],
                             volume=start["volume"] + (target["volume"] - start["volume"]) * ease((t - .95) / .4))
                if target["song"] != start["song"] and f == round(.95 * FPS + .49):
                    state["position"] = 0.0
            if state["playing"]:
                state["position"] = min(1.0, state["position"] + .03 / FPS)
            canvas = Image.new("RGB", (W * S, H * S), BG)
            picture = Image.blend(before, crop, ease(t / .25))
            mask = Image.new("L", (size, size), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=18 * S, fill=255)
            canvas.paste(picture, (22 * S, 30 * S), mask)
            draw = ImageDraw.Draw(canvas)
            draw_hand(draw, points, 22 * S, 30 * S, size, (t - .25) / .5)
            seen = t >= .75
            heading = ("Not a gesture" if gesture == "Unknown" else gesture) if seen else "..."
            draw_player(draw, state, heading, action if acted else "" if seen and not action else " ", 1.0 if acted else 0.0)
            frames.append(canvas.resize((W, H), Image.LANCZOS))

    args.out.mkdir(parents=True, exist_ok=True)
    frames[0].save(args.out / "handwave-demo.webp", save_all=True, append_images=frames[1:], duration=round(1000 / FPS),
                   loop=0, quality=72, method=4)
    writer = cv2.VideoWriter(str(args.out / "handwave-demo.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for frame in frames:
        writer.write(cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR))
    writer.release()
    print(f"{len(frames)} frames -> {args.out / 'handwave-demo.webp'}")


if __name__ == "__main__":
    main()
