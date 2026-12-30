"""Conform the two last in-engine shots to Moloch before cutting either movie.

Only the original, hash-pinned capture uses this blocking. No recolouring of
the rest of the film, the game camera, team presets or Army Painter assets.
"""

import itertools
import struct
import subprocess
import tempfile

import numpy as np

START = 4328
END = 4542
WIDTH, HEIGHT = 1920, 1080
RATE = 30
FF = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "4"]

# Screen-space skeletal landmarks in the 400 x 225 blocking pass.
# Frame, sternum x/y, scale, left elbow + two wrist joints, right equivalents.
# Independent takes so limb tracking never interpolates across the cut.
WALK = (
    (4328, 224, 105, 0.43, 203, 104, 200, 94, 196, 93, 237, 103, 238, 97, 240, 94),
    (4335, 220, 105, 0.43, 201, 105, 198, 98, 195, 94, 234, 103, 234, 98, 234, 94),
    (4343, 217, 101, 0.44, 199, 101, 194, 94, 189, 86, 232, 99, 231, 96, 230, 92),
    (4349, 215, 100, 0.46, 198, 99, 192, 90, 184, 85, 231, 97, 229, 93, 229, 91),
    (4358, 212, 106, 0.49, 193, 108, 190, 99, 184, 92, 230, 105, 229, 98, 230, 94),
    (4365, 210, 110, 0.51, 191, 110, 188, 100, 182, 95, 229, 110, 229, 101, 230, 93),
    (4373, 207, 109, 0.55, 185, 108, 182, 97, 173, 91, 229, 109, 228, 99, 234, 88),
    (4379, 207, 108, 0.56, 180, 110, 179, 93, 172, 87, 233, 108, 234, 96, 239, 86),
    (4383, 206, 113, 0.58, 179, 111, 179, 97, 171, 88, 235, 114, 236, 99, 244, 92),
    (4390, 206, 117, 0.61, 177, 116, 178, 100, 171, 87, 236, 118, 235, 104, 243, 92),
    (4411, 206, 118, 0.62, 177, 118, 177, 100, 171, 85, 236, 119, 235, 103, 243, 87),
)
ROAR = (
    (4412, 206, 139, 1, 166, 138, 133, 134, 112, 143, 258, 135, 291, 132, 314, 144),
    (4425, 206, 139, 1, 166, 138, 132, 134, 110, 143, 258, 135, 292, 132, 318, 144),
    (4428, 206, 138, 1, 165, 138, 130, 130, 108, 133, 258, 135, 292, 132, 318, 143),
    (4429, 206, 138, 1, 165, 137, 129, 124, 107, 120, 258, 134, 292, 132, 318, 141),
    (4430, 206, 138, 1, 162, 130, 134, 103, 109, 94, 257, 134, 291, 131, 318, 133),
    (4431, 205, 137, 1, 161, 125, 141, 88, 124, 77, 257, 133, 290, 120, 314, 121),
    (4432, 205, 136, 1, 158, 121, 150, 84, 137, 67, 257, 131, 289, 115, 312, 115),
    (4434, 204, 135, 1, 157, 117, 155, 83, 145, 67, 256, 130, 283, 106, 300, 101),
    (4436, 204, 134, 1, 153, 114, 159, 80, 150, 67, 256, 124, 272, 95, 284, 89),
    (4440, 203, 132, 1, 152, 112, 159, 79, 151, 66, 253, 119, 247, 95, 259, 80),
    (4448, 203, 131, 1, 152, 112, 159, 79, 151, 66, 254, 119, 247, 95, 258, 80),
    (4456, 202, 132, 1, 155, 114, 158, 79, 150, 65, 254, 120, 249, 95, 257, 77),
    (4466, 202, 134, 1, 156, 117, 158, 80, 150, 66, 254, 122, 250, 93, 256, 77),
    (4468, 202, 133, 1, 155, 114, 158, 79, 150, 65, 254, 120, 250, 92, 256, 76),
    (4469, 202, 126, 1, 155, 111, 157, 72, 148, 58, 254, 116, 253, 84, 260, 69),
    (4470, 202, 115, 1, 154, 100, 155, 63, 146, 49, 258, 109, 256, 72, 264, 59),
    (4471, 202, 108, 1, 153, 90, 154, 54, 143, 44, 260, 100, 260, 63, 269, 51),
    (4473, 202, 92, 1, 152, 76, 151, 43, 142, 30, 265, 87, 265, 48, 273, 32),
    (4476, 202, 79, 1, 149, 62, 151, 34, 142, 21, 267, 74, 268, 42, 276, 24),
    (4480, 202, 70, 1, 148, 51, 142, 30, 128, 20, 268, 65, 269, 35, 279, 20),
    (4487, 202, 69, 1, 150, 51, 135, 24, 115, 15, 267, 65, 282, 35, 302, 20),
    (4488, 202, 75, 1, 150, 60, 127, 33, 109, 25, 267, 69, 289, 45, 314, 36),
    (4489, 202, 102, 1, 151, 89, 121, 59, 96, 51, 267, 101, 302, 75, 325, 69),
    (4490, 202, 127, 1, 153, 115, 114, 94, 85, 97, 265, 122, 305, 103, 331, 107),
    (4491, 202, 143, 1, 153, 139, 114, 130, 84, 135, 265, 143, 305, 134, 333, 141),
    (4492, 202, 150, 1, 153, 144, 114, 137, 84, 145, 265, 146, 305, 137, 333, 148),
    (4504, 202, 150, 1, 153, 144, 114, 137, 84, 145, 265, 146, 305, 137, 333, 148),
)


def box(a, r):
    """Mean over a (2r+1) square, independent of radius in runtime."""
    a = np.pad(a, ((r + 1, r), (r + 1, r)))
    a = a.cumsum(axis=0, dtype=np.float64).cumsum(axis=1)
    d = 2 * r + 1
    return ((a[d:, d:] - a[:-d, d:] - a[d:, :-d] + a[:-d, :-d]) / (d * d)).astype("f")


def sat(v):
    return np.clip(v, 0, 1)


def pose(n):
    keys = WALK if n < ROAR[0][0] else ROAR
    for a, b in itertools.pairwise(keys):
        if a[0] <= n <= b[0]:
            return [x + (y - x) * (n - a[0]) / (b[0] - a[0]) for x, y in zip(a[1:], b[1:])]
    raise ValueError(n)


def matte(n, w, h):
    cx, cy, s, *arms = pose(n)
    unit = w / 400
    skin = np.zeros((h, w), "f")

    def segment(x0, y0, r0, x1, y1, r1):
        radius = max(r0, r1) + 2
        l = max(int((min(x0, x1) - radius) * unit), 0)
        t = max(int((min(y0, y1) - radius) * unit), 0)
        area = skin[t : int((max(y0, y1) + radius) * unit), l : int((max(x0, x1) + radius) * unit)]
        u = (np.arange(area.shape[1], dtype="f") + l + 0.5) / unit - x0
        v = (np.arange(area.shape[0], dtype="f")[:, None] + t + 0.5) / unit - y0
        dx = x1 - x0
        dy = y1 - y0
        k = sat((u * dx + v * dy) / max(0.001, dx * dx + dy * dy))
        dist = np.hypot(u - dx * k, v - dy * k)
        width = (r0 + (r1 - r0) * k) * s
        np.maximum(area, sat((1.23 - dist / width) * 2.1), out=area)

    segment(cx, cy - 8 * s, 31, cx, cy + 26 * s, 15)
    segment(cx, cy + 22 * s, 12, cx - 2 * s, cy + (41 if cy > 98 else 51) * s, 6)
    for sign, offset in [(-1, 0), (1, 6)]:
        ex, ey, mx, my, wx, wy = arms[offset : offset + 6]
        sy = min(ey - 8 * s, cy - 14 * s)
        if n >= 4412 and sign > 0:
            sy -= 3.5
            ey -= 1.5
        if n >= 4491:
            if sign > 0:
                segment(cx + 47, cy - 24, 8, cx + 53, cy - 17, 7)
            segment(cx + sign * 40, cy - 24, 8, cx + sign * 45, cy - 16, 8)
            sy -= 9
        elif 4412 <= n <= 4433:
            segment(cx + sign * 32, cy - 22, 7, cx + sign * 38, cy - 13, 7)
        elif 4470 <= n <= 4489 and sign > 0:
            sy -= 4
            ey -= 2
        segment(cx + sign * 29 * s, sy, 8, cx + sign * 35 * s, sy - 1 * s, 7.5)
        segment(cx + sign * 35 * s, sy, 6.6, ex, ey, 5.2)
        segment(ex, ey, 6.2, mx, my, 6)
        segment(mx, my, 7.8, wx, wy, 6)
    return skin


def grade(a, n):
    if n >= 4504:
        return a
    scale = min(1.0, (4504 - n) / 15)
    # Restrict processing to the action. The scythes span the frame
    # only in the close-up. The final fade is part of the old plate.
    roi = np.s_[288:884, 600:1370] if n < 4412 else np.s_[:, :]
    skin = matte(n, WIDTH, HEIGHT)[roi]
    r, g, b = a[roi].transpose(2, 0, 1).astype("f") / scale
    # Black chitin keeps the reflected light of the old purple plates.
    shell = sat((b - g - 2) * 0.24) * sat((r - g + 11) * 0.19) * sat((185 - g) * 0.04)
    flesh = (
        skin
        * sat((g - b + 6) * 0.18)
        * sat((47 - g + b) * 0.13)
        * sat((r - g + 5) * 0.24)
        * sat((54 - r + g) * 0.11)
        * sat((211 - g) * 0.037)
    )
    # Protect the smooth smoke between elbow and thorax and the flat sky.
    ys, xs = np.where(skin > 0)
    active = np.s_[max(0, ys.min() - 18) : ys.max() + 19, max(0, xs.min() - 18) : xs.max() + 19]
    light = g[active]
    core = skin[active]
    grain = box(light * light, 5) - box(light, 5) ** 2
    interior = box(light < 29, 15)
    support = sat((grain - 8) / 42) * sat((interior - 0.004) * 30) + sat((interior - 0.23) * 6)
    support = sat(support + sat((grain - 4) / 28) * sat((core - 0.64) * 4))
    support = sat(box(support, 5) * 2.3 - 0.72 + sat((core - 0.76) * 5) * 1.75)
    flesh[active] *= support
    v = 0.30 * r + 0.57 * g + 0.13 * b
    z = v * 0.86
    out = []
    for base, d, c in [
        (r, 0.97, np.minimum(198, v * 1.07 + np.minimum(v * 0.55, 17))),
        (g, 1, v * 0.23),
        (b, 1.04, v * 0.215),
    ]:
        k = base + shell * (d * z - base)
        out.append(k + flesh * (c - k))
    result = a.copy()
    result[roi] = np.rint(np.stack(out, 2) * scale).clip(0, 255).astype("uint8")
    return result


def _tail(source, stream):
    decode = [
        *FF,
        "-ss",
        f"{START / RATE:.6f}",
        "-i",
        str(source),
        "-an",
        "-vf",
        "scale=in_color_matrix=bt709:out_range=full,format=rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    encode = [
        *FF,
        "-f",
        "rawvideo",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(RATE),
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libvpx-vp9",
        "-crf",
        "16",
        "-b:v",
        "0",
        "-cpu-used",
        "4",
        "-threads",
        "6",
        "-tile-columns",
        "2",
        "-row-mt",
        "1",
        "-g",
        "60",
        "-lag-in-frames",
        "0",
        "-auto-alt-ref",
        "0",
        "-f",
        "ivf",
        "pipe:1",
    ]
    with (
        subprocess.Popen(decode, stdout=subprocess.PIPE) as src,
        subprocess.Popen(encode, stdin=subprocess.PIPE, stdout=stream) as dst,
    ):
        for i in range(START, END):
            raw = src.stdout.read(WIDTH * HEIGHT * 3)
            if len(raw) != WIDTH * HEIGHT * 3:
                raise ValueError(f"Short capture at frame {i}")
            rgb = np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3)
            dst.stdin.write(grade(rgb, i).tobytes())
        dst.stdin.close()
        if src.stdout.read(1) or src.wait() or dst.wait():
            raise ValueError("Unexpected shot length or failed VP9 encode")
    stream.seek(0)


def _packets(src, dst, start, stop):
    header = struct.unpack("<4sHH4sHHIIII", src.read(32))
    if header[:6] != (b"DKIF", 0, 32, b"VP90", WIDTH, HEIGHT):
        raise ValueError("Expected 1080p VP9")
    for n in range(start, stop):
        size, pts = struct.unpack("<IQ", src.read(12))
        if abs(pts * header[7] / header[6] - (n - start) / RATE) > 0.01:
            raise ValueError(f"Unexpected timecode at frame {n}")
        packet = src.read(size)
        if len(packet) != size or (n == start and packet[0] & 4):
            raise ValueError(f"Bad VP9 packet or missing keyframe at {n}")
        dst.write(struct.pack("<IQ", size, n))
        dst.write(packet)
    if src.read(1):
        raise ValueError("Overlong movie segment")


def intro(source, target, scratch):
    """Reuse the original VP9 packets up to the cut, and every Opus packet.

    A single temporary compressed shot lives in the managed build session.
    The VP9 segments meet on a keyframe and share a single 30 Hz clock.
    """
    prefix = [
        *FF,
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-c:v",
        "copy",
        "-frames:v",
        str(START),
        "-f",
        "ivf",
        "pipe:1",
    ]
    mux = [
        *FF,
        "-n",
        "-f",
        "ivf",
        "-i",
        "pipe:0",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c",
        "copy",
        "-map_metadata",
        "-1",
        "-fflags",
        "+bitexact",
        str(target),
    ]
    with tempfile.TemporaryFile(dir=scratch) as tail:
        _tail(source, tail)
        with (
            subprocess.Popen(prefix, stdout=subprocess.PIPE) as src,
            subprocess.Popen(mux, stdin=subprocess.PIPE) as dst,
        ):
            dst.stdin.write(
                struct.pack("<4sHH4sHHIIII", b"DKIF", 0, 32, b"VP90", WIDTH, HEIGHT, RATE, 1, END, 0)
            )
            _packets(src.stdout, dst.stdin, 0, START)
            _packets(tail, dst.stdin, START, END)
            dst.stdin.close()
            if src.wait() or dst.wait():
                raise ValueError("Could not assemble the campaign movie")


# Content tests on decoded deliverables. Sample a tracked area inside the ribs
# so red flames in the background cannot pass for red skin.
def _samples(path, first, count):
    raw = subprocess.check_output(
        [
            *FF,
            "-ss",
            f"{first / RATE:.6f}",
            "-i",
            str(path),
            "-an",
            "-frames:v",
            str(count),
            "-vf",
            "scale=400:226:flags=area,format=rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    return np.frombuffer(raw, np.uint8).reshape((count, 226, 400, 3))


def _palette(label, n, frame):
    x, y, s, *_ = pose(n)
    x, y = round(x), round(y)
    r, g, b = frame.astype(np.int16).transpose(2, 0, 1)
    red = (r > 55) & (r > g * 1.9) & (r > b * 1.75)
    violet = (r > g + 9) & (b > g + 8) & (b > 23)
    chest = red[y - int(22 * s) : y + int(23 * s), x - int(24 * s) : x + int(24 * s)]
    plate = violet[max(0, y - int(95 * s)) : y + int(65 * s), x - int(88 * s) : x + int(88 * s)]
    if chest.mean() < 0.065 or plate.mean() > 0.012:
        raise ValueError(
            f"{label} wrong Hive Tyrant at source frame {n}: "
            f"red {chest.mean():.3f}, violet {plate.mean():.3f}"
        )
    return chest.mean(), plate.mean()


def check(movies, cuts):
    original = movies / "k5_intro.webm"
    # Bitstream hashes of the pinned master's untouched prefix and audio.
    for stream, limit, expected in [
        (
            "v:0",
            ["-frames:v", str(START)],
            "453e28063458f6fa19c550c7d892ea3140a82c777b826c83be1d8a845dc7a5f0",
        ),
        ("a:0", [], "764a56a6da079f09cff0a8935817617568076c119517964d3a5da5e611d0a3f4"),
    ]:
        got = subprocess.check_output(
            [*FF, "-i", str(original), "-map", "0:" + stream, "-c", "copy", *limit, "-f", "hash", "-"]
        )
        if got.decode().strip() != "SHA256=" + expected:
            raise ValueError(f"Unrelated change to intro stream {stream}")
    offset = sum(b - a for a, b in cuts[:-1]) + START - cuts[-1][0]
    count = cuts[-1][1] - START
    if offset != 282 or count != 144:
        raise ValueError("Check the two timed shots against the new cut")
    intro_frames = _samples(original, START, 4504 - START)
    ending = _samples(movies / "k5_standard.webm", offset, count)
    for i, frame in enumerate(intro_frames):
        n = START + i
        # The last 10 fade frames are too dark for a colour assertion.
        if n < 4494:
            _palette("intro", n, frame)
        if i < count:
            _palette("epilogue", n, ending[i])
            if np.abs(frame.astype(np.int16) - ending[i]).mean() > 5:
                raise ValueError(f"Mismatched shots at {n} / {offset + i}")
    print("MOLOCH PASS | 166 intro and 144 epilogue frames, original prefix and Opus")
