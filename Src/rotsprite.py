import ctypes
import ctypes.util
import os
import platform
import struct
import sys
from math import cos, floor, fmod, hypot, isfinite, pi, sin
from pathlib import Path

from PIL import Image

QUALITY_ROTSPRITE = "RotSprite"
QUALITY_NEAREST = "Nearest"

NEUTRAL = 0
SCALE2X_PASSES = 3
SCALE2X_FACTOR = 1 << SCALE2X_PASSES


def _to_flat(image):
    data = image.tobytes()
    flat = []
    append = flat.append
    for i in range(0, len(data), 4):
        append((data[i] << 24) | (data[i + 1] << 16) | (data[i + 2] << 8) | data[i + 3])
    return flat, image.width, image.height


def _to_image(flat, w, h):
    buf = bytearray(len(flat) * 4)
    for i, px in enumerate(flat):
        buf[i * 4] = (px >> 24) & 255
        buf[i * 4 + 1] = (px >> 16) & 255
        buf[i * 4 + 2] = (px >> 8) & 255
        buf[i * 4 + 3] = px & 255
    return Image.frombytes("RGBA", (w, h), bytes(buf))


def _scale2x_pass(flat, w, h):
    ow = w * 2
    out = [NEUTRAL] * (ow * h * 2)
    for y in range(h):
        y_up = y - 1 if y > 0 else 0
        y_down = y + 1 if y < h - 1 else y
        row_up = y_up * w
        row = y * w
        row_down = y_down * w
        out_row = y * 2 * ow
        out_row2 = out_row + ow
        for x in range(w):
            x_left = x - 1 if x > 0 else 0
            x_right = x + 1 if x < w - 1 else x
            p = flat[row + x]
            up = flat[row_up + x]
            down = flat[row_down + x]
            left = flat[row + x_left]
            right = flat[row + x_right]

            if left == up and left != down and up != right:
                tl = up
            else:
                tl = p
            if up == right and up != left and right != down:
                tr = right
            else:
                tr = p
            if down == left and down != right and left != up:
                bl = left
            else:
                bl = p
            if right == down and right != up and down != left:
                br = down
            else:
                br = p

            out[out_row + x * 2] = tl
            out[out_row + x * 2 + 1] = tr
            out[out_row2 + x * 2] = bl
            out[out_row2 + x * 2 + 1] = br
    return out, ow, h * 2


def _f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def _load_trig():
    # Aseprite's std::cos(float) calls the platform cosf, not (float)cos(double).
    # They differ by a last ULP for some f32 angles, so use the same entry point.
    if platform.system() == "Windows":
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        names = (
            os.path.join(system_root, "System32", "ucrtbase.dll"),
            "ucrtbase.dll",
            "ucrtbase",
        )
    elif platform.system() == "Darwin":
        names = ("libSystem.B.dylib", "/usr/lib/libSystem.B.dylib")
    else:
        names = (
            ctypes.util.find_library("m"),
            "libm.so.6",
            "libm.so",
            "libc.so.6",
            "libc.so",
        )
    for name in names:
        if not name:
            continue
        try:
            lib = ctypes.CDLL(name)
            lib.cosf.argtypes = [ctypes.c_float]
            lib.cosf.restype = ctypes.c_float
            lib.sinf.argtypes = [ctypes.c_float]
            lib.sinf.restype = ctypes.c_float
            return lib
        except (OSError, AttributeError):
            continue
    return None


_TRIG_LIB = _load_trig()


def _cosf(value):
    if _TRIG_LIB is not None:
        return _TRIG_LIB.cosf(value)
    return cos(value)


def _sinf(value):
    if _TRIG_LIB is not None:
        return _TRIG_LIB.sinf(value)
    return sin(value)


def _round5(value):
    scaled = _f32(value * 100000.0)
    scaled = floor(scaled + 0.5) if scaled >= 0 else -floor(-scaled + 0.5)
    return _f32(scaled / 100000.0)


def _rotation_geometry(w, h, angle):
    # Aseprite stores the angle and every corner as float32 (`gfx::PointF`)
    # and rounds cos/sin to five decimals in Transformation::rotatePoint.
    rad = _f32((pi * angle) / 180.0)
    cos_t = _round5(_f32(_cosf(rad)))
    sin_t = _round5(_f32(_sinf(rad)))
    cx = _f32(w / 2.0)
    cy = _f32(h / 2.0)
    rotated = []
    for x, y in ((0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h))):
        dx = _f32(_f32(x) - cx)
        dy = _f32(_f32(y) - cy)
        rx = _f32(_f32(cx + _f32(dx * cos_t)) - _f32(dy * sin_t))
        ry = _f32(_f32(cy + _f32(dx * sin_t)) + _f32(dy * cos_t))
        rotated.append((rx, ry))
    min_x = min(p[0] for p in rotated)
    max_x = max(p[0] for p in rotated)
    min_y = min(p[1] for p in rotated)
    max_y = max(p[1] for p in rotated)
    left = floor(min_x)
    top = floor(min_y)
    out_w = int(_f32(_f32(max_x + 1.0) - min_x))
    out_h = int(_f32(_f32(max_y + 1.0) - min_y))
    left_f = _f32(left)
    top_f = _f32(top)
    corners = [
        (int(_f32(x - left_f)), int(_f32(y - top_f))) for x, y in rotated
    ]
    return out_w, out_h, corners


def _ftofix(value):
    if value > 32767.0:
        return 0x7FFFFFFF
    if value < -32767.0:
        return -0x7FFFFFFF
    return int(value * 65536.0 + (-0.5 if value < 0 else 0.5))


def _fixmul(a, b):
    return _ftofix((a / 65536.0) * (b / 65536.0))


def _fixdiv(a, b):
    if b == 0:
        return -0x7FFFFFFF if a < 0 else 0x7FFFFFFF
    return _ftofix((a / 65536.0) / (b / 65536.0))


def _out_of_range(fixed_value, size):
    return ((fixed_value >> 16) & 0xFFFFFFFF) >= size


def _scanline_bounds(l_bmp, r_bmp, l_spr_x, l_spr_y, spr_dx, spr_dy, sw, sh):
    if _out_of_range(l_spr_x, sw):
        if (l_spr_x < 0 and spr_dx <= 0) or (l_spr_x > 0 and spr_dx >= 0):
            return None
        while True:
            l_spr_x += spr_dx
            l_bmp += 65536
            if l_bmp > r_bmp:
                return None
            if not _out_of_range(l_spr_x, sw):
                break
    right = l_spr_x + ((r_bmp - l_bmp) >> 16) * spr_dx
    if _out_of_range(right, sw):
        if (right < 0 and spr_dx <= 0) or (right > 0 and spr_dx >= 0):
            while True:
                r_bmp -= 65536
                right -= spr_dx
                if l_bmp > r_bmp:
                    return None
                if not _out_of_range(right, sw):
                    break
        else:
            return None
    if _out_of_range(l_spr_y, sh):
        if (l_spr_y < 0 and spr_dy <= 0) or (l_spr_y > 0 and spr_dy >= 0):
            return None
        while True:
            l_spr_y += spr_dy
            l_bmp += 65536
            if l_bmp > r_bmp:
                return None
            if not _out_of_range(l_spr_y, sh):
                break
    right = l_spr_y + ((r_bmp - l_bmp) >> 16) * spr_dy
    if _out_of_range(right, sh):
        if (right < 0 and spr_dy <= 0) or (right > 0 and spr_dy >= 0):
            while True:
                r_bmp -= 65536
                right -= spr_dy
                if l_bmp > r_bmp:
                    return None
                if not _out_of_range(right, sh):
                    break
        else:
            return None
    return l_bmp, r_bmp, l_spr_x, l_spr_y


def _parallelogram(flat, sw, sh, dw, dh, corners):
    out = [NEUTRAL] * (dw * dh)
    if dw <= 0 or dh <= 0:
        return out

    xs = [x << 16 for x, _y in corners]
    ys = [y << 16 for _x, y in corners]

    top = 0
    for i in (1, 2, 3):
        if ys[i] < ys[top]:
            top = i
    if _fixmul(xs[(top + 1) & 3] - xs[top], ys[(top - 1) & 3] - ys[top]) > _fixmul(
        xs[(top - 1) & 3] - xs[top], ys[(top + 1) & 3] - ys[top]
    ):
        right_index = 1
    else:
        right_index = -1

    corner_bmp_x = [0] * 4
    corner_bmp_y = [0] * 4
    corner_spr_x = [0] * 4
    corner_spr_y = [0] * 4
    index = top
    for i in range(4):
        corner_bmp_x[i] = xs[index]
        corner_bmp_y[i] = ys[index]
        corner_spr_y[i] = 0 if index < 2 else (sh << 16) - 1
        corner_spr_x[i] = 0 if index in (0, 3) else (sw << 16) - 1
        index = (index + right_index) & 3

    top_x, top_y = corner_bmp_x[0], corner_bmp_y[0]
    right_x, right_y = corner_bmp_x[1], corner_bmp_y[1]
    bottom_x, bottom_y = corner_bmp_x[2], corner_bmp_y[2]
    left_x, left_y = corner_bmp_x[3], corner_bmp_y[3]

    clip_left = 0
    clip_right = (dw << 16) - 1
    if left_x > clip_right and top_x > clip_right and bottom_x > clip_right:
        return out
    if right_x < clip_left and top_x < clip_left and bottom_x < clip_left:
        return out

    clip_bottom = (bottom_y + 0x8000) >> 16
    clip_bottom = min(clip_bottom, dh)
    bmp_y = (top_y + 0x8000) >> 16
    bmp_y = max(bmp_y, 0)
    if bmp_y >= clip_bottom:
        return out

    extra = (bmp_y << 16) + 0x8000 - top_y
    l_bmp_dx = _fixdiv(left_x - top_x, left_y - top_y)
    l_bmp_x = top_x + _fixmul(extra, l_bmp_dx)
    l_spr_dx = _fixdiv(corner_spr_x[3] - corner_spr_x[0], left_y - top_y)
    l_spr_x = corner_spr_x[0] + _fixmul(extra, l_spr_dx)
    l_spr_dy = _fixdiv(corner_spr_y[3] - corner_spr_y[0], left_y - top_y)
    l_spr_y = corner_spr_y[0] + _fixmul(extra, l_spr_dy)

    l_bottom = (left_y + 0x8000) >> 16
    l_bottom = min(l_bottom, clip_bottom)

    r_bmp_dx = _fixdiv(right_x - top_x, right_y - top_y)
    r_bmp_x = top_x + _fixmul(extra, r_bmp_dx)
    r_bottom = (right_y + 0x8000) >> 16

    spr_dx_den = (xs[1] - xs[0]) * float(ys[3] - ys[0]) - (xs[3] - xs[0]) * float(
        ys[1] - ys[0]
    )
    spr_dy_den = (xs[3] - xs[0]) * float(ys[1] - ys[0]) - (xs[1] - xs[0]) * float(
        ys[3] - ys[0]
    )
    if spr_dx_den == 0.0 or spr_dy_den == 0.0:
        return out
    spr_dx = int(
        (ys[3] - ys[0])
        * 65536.0
        * (65536.0 * sw)
        / spr_dx_den
    )
    spr_dy = int(
        (ys[1] - ys[0])
        * 65536.0
        * (65536.0 * sh)
        / spr_dy_den
    )

    while True:
        if bmp_y >= l_bottom:
            if bmp_y >= clip_bottom:
                break
            extra = (bmp_y << 16) + 0x8000 - left_y
            l_bmp_dx = _fixdiv(bottom_x - left_x, bottom_y - left_y)
            l_bmp_x = left_x + _fixmul(extra, l_bmp_dx)
            l_spr_dx = _fixdiv(corner_spr_x[2] - corner_spr_x[3], bottom_y - left_y)
            l_spr_x = corner_spr_x[3] + _fixmul(extra, l_spr_dx)
            l_spr_dy = _fixdiv(corner_spr_y[2] - corner_spr_y[3], bottom_y - left_y)
            l_spr_y = corner_spr_y[3] + _fixmul(extra, l_spr_dy)
            l_bottom = (bottom_y + 0x8000) >> 16
            l_bottom = min(l_bottom, clip_bottom)

        if bmp_y >= r_bottom:
            extra = (bmp_y << 16) + 0x8000 - right_y
            r_bmp_dx = _fixdiv(bottom_x - right_x, bottom_y - right_y)
            r_bmp_x = right_x + _fixmul(extra, r_bmp_dx)
            r_bottom = clip_bottom

        l_bmp_round = (l_bmp_x + 0x8000) & ~0xFFFF
        l_bmp_round = max(l_bmp_round, clip_left)
        l_spr_x_round = l_spr_x + _fixmul(l_bmp_round + 0x7FFF - l_bmp_x, spr_dx)
        l_spr_y_round = l_spr_y + _fixmul(l_bmp_round + 0x7FFF - l_bmp_x, spr_dy)

        r_bmp_round = (r_bmp_x - 0x8000) & ~0xFFFF
        r_bmp_round = min(r_bmp_round, clip_right)

        if l_bmp_round <= r_bmp_round:
            bounds = _scanline_bounds(
                l_bmp_round,
                r_bmp_round,
                l_spr_x_round,
                l_spr_y_round,
                spr_dx,
                spr_dy,
                sw,
                sh,
            )
            if bounds is not None:
                l_bmp_round, r_bmp_round, l_spr_x_round, l_spr_y_round = bounds
                x0 = l_bmp_round >> 16
                x1 = r_bmp_round >> 16
                u = l_spr_x_round
                v = l_spr_y_round
                row = bmp_y * dw
                for x in range(x0, x1 + 1):
                    su = u >> 16
                    sv = v >> 16
                    if 0 <= su < sw and 0 <= sv < sh:
                        out[row + x] = flat[sv * sw + su]
                    u += spr_dx
                    v += spr_dy

        bmp_y += 1
        l_bmp_x += l_bmp_dx
        l_spr_x += l_spr_dx
        l_spr_y += l_spr_dy
        r_bmp_x += r_bmp_dx

    return out


def _scale_axis(src_n, dst_n):
    if dst_n <= 1 or src_n <= 1:
        return [0] * max(dst_n, 0)
    step = _fixdiv((src_n - 1) << 16, (dst_n - 1) << 16)
    return [((i * step) >> 16) + (((i * step) & 0x8000) >> 15) for i in range(dst_n)]


def _scale_point(flat, sw, sh, dw, dh):
    out = [NEUTRAL] * (dw * dh)
    xs = _scale_axis(sw, dw)
    ys = _scale_axis(sh, dh)
    for y in range(dh):
        sy = ys[y]
        if sy >= sh:
            continue
        src_row = sy * sw
        dst_row = y * dw
        for x in range(dw):
            sx = xs[x]
            if sx < sw:
                out[dst_row + x] = flat[src_row + sx]
    return out


def _rotate_upscaled(flat, w, h, factor, out_w, out_h, corners):
    xs = [x for x, _y in corners]
    ys = [y for _x, y in corners]
    xmin = min(xs)
    xmax = max(xs)
    ymin = min(ys)
    ymax = max(ys)
    rot_w = xmax - xmin
    rot_h = ymax - ymin
    dst_w = min(rot_w, out_w - xmin)
    dst_h = min(rot_h, out_h - ymin)
    out = [NEUTRAL] * (out_w * out_h)
    if rot_w > 0 and rot_h > 0 and dst_w > 0 and dst_h > 0:
        scaled = [((x - xmin) * factor, (y - ymin) * factor) for x, y in corners]
        rotated = _parallelogram(
            flat, w, h, rot_w * factor, rot_h * factor, scaled
        )
        content = _scale_point(
            rotated,
            rot_w * factor,
            rot_h * factor,
            dst_w,
            dst_h,
        )
        for y in range(dst_h):
            dst = (ymin + y) * out_w + xmin
            src = y * dst_w
            out[dst : dst + dst_w] = content[src : src + dst_w]
    return out


def _rotate_nearest(flat, w, h, out_w, out_h, corners):
    return _to_image(_parallelogram(flat, w, h, out_w, out_h, corners), out_w, out_h)


def _rotate_rotsprite(flat, w, h, out_w, out_h, corners):
    for _ in range(SCALE2X_PASSES):
        flat, w, h = _scale2x_pass(flat, w, h)
    return _to_image(
        _rotate_upscaled(flat, w, h, SCALE2X_FACTOR, out_w, out_h, corners),
        out_w,
        out_h,
    )


def _wrap_angle(angle):
    angle %= 360.0
    return angle - 360.0 if angle > 180.0 else angle


def _near_right_angle(angle):
    remainder = fmod(abs(angle), 90.0)
    return remainder < 0.01 or abs(remainder - 90.0) < 0.01


def _rotate_generic(image, angle, quality):
    flat, w, h = _to_flat(image)
    out_w, out_h, corners = _rotation_geometry(w, h, angle)
    if out_w <= 0 or out_h <= 0:
        return Image.new("RGBA", (max(out_w, 1), max(out_h, 1)), (0, 0, 0, 0))

    if quality == QUALITY_NEAREST:
        return _rotate_nearest(flat, w, h, out_w, out_h, corners)
    try:
        return _rotate_rotsprite(flat, w, h, out_w, out_h, corners)
    except MemoryError:
        return _rotate_nearest(flat, w, h, out_w, out_h, corners)


def _rotate_pure_python(image, angle, quality, force_rotsprite=False):
    image = image.convert("RGBA")
    if not isfinite(angle):
        raise ValueError("rotation angle must be a finite number")
    angle = _wrap_angle(angle)
    if not force_rotsprite and _near_right_angle(angle):
        quality = QUALITY_NEAREST
    return _rotate_generic(image, angle, quality)


_NATIVE_LIB = None
_NATIVE_RESOLVED = False


def _library_candidates():
    here = Path(__file__).resolve().parent
    if platform.system() == "Windows":
        names = ["msfr_rotsprite.dll"]
    elif platform.system() == "Darwin":
        names = ["libmsfr_rotsprite.dylib"]
    else:
        names = ["libmsfr_rotsprite.so"]
    for name in names:
        yield here / name
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            yield Path(meipass) / name
        release = here.parent / "rust" / "rotsprite-rs" / "target" / "release" / name
        yield release


def _load_native():
    global _NATIVE_LIB, _NATIVE_RESOLVED
    if _NATIVE_RESOLVED:
        return _NATIVE_LIB
    _NATIVE_RESOLVED = True
    if os.environ.get("MSFR_ROTSPRITE_PURE") == "1":
        return None
    for candidate in _library_candidates():
        if candidate.exists():
            try:
                lib = ctypes.CDLL(str(candidate))
                lib.msfr_rotate.argtypes = [
                    ctypes.c_char_p,
                    ctypes.c_size_t,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_double,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_ubyte),
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_size_t),
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_uint32),
                ]
                lib.msfr_rotate.restype = ctypes.c_int
                _NATIVE_LIB = lib
            except (OSError, AttributeError):
                _NATIVE_LIB = None
            break
    return _NATIVE_LIB


def _rotate_native(image, angle, quality, force_rotsprite=False):
    lib = _load_native()
    if lib is None:
        return None
    src = image.tobytes()
    width, height = image.size
    side = int(hypot(width, height)) + 2
    cap = side * side * 4
    out = (ctypes.c_ubyte * cap)()
    out_len = ctypes.c_size_t()
    out_w = ctypes.c_uint32()
    out_h = ctypes.c_uint32()
    mode = {QUALITY_ROTSPRITE: 0, QUALITY_NEAREST: 1}[quality]
    rc = lib.msfr_rotate(
        src,
        len(src),
        width,
        height,
        float(angle),
        mode,
        1 if force_rotsprite else 0,
        out,
        cap,
        ctypes.byref(out_len),
        ctypes.byref(out_w),
        ctypes.byref(out_h),
    )
    if rc != 0:
        return _rotate_pure_python(image, angle, quality, force_rotsprite)
    return Image.frombytes(
        "RGBA", (out_w.value, out_h.value), ctypes.string_at(out, out_len.value)
    )


def rotated_size(width, height, angle):
    if not isfinite(angle):
        raise ValueError("rotation angle must be a finite number")
    out_w, out_h, _ = _rotation_geometry(width, height, _wrap_angle(angle))
    return out_w, out_h


def rotate(image, angle, quality=QUALITY_ROTSPRITE, force_rotsprite=False):
    if quality not in (QUALITY_ROTSPRITE, QUALITY_NEAREST):
        raise ValueError(f"unknown rotation quality: {quality!r}")
    if not isfinite(angle):
        raise ValueError("rotation angle must be a finite number")
    image = image.convert("RGBA")
    angle = _wrap_angle(angle)
    if not force_rotsprite and _near_right_angle(angle):
        quality = QUALITY_NEAREST
    if _load_native() is not None:
        return _rotate_native(image, angle, quality, force_rotsprite)
    return _rotate_pure_python(image, angle, quality, force_rotsprite)
