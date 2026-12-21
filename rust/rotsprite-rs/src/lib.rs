
const NEUTRAL: u32 = 0;
const SCALE2X_PASSES: usize = 3;
const SCALE2X_FACTOR: usize = 1 << SCALE2X_PASSES;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mode {
    RotSprite,
    Nearest,
}

fn pack(r: u32, g: u32, b: u32, a: u32) -> u32 {
    (r << 24) | (g << 16) | (b << 8) | a
}

fn channel(px: u32, shift: u32) -> u32 {
    (px >> shift) & 0xFF
}

fn try_neutral_vec(len: usize) -> Result<Vec<u32>, ()> {
    let mut out = Vec::new();
    out.try_reserve_exact(len).map_err(|_| ())?;
    out.resize(len, NEUTRAL);
    Ok(out)
}

fn bytes_to_pixels(src: &[u8]) -> Result<Vec<u32>, ()> {
    let mut out = Vec::new();
    out.try_reserve_exact(src.len() / 4).map_err(|_| ())?;
    for chunk in src.chunks_exact(4) {
        out.push(pack(
            chunk[0] as u32,
            chunk[1] as u32,
            chunk[2] as u32,
            chunk[3] as u32,
        ));
    }
    Ok(out)
}

fn pixels_to_bytes(pixels: &[u32]) -> Result<Vec<u8>, ()> {
    let len = pixels.len().checked_mul(4).ok_or(())?;
    let mut out = Vec::new();
    out.try_reserve_exact(len).map_err(|_| ())?;
    for &px in pixels {
        out.extend_from_slice(&[
            channel(px, 24) as u8,
            channel(px, 16) as u8,
            channel(px, 8) as u8,
            channel(px, 0) as u8,
        ]);
    }
    Ok(out)
}

#[inline]
fn epx_quad(p: u32, up: u32, down: u32, left: u32, right: u32) -> (u32, u32, u32, u32) {
    let tl = if left == up && left != down && up != right {
        up
    } else {
        p
    };
    let tr = if up == right && up != left && right != down {
        right
    } else {
        p
    };
    let bl = if down == left && down != right && left != up {
        left
    } else {
        p
    };
    let br = if right == down && right != up && down != left {
        down
    } else {
        p
    };
    (tl, tr, bl, br)
}

fn scale2x_pass(src: &[u32], w: usize, h: usize) -> Result<(Vec<u32>, usize, usize), ()> {
    let ow = w.checked_mul(2).ok_or(())?;
    let oh = h.checked_mul(2).ok_or(())?;
    let out_len = ow.checked_mul(oh).ok_or(())?;
    let mut out = try_neutral_vec(out_len)?;
    if w == 0 || h == 0 {
        return Ok((out, ow, oh));
    }
    for y in 0..h {
        let y_up = if y > 0 { y - 1 } else { 0 };
        let y_down = if y + 1 < h { y + 1 } else { y };
        let up_row = &src[y_up * w..y_up * w + w];
        let row = &src[y * w..y * w + w];
        let down_row = &src[y_down * w..y_down * w + w];
        let out_start = y * 2 * ow;
        let (out_top, out_bottom) = out[out_start..out_start + 2 * ow].split_at_mut(ow);

        if w == 1 {
            let p = row[0];
            let (tl, tr, bl, br) = epx_quad(p, up_row[0], down_row[0], p, p);
            out_top[0] = tl;
            out_top[1] = tr;
            out_bottom[0] = bl;
            out_bottom[1] = br;
            continue;
        }

        let p = row[0];
        let (tl, tr, bl, br) = epx_quad(p, up_row[0], down_row[0], p, row[1]);
        out_top[0] = tl;
        out_top[1] = tr;
        out_bottom[0] = bl;
        out_bottom[1] = br;

        for (i, (top, bottom)) in out_top[2..(w - 1) * 2]
            .chunks_exact_mut(2)
            .zip(out_bottom[2..(w - 1) * 2].chunks_exact_mut(2))
            .enumerate()
        {
            let x = i + 1;
            let p = row[x];
            let (tl, tr, bl, br) =
                epx_quad(p, up_row[x], down_row[x], row[x - 1], row[x + 1]);
            top[0] = tl;
            top[1] = tr;
            bottom[0] = bl;
            bottom[1] = br;
        }

        let x = w - 1;
        let p = row[x];
        let (tl, tr, bl, br) = epx_quad(p, up_row[x], down_row[x], row[x - 1], p);
        let xi = x * 2;
        out_top[xi] = tl;
        out_top[xi + 1] = tr;
        out_bottom[xi] = bl;
        out_bottom[xi + 1] = br;
    }
    Ok((out, ow, oh))
}

fn round5(value: f32) -> f32 {
    let scaled = (value * 100000.0f32) as f64;
    let rounded = if scaled >= 0.0 {
        (scaled + 0.5).floor()
    } else {
        -((-scaled) + 0.5).floor()
    };
    (rounded / 100000.0) as f32
}

fn rotation_geometry(w: usize, h: usize, angle: f64) -> (usize, usize, [(i64, i64); 4]) {
    // Aseprite stores the angle and every corner as float32 (`gfx::PointF`)
    // and rounds cos/sin to five decimals in Transformation::rotatePoint.
    let rad = ((std::f64::consts::PI * angle) / 180.0) as f32;
    let cos_t = round5(rad.cos());
    let sin_t = round5(rad.sin());
    let cx = w as f32 / 2.0;
    let cy = h as f32 / 2.0;
    let points = [
        (0.0f32, 0.0f32),
        (w as f32, 0.0),
        (w as f32, h as f32),
        (0.0, h as f32),
    ];
    let mut rotated = [(0.0f32, 0.0f32); 4];
    for (i, &(x, y)) in points.iter().enumerate() {
        let dx = x - cx;
        let dy = y - cy;
        rotated[i] = (
            (cx + (dx * cos_t)) - (dy * sin_t),
            (cy + (dx * sin_t)) + (dy * cos_t),
        );
    }
    let min_x = rotated.iter().map(|p| p.0).fold(f32::INFINITY, f32::min);
    let max_x = rotated
        .iter()
        .map(|p| p.0)
        .fold(f32::NEG_INFINITY, f32::max);
    let min_y = rotated.iter().map(|p| p.1).fold(f32::INFINITY, f32::min);
    let max_y = rotated
        .iter()
        .map(|p| p.1)
        .fold(f32::NEG_INFINITY, f32::max);
    let left = min_x.floor();
    let top = min_y.floor();
    let out_w = ((max_x + 1.0) - min_x) as usize;
    let out_h = ((max_y + 1.0) - min_y) as usize;
    let mut corners = [(0i64, 0i64); 4];
    for (i, &(x, y)) in rotated.iter().enumerate() {
        corners[i] = ((x - left) as i64, (y - top) as i64);
    }
    (out_w, out_h, corners)
}

fn ftofix(value: f64) -> i64 {
    if value > 32767.0 {
        return 0x7FFF_FFFF;
    }
    if value < -32767.0 {
        return -0x7FFF_FFFF;
    }
    (value * 65536.0 + if value < 0.0 { -0.5 } else { 0.5 }) as i64
}

fn fixmul(a: i64, b: i64) -> i64 {
    ftofix((a as f64 / 65536.0) * (b as f64 / 65536.0))
}

fn fixdiv(a: i64, b: i64) -> i64 {
    if b == 0 {
        return if a < 0 { -0x7FFF_FFFF } else { 0x7FFF_FFFF };
    }
    ftofix((a as f64 / 65536.0) / (b as f64 / 65536.0))
}

fn out_of_range(value: i64, size: usize) -> bool {
    let index = value >> 16;
    index < 0 || index as usize >= size
}

fn scanline_bounds(
    mut l_bmp: i64,
    mut r_bmp: i64,
    mut l_spr_x: i64,
    mut l_spr_y: i64,
    spr_dx: i64,
    spr_dy: i64,
    sw: usize,
    sh: usize,
) -> Option<(i64, i64, i64, i64)> {
    if out_of_range(l_spr_x, sw) {
        if (l_spr_x < 0 && spr_dx <= 0) || (l_spr_x > 0 && spr_dx >= 0) {
            return None;
        }
        loop {
            l_spr_x += spr_dx;
            l_bmp += 65536;
            if l_bmp > r_bmp {
                return None;
            }
            if !out_of_range(l_spr_x, sw) {
                break;
            }
        }
    }
    let mut right = l_spr_x + ((r_bmp - l_bmp) >> 16) * spr_dx;
    if out_of_range(right, sw) {
        if (right < 0 && spr_dx <= 0) || (right > 0 && spr_dx >= 0) {
            loop {
                r_bmp -= 65536;
                right -= spr_dx;
                if l_bmp > r_bmp {
                    return None;
                }
                if !out_of_range(right, sw) {
                    break;
                }
            }
        } else {
            return None;
        }
    }
    if out_of_range(l_spr_y, sh) {
        if (l_spr_y < 0 && spr_dy <= 0) || (l_spr_y > 0 && spr_dy >= 0) {
            return None;
        }
        loop {
            l_spr_y += spr_dy;
            l_bmp += 65536;
            if l_bmp > r_bmp {
                return None;
            }
            if !out_of_range(l_spr_y, sh) {
                break;
            }
        }
    }
    right = l_spr_y + ((r_bmp - l_bmp) >> 16) * spr_dy;
    if out_of_range(right, sh) {
        if (right < 0 && spr_dy <= 0) || (right > 0 && spr_dy >= 0) {
            loop {
                r_bmp -= 65536;
                right -= spr_dy;
                if l_bmp > r_bmp {
                    return None;
                }
                if !out_of_range(right, sh) {
                    break;
                }
            }
        } else {
            return None;
        }
    }
    Some((l_bmp, r_bmp, l_spr_x, l_spr_y))
}

fn parallelogram(
    src: &[u32],
    sw: usize,
    sh: usize,
    dw: usize,
    dh: usize,
    corners: &[(i64, i64); 4],
) -> Result<Vec<u32>, ()> {
    let total = dw.checked_mul(dh).ok_or(())?;
    let mut out = try_neutral_vec(total)?;
    if dw == 0 || dh == 0 {
        return Ok(out);
    }

    let xs: [i64; 4] = [
        corners[0].0 << 16,
        corners[1].0 << 16,
        corners[2].0 << 16,
        corners[3].0 << 16,
    ];
    let ys: [i64; 4] = [
        corners[0].1 << 16,
        corners[1].1 << 16,
        corners[2].1 << 16,
        corners[3].1 << 16,
    ];

    let mut top = 0usize;
    for i in 1..4 {
        if ys[i] < ys[top] {
            top = i;
        }
    }
    let right_index: i64 =
        if fixmul(xs[(top + 1) & 3] - xs[top], ys[(top + 3) & 3] - ys[top])
            > fixmul(xs[(top + 3) & 3] - xs[top], ys[(top + 1) & 3] - ys[top])
        {
            1
        } else {
            -1
        };

    let mut corner_bmp_x = [0i64; 4];
    let mut corner_bmp_y = [0i64; 4];
    let mut corner_spr_x = [0i64; 4];
    let mut corner_spr_y = [0i64; 4];
    let mut index = top as i64;
    for i in 0..4 {
        let idx = index as usize;
        corner_bmp_x[i] = xs[idx];
        corner_bmp_y[i] = ys[idx];
        corner_spr_y[i] = if idx < 2 { 0 } else { ((sh as i64) << 16) - 1 };
        corner_spr_x[i] = if idx == 0 || idx == 3 {
            0
        } else {
            ((sw as i64) << 16) - 1
        };
        index = (index + right_index) & 3;
    }

    let (top_x, top_y) = (corner_bmp_x[0], corner_bmp_y[0]);
    let (right_x, right_y) = (corner_bmp_x[1], corner_bmp_y[1]);
    let (bottom_x, bottom_y) = (corner_bmp_x[2], corner_bmp_y[2]);
    let (left_x, left_y) = (corner_bmp_x[3], corner_bmp_y[3]);

    let clip_left = 0i64;
    let clip_right = ((dw as i64) << 16) - 1;
    if left_x > clip_right && top_x > clip_right && bottom_x > clip_right {
        return Ok(out);
    }
    if right_x < clip_left && top_x < clip_left && bottom_x < clip_left {
        return Ok(out);
    }

    let mut clip_bottom = (bottom_y + 0x8000) >> 16;
    if clip_bottom > dh as i64 {
        clip_bottom = dh as i64;
    }
    let mut bmp_y = (top_y + 0x8000) >> 16;
    if bmp_y < 0 {
        bmp_y = 0;
    }
    if bmp_y >= clip_bottom {
        return Ok(out);
    }

    let mut extra = (bmp_y << 16) + 0x8000 - top_y;
    let mut l_bmp_dx = fixdiv(left_x - top_x, left_y - top_y);
    let mut l_bmp_x = top_x + fixmul(extra, l_bmp_dx);
    let mut l_spr_dx = fixdiv(corner_spr_x[3] - corner_spr_x[0], left_y - top_y);
    let mut l_spr_x = corner_spr_x[0] + fixmul(extra, l_spr_dx);
    let mut l_spr_dy = fixdiv(corner_spr_y[3] - corner_spr_y[0], left_y - top_y);
    let mut l_spr_y = corner_spr_y[0] + fixmul(extra, l_spr_dy);

    let mut l_bottom = (left_y + 0x8000) >> 16;
    if l_bottom > clip_bottom {
        l_bottom = clip_bottom;
    }

    let mut r_bmp_dx = fixdiv(right_x - top_x, right_y - top_y);
    let mut r_bmp_x = top_x + fixmul(extra, r_bmp_dx);
    let mut r_bottom = (right_y + 0x8000) >> 16;

    let den_dx = (xs[1] - xs[0]) as f64 * (ys[3] - ys[0]) as f64
        - (xs[3] - xs[0]) as f64 * (ys[1] - ys[0]) as f64;
    let den_dy = (xs[3] - xs[0]) as f64 * (ys[1] - ys[0]) as f64
        - (xs[1] - xs[0]) as f64 * (ys[3] - ys[0]) as f64;
    if den_dx == 0.0 || den_dy == 0.0 {
        return Ok(out);
    }
    let spr_dx = ((ys[3] - ys[0]) as f64 * 65536.0 * (65536.0 * sw as f64) / den_dx) as i64;
    let spr_dy = ((ys[1] - ys[0]) as f64 * 65536.0 * (65536.0 * sh as f64) / den_dy) as i64;

    loop {
        if bmp_y >= l_bottom {
            if bmp_y >= clip_bottom {
                break;
            }
            extra = (bmp_y << 16) + 0x8000 - left_y;
            l_bmp_dx = fixdiv(bottom_x - left_x, bottom_y - left_y);
            l_bmp_x = left_x + fixmul(extra, l_bmp_dx);
            l_spr_dx = fixdiv(corner_spr_x[2] - corner_spr_x[3], bottom_y - left_y);
            l_spr_x = corner_spr_x[3] + fixmul(extra, l_spr_dx);
            l_spr_dy = fixdiv(corner_spr_y[2] - corner_spr_y[3], bottom_y - left_y);
            l_spr_y = corner_spr_y[3] + fixmul(extra, l_spr_dy);
            l_bottom = (bottom_y + 0x8000) >> 16;
            if l_bottom > clip_bottom {
                l_bottom = clip_bottom;
            }
        }

        if bmp_y >= r_bottom {
            extra = (bmp_y << 16) + 0x8000 - right_y;
            r_bmp_dx = fixdiv(bottom_x - right_x, bottom_y - right_y);
            r_bmp_x = right_x + fixmul(extra, r_bmp_dx);
            r_bottom = clip_bottom;
        }

        let mut l_bmp_round = (l_bmp_x + 0x8000) & !0xFFFF;
        if l_bmp_round < clip_left {
            l_bmp_round = clip_left;
        }
        let mut l_spr_x_round = l_spr_x + fixmul(l_bmp_round + 0x7FFF - l_bmp_x, spr_dx);
        let mut l_spr_y_round = l_spr_y + fixmul(l_bmp_round + 0x7FFF - l_bmp_x, spr_dy);

        let mut r_bmp_round = (r_bmp_x - 0x8000) & !0xFFFF;
        if r_bmp_round > clip_right {
            r_bmp_round = clip_right;
        }

        if l_bmp_round <= r_bmp_round {
            if let Some((lb, rb, lsx, lsy)) = scanline_bounds(
                l_bmp_round,
                r_bmp_round,
                l_spr_x_round,
                l_spr_y_round,
                spr_dx,
                spr_dy,
                sw,
                sh,
            ) {
                l_spr_x_round = lsx;
                l_spr_y_round = lsy;
                let x0 = lb >> 16;
                let x1 = rb >> 16;
                let mut u = l_spr_x_round;
                let mut v = l_spr_y_round;
                let row = bmp_y as usize * dw;
                let x0 = x0 as usize;
                let x1 = x1 as usize;
                let dst = &mut out[row + x0..=row + x1];
                let sw_i = sw as i64;
                let sh_i = sh as i64;
                for pixel in dst {
                    let su = u >> 16;
                    let sv = v >> 16;
                    if su >= 0 && su < sw_i && sv >= 0 && sv < sh_i {
                        *pixel = src[sv as usize * sw + su as usize];
                    }
                    u += spr_dx;
                    v += spr_dy;
                }
            }
        }

        bmp_y += 1;
        l_bmp_x += l_bmp_dx;
        l_spr_x += l_spr_dx;
        l_spr_y += l_spr_dy;
        r_bmp_x += r_bmp_dx;
    }

    Ok(out)
}

fn scale_axis(src_n: usize, dst_n: usize) -> Result<Vec<usize>, ()> {
    let mut out = Vec::new();
    out.try_reserve_exact(dst_n).map_err(|_| ())?;
    if dst_n <= 1 || src_n <= 1 {
        out.resize(dst_n, 0);
        return Ok(out);
    }
    let src_span = (src_n - 1).checked_mul(65536).ok_or(())? as i64;
    let dst_span = (dst_n - 1).checked_mul(65536).ok_or(())? as i64;
    let step = fixdiv(src_span, dst_span);
    for i in 0..dst_n {
        let x = (i as i64).checked_mul(step).ok_or(())?;
        out.push(((x >> 16) + ((x & 0x8000) >> 15)) as usize);
    }
    Ok(out)
}

fn near_right_angle(angle: f64) -> bool {
    let remainder = angle.abs() % 90.0;
    remainder < 0.01 || (remainder - 90.0).abs() < 0.01
}

fn normalize_angle(angle_deg: f64) -> Option<f64> {
    if !angle_deg.is_finite() {
        return None;
    }
    let angle = angle_deg.rem_euclid(360.0);
    Some(if angle > 180.0 { angle - 360.0 } else { angle })
}

fn rotate_impl(
    src: &[u32],
    w: usize,
    h: usize,
    angle_deg: f64,
    mode: Mode,
    force_rotsprite: bool,
) -> Result<(Vec<u32>, usize, usize), ()> {
    let angle = normalize_angle(angle_deg).ok_or(())?;
    let mode = if !force_rotsprite && near_right_angle(angle) {
        Mode::Nearest
    } else {
        mode
    };
    let (out_w, out_h, corners) = rotation_geometry(w, h, angle);
    let result = match mode {
        Mode::Nearest => rotate_nearest(src, w, h, out_w, out_h, &corners),
        Mode::RotSprite => rotate_rotsprite(src, w, h, out_w, out_h, &corners),
    };
    match result {
        Ok(rotated) => Ok(rotated),
        Err(()) if mode != Mode::Nearest => {
            rotate_nearest(src, w, h, out_w, out_h, &corners)
        }
        Err(()) => Err(()),
    }
}

/// # Panics
///
/// Panics if the source dimensions are inconsistent, the angle is not finite,
/// or an internal allocation fails. `rotate_impl` and `msfr_rotate` report
/// failure instead of panicking.
pub fn rotate(
    src: &[u32],
    w: usize,
    h: usize,
    angle_deg: f64,
    mode: Mode,
) -> (Vec<u32>, usize, usize) {
    rotate_impl(src, w, h, angle_deg, mode, false).expect("rotation failed")
}

fn rotate_upscaled(
    pixels: &[u32],
    uw: usize,
    uh: usize,
    factor: usize,
    out_w: usize,
    out_h: usize,
    corners: &[(i64, i64); 4],
) -> Result<Vec<u32>, ()> {
    let mut xmin = corners[0].0;
    let mut xmax = xmin;
    let mut ymin = corners[0].1;
    let mut ymax = ymin;
    for &(x, y) in corners {
        if x < xmin {
            xmin = x;
        }
        if x > xmax {
            xmax = x;
        }
        if y < ymin {
            ymin = y;
        }
        if y > ymax {
            ymax = y;
        }
    }
    let rot_w = (xmax - xmin) as usize;
    let rot_h = (ymax - ymin) as usize;
    let dst_w = rot_w.min((out_w as i64 - xmin).max(0) as usize);
    let dst_h = rot_h.min((out_h as i64 - ymin).max(0) as usize);

    let out_pixels = out_w.checked_mul(out_h).ok_or(())?;
    let mut out = try_neutral_vec(out_pixels)?;
    if rot_w > 0 && rot_h > 0 && dst_w > 0 && dst_h > 0 {
        let scaled_w = rot_w.checked_mul(factor).ok_or(())?;
        let scaled_h = rot_h.checked_mul(factor).ok_or(())?;
        let mut scaled = [(0i64, 0i64); 4];
        for (i, &(x, y)) in corners.iter().enumerate() {
            scaled[i] = (
                (x - xmin).checked_mul(factor as i64).ok_or(())?,
                (y - ymin).checked_mul(factor as i64).ok_or(())?,
            );
        }
        let rotated = parallelogram(pixels, uw, uh, scaled_w, scaled_h, &scaled)?;
        let xs = scale_axis(scaled_w, dst_w)?;
        let ys = scale_axis(scaled_h, dst_h)?;
        let xmin = xmin as usize;
        let ymin = ymin as usize;
        for y in 0..dst_h {
            let sy = ys[y];
            if sy >= scaled_h {
                continue;
            }
            let src_row = sy * scaled_w;
            let dst_row = (ymin + y) * out_w + xmin;
            for x in 0..dst_w {
                let sx = xs[x];
                if sx < scaled_w {
                    out[dst_row + x] = rotated[src_row + sx];
                }
            }
        }
    }
    Ok(out)
}

fn rotate_nearest(
    src: &[u32],
    w: usize,
    h: usize,
    out_w: usize,
    out_h: usize,
    corners: &[(i64, i64); 4],
) -> Result<(Vec<u32>, usize, usize), ()> {
    Ok((
        parallelogram(src, w, h, out_w, out_h, corners)?,
        out_w,
        out_h,
    ))
}

fn rotate_rotsprite(
    src: &[u32],
    w: usize,
    h: usize,
    out_w: usize,
    out_h: usize,
    corners: &[(i64, i64); 4],
) -> Result<(Vec<u32>, usize, usize), ()> {
    let (mut pixels, mut uw, mut uh) = scale2x_pass(src, w, h)?;
    for _ in 1..SCALE2X_PASSES {
        let (up, nw, nh) = scale2x_pass(&pixels, uw, uh)?;
        pixels = up;
        uw = nw;
        uh = nh;
    }
    Ok((
        rotate_upscaled(&pixels, uw, uh, SCALE2X_FACTOR, out_w, out_h, corners)?,
        out_w,
        out_h,
    ))
}

#[unsafe(no_mangle)]
/// Rotates packed RGBA pixels clockwise and writes the result into caller storage.
///
/// # Safety
///
/// `src` must point to readable storage of `src_len` bytes, and `out` must point
/// to writable storage of `out_cap` bytes. `out_len`, `out_w`, and `out_h` must
/// be valid aligned pointers to writable storage. The caller must not pass
/// aliasing buffers, and the storage ranges of `src`, `out`, `out_len`, `out_w`,
/// and `out_h` must not overlap. `src_len` must equal `w * h * 4` bytes.
///
/// On error this returns a nonzero code without writing to `out`, `out_len`,
/// `out_w`, or `out_h`.
pub unsafe extern "C" fn msfr_rotate(
    src: *const u8,
    src_len: usize,
    w: u32,
    h: u32,
    angle_deg: f64,
    mode: u32,
    force_rotsprite: u32,
    out: *mut u8,
    out_cap: usize,
    out_len: *mut usize,
    out_w: *mut u32,
    out_h: *mut u32,
) -> i32 {
    if src.is_null() || out.is_null() || out_len.is_null() || out_w.is_null() || out_h.is_null() {
        return 1;
    }
    if w == 0 || h == 0 || !angle_deg.is_finite() {
        return 1;
    }
    let pixel_mode = match mode {
        0 => Mode::RotSprite,
        1 => Mode::Nearest,
        _ => return 1,
    };
    let w = w as usize;
    let h = h as usize;
    let expected_len = match w.checked_mul(h).and_then(|n| n.checked_mul(4)) {
        Some(len) => len,
        None => return 1,
    };
    if src_len != expected_len {
        return 1;
    }
    let angle = match normalize_angle(angle_deg) {
        Some(angle) => angle,
        None => return 1,
    };
    let (planned_w, planned_h, _) = rotation_geometry(w, h, angle);
    if planned_w > u32::MAX as usize || planned_h > u32::MAX as usize {
        return 3;
    }
    let planned_bytes = match planned_w
        .checked_mul(planned_h)
        .and_then(|n| n.checked_mul(4))
    {
        Some(len) => len,
        None => return 3,
    };
    if planned_bytes > out_cap {
        return 2;
    }
    let src_bytes = unsafe { std::slice::from_raw_parts(src, src_len) };
    let pixels = match bytes_to_pixels(src_bytes) {
        Ok(pixels) => pixels,
        Err(()) => return 3,
    };
    let (rotated, rw, rh) =
        match rotate_impl(&pixels, w, h, angle, pixel_mode, force_rotsprite != 0) {
            Ok(rotated) => rotated,
            Err(()) => return 3,
        };
    if rw > u32::MAX as usize || rh > u32::MAX as usize {
        return 3;
    }
    let rgba = match pixels_to_bytes(&rotated) {
        Ok(rgba) => rgba,
        Err(()) => return 3,
    };
    if rgba.len() > out_cap {
        return 2;
    }
    unsafe {
        std::ptr::copy_nonoverlapping(rgba.as_ptr(), out, rgba.len());
        *out_len = rgba.len();
        *out_w = rw as u32;
        *out_h = rh as u32;
    }
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    const SOLID: u32 = 0x0AC81EFF; // opaque (10, 200, 30)

    #[test]
    fn solid_image_stays_solid() {
        let src = vec![SOLID; 12 * 7];
        for &angle in &[17.0, 45.0, 90.0, 260.0] {
            for &mode in &[Mode::RotSprite, Mode::Nearest] {
                let (out, ow, oh) = rotate(&src, 12, 7, angle, mode);
                assert_eq!(ow * oh, out.len());
                assert!(out.iter().all(|&px| px == SOLID || px == NEUTRAL));
            }
        }
    }

    #[test]
    fn rotation_never_introduces_new_colors() {
        let mut src: Vec<u32> = Vec::new();
        for i in 0..8 * 8 {
            src.push(pack((i * 37 % 256) as u32, (i * 11 % 256) as u32, 128, 255));
        }
        let allowed: std::collections::HashSet<u32> = src.iter().copied().collect();
        for &angle in &[15.0, 33.0, 77.0, 205.0, 300.0] {
            for mode in [Mode::RotSprite, Mode::Nearest] {
                let (out, _ow, _oh) = rotate(&src, 8, 8, angle, mode);
                assert!(
                    out.iter().all(|px| allowed.contains(px) || *px == NEUTRAL),
                    "angle {angle} mode {mode:?}"
                );
            }
        }
    }

    #[test]
    fn modes_agree_on_output_dimensions() {
        let src = vec![SOLID; 10 * 6];
        for &angle in &[20.0, 55.0, 150.0] {
            let (high, hw, hh) = rotate(&src, 10, 6, angle, Mode::RotSprite);
            let (near, nw, nh) = rotate(&src, 10, 6, angle, Mode::Nearest);
            assert_eq!((hw, hh), (nw, nh));
            for out in [&high, &near] {
                assert!(out.iter().all(|&px| px == SOLID || px == NEUTRAL));
            }
        }
    }

    #[test]
    fn quarter_turns_use_padded_canvas() {
        let src: Vec<u32> = (0..12).collect();
        for (angle, expected_size) in [
            (0.0, (5, 4)),
            (90.0, (4, 5)),
            (180.0, (5, 4)),
            (270.0, (4, 5)),
        ] {
            let nearest = rotate(&src, 4, 3, angle, Mode::Nearest);
            for mode in [Mode::RotSprite, Mode::Nearest] {
                for force in [false, true] {
                    let result = rotate_impl(&src, 4, 3, angle, mode, force).unwrap();
                    assert_eq!(result.1, expected_size.0, "{angle} {mode:?} {force}");
                    assert_eq!(result.2, expected_size.1, "{angle} {mode:?} {force}");
                    assert_eq!(result, nearest, "{angle} {mode:?} {force}");
                }
            }
        }
    }

    #[test]
    fn near_right_angle_uses_fast_unless_forced() {
        let mut src: Vec<u32> = Vec::new();
        for y in 0..3 {
            for x in 0..4 {
                src.push(pack(x * 60, y * 80, 128, 255));
            }
        }
        let nearest = rotate(&src, 4, 3, 0.009, Mode::Nearest).0;
        assert_eq!(rotate(&src, 4, 3, 0.009, Mode::RotSprite).0, nearest);
        let forced = rotate_impl(&src, 4, 3, 0.009, Mode::RotSprite, true).unwrap().0;
        assert_ne!(forced, nearest);
        let outside = rotate(&src, 4, 3, 0.011, Mode::RotSprite).0;
        let forced_outside = rotate_impl(&src, 4, 3, 0.011, Mode::RotSprite, true)
            .unwrap()
            .0;
        assert_eq!(outside, forced_outside);
        assert_ne!(outside, rotate(&src, 4, 3, 0.011, Mode::Nearest).0);
    }

    #[test]
    fn rotation_is_deterministic() {
        let src = vec![SOLID; 8 * 5];
        let a = rotate(&src, 8, 5, 33.0, Mode::RotSprite);
        let b = rotate(&src, 8, 5, 33.0, Mode::RotSprite);
        assert_eq!(a, b);
    }

    #[test]
    fn rotation_geometry_uses_float32_corners() {
        assert_eq!(
            rotation_geometry(45, 115, 1.0),
            (48, 116, [(2, 0), (47, 1), (44, 116), (0, 115)])
        );
        assert_eq!(
            rotation_geometry(2, 2, 45.0),
            (3, 3, [(2, 0), (3, 2), (2, 3), (0, 2)])
        );
    }

    #[test]
    fn scale_axis_rounds_to_nearest_index() {
        assert_eq!(scale_axis(1, 1).unwrap(), vec![0]);
        assert_eq!(scale_axis(8, 1).unwrap(), vec![0]);
        assert_eq!(scale_axis(8, 8).unwrap(), vec![0, 1, 2, 3, 4, 5, 6, 7]);
        assert_eq!(scale_axis(8, 3).unwrap(), vec![0, 4, 7]);
        assert_eq!(scale_axis(8, 4).unwrap(), vec![0, 2, 5, 7]);
    }

    #[test]
    fn allocation_failures_are_reported() {
        assert!(try_neutral_vec(usize::MAX).is_err());
        assert!(scale_axis(8, usize::MAX).is_err());
        assert!(bytes_to_pixels(&[1, 2, 3, 4]).is_ok());
    }

    #[test]
    fn nearest_2x2_at_45_matches_aseprite_scanlines() {
        let red = pack(255, 0, 0, 255);
        let green = pack(0, 255, 0, 255);
        let blue = pack(0, 0, 255, 255);
        let yellow = pack(255, 255, 0, 255);
        let src = vec![red, green, blue, yellow];
        let (out, ow, oh) = rotate(&src, 2, 2, 45.0, Mode::Nearest);
        assert_eq!((ow, oh), (3, 3));
        assert_eq!(
            out,
            vec![
                NEUTRAL, NEUTRAL, NEUTRAL, NEUTRAL, red, green, NEUTRAL, yellow, yellow
            ]
        );
    }

    #[test]
    fn parallelogram_quarter_turns_are_exact() {
        let (w, h) = (3usize, 2usize);
        let src: Vec<u32> = (0..(w * h) as u32).collect();
        let cases: [((usize, usize), [(i64, i64); 4]); 4] = [
            (
                (w, h),
                [(0, 0), (w as i64, 0), (w as i64, h as i64), (0, h as i64)],
            ),
            (
                (h, w),
                [(h as i64, 0), (h as i64, w as i64), (0, w as i64), (0, 0)],
            ),
            (
                (w, h),
                [(w as i64, h as i64), (0, h as i64), (0, 0), (w as i64, 0)],
            ),
            (
                (h, w),
                [(0, w as i64), (0, 0), (h as i64, 0), (h as i64, w as i64)],
            ),
        ];
        let quarter = |input: &[u32], iw: usize, ih: usize| {
            let mut out = vec![NEUTRAL; iw * ih];
            for y in 0..ih {
                for x in 0..iw {
                    out[x * ih + (ih - 1 - y)] = input[y * iw + x];
                }
            }
            (out, ih, iw)
        };
        let (q90, qw, qh) = quarter(&src, w, h);
        let (q180, rw, rh) = quarter(&q90, qw, qh);
        let (q270, ..) = quarter(&q180, rw, rh);
        let expected = [src.clone(), q90, q180, q270];
        for (i, ((dw, dh), corners)) in cases.iter().enumerate() {
            let out = parallelogram(&src, w, h, *dw, *dh, corners).unwrap();
            assert_eq!(out, expected[i], "case {i}");
        }
    }

    #[test]
    fn msfr_rotate_reports_invalid_arguments_without_writes() {
        let pixels = vec![
            pack(255, 0, 0, 255),
            pack(0, 255, 0, 255),
            pack(0, 0, 255, 255),
            pack(255, 255, 0, 255),
        ];
        let src = pixels_to_bytes(&pixels).unwrap();
        let mut out = [0xAAu8; 64];
        let mut out_len = 777usize;
        let mut out_w = 11u32;
        let mut out_h = 12u32;
        let call = |src_ptr: *const u8,
                    src_len: usize,
                    w: u32,
                    h: u32,
                    angle: f64,
                    mode: u32,
                    out_cap: usize,
                    out: *mut u8,
                    out_len: *mut usize,
                    out_w: *mut u32,
                    out_h: *mut u32| {
            unsafe {
                msfr_rotate(
                    src_ptr, src_len, w, h, angle, mode, 0, out, out_cap, out_len, out_w, out_h,
                )
            }
        };
        assert_eq!(
            call(
                std::ptr::null(),
                src.len(),
                2,
                2,
                30.0,
                0,
                out.len(),
                out.as_mut_ptr(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            ),
            1
        );
        assert_eq!(
            call(
                src.as_ptr(),
                src.len(),
                2,
                2,
                30.0,
                9,
                out.len(),
                out.as_mut_ptr(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            ),
            1
        );
        assert_eq!(
            call(
                src.as_ptr(),
                src.len(),
                0,
                2,
                30.0,
                0,
                out.len(),
                out.as_mut_ptr(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            ),
            1
        );
        assert_eq!(
            call(
                src.as_ptr(),
                src.len() - 1,
                2,
                2,
                30.0,
                0,
                out.len(),
                out.as_mut_ptr(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            ),
            1
        );
        for angle in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert_eq!(
                call(
                    src.as_ptr(),
                    src.len(),
                    2,
                    2,
                    angle,
                    0,
                    out.len(),
                    out.as_mut_ptr(),
                    &mut out_len,
                    &mut out_w,
                    &mut out_h,
                ),
                1
            );
        }
        assert_eq!(
            call(
                src.as_ptr(),
                src.len(),
                2,
                2,
                30.0,
                0,
                0,
                out.as_mut_ptr(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            ),
            2
        );
        assert_eq!(out, [0xAAu8; 64]);
        assert_eq!((out_len, out_w, out_h), (777, 11, 12));
    }

    #[test]
    fn msfr_rotate_writes_exact_valid_output_within_capacity() {
        let pixels = vec![
            pack(255, 0, 0, 255),
            pack(0, 255, 0, 255),
            pack(0, 0, 255, 255),
            pack(255, 255, 0, 255),
        ];
        let src = pixels_to_bytes(&pixels).unwrap();
        let expected = rotate(&pixels, 2, 2, 45.0, Mode::Nearest);
        let expected_bytes = pixels_to_bytes(&expected.0).unwrap();
        let mut out = [0xAAu8; 128];
        let mut out_len = 0usize;
        let mut out_w = 0u32;
        let mut out_h = 0u32;
        let rc = unsafe {
            msfr_rotate(
                src.as_ptr(),
                src.len(),
                2,
                2,
                45.0,
                1,
                0,
                out.as_mut_ptr(),
                expected_bytes.len(),
                &mut out_len,
                &mut out_w,
                &mut out_h,
            )
        };
        assert_eq!(rc, 0);
        assert_eq!((out_w as usize, out_h as usize), (expected.1, expected.2));
        assert_eq!(out_len, expected_bytes.len());
        assert_eq!(&out[..out_len], expected_bytes.as_slice());
        assert!(out[out_len..].iter().all(|&byte| byte == 0xAA));
    }

    #[test]
    fn dimension_products_fail_before_allocation() {
        assert!(scale2x_pass(&[], usize::MAX, 1).is_err());
        assert!(scale2x_pass(&[], 0, usize::MAX).is_err());
        assert!(parallelogram(&[], 1, 1, usize::MAX, 2, &[(0, 0); 4]).is_err());
        assert!(rotate_upscaled(&[], 0, 0, 8, usize::MAX, 2, &[(0, 0); 4]).is_err());
        assert!(scale_axis(usize::MAX, 2).is_err());
        assert!(rotate_impl(&[], 0, 0, f64::NAN, Mode::Nearest, false).is_err());
    }

    #[test]
    #[should_panic(expected = "rotation failed")]
    fn public_rotate_rejects_non_finite_angle() {
        rotate(&[], 0, 0, f64::NAN, Mode::Nearest);
    }

    #[test]
    fn out_of_range_rejects_negative_and_high_coordinates() {
        assert!(!out_of_range(0, 1));
        assert!(out_of_range(-65536, 8));
        assert!(out_of_range(8i64 << 16, 8));
        assert!(out_of_range((u32::MAX as i64 + 1) << 16, 8));
    }
}
