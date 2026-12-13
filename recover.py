#!/usr/bin/env python3
"""
Recover JPEG photos and AVI videos whose beginning was encrypted by ransomware.

Some ransomware families (e.g. Paymen45, extension ``.g8R4rqWIp9``) only encrypt
the first ~100 KB of every file. The rest of the image data survives intact.
This tool re-synchronises the surviving JPEG entropy stream, infers the lost
header (geometry, sampling, quantization tables, colour balance) from the data
itself and writes a new, valid JPEG. The encryption is NOT broken: the
encrypted region (top strip of the image and EXIF) is lost and gets cropped.

Usage:
    python recover.py <folder>              recover every supported file in a folder
    python recover.py <file> [<file> ...]   recover individual files

Output is written to ``<folder>_recovered`` (or ``./recovered`` for files).
Original files are never modified.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import time

import numpy as np

from jpeg_core import BW, STD, decode, enc_block, find_eoi, unstuff

PAYMEN45_HEADER = 102400  # bytes encrypted at the start of each file

ZIGZAG = np.array([
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63])
STD_LUMA_Q = np.array([
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92, 49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99])
STD_CHROMA_Q = np.array([
    17, 18, 24, 47, 99, 99, 99, 99, 18, 21, 26, 66, 99, 99, 99, 99, 24, 26, 56, 99, 99, 99, 99, 99, 47, 66, 99, 99, 99, 99, 99, 99] + [99] * 32)

# name -> (component index of every block in one MCU, number of luma blocks)
LAYOUTS = {
    '4:2:2': ([0, 0, 1, 2], 2),
    '4:2:0': ([0, 0, 0, 0, 1, 2], 4),
    '4:4:4': ([0, 1, 2], 1),
    'gray': ([0], 1),
}
COMMON_WIDTHS = {6000, 4000, 4928, 3264, 3696, 2448, 2464, 1632, 4608, 3072, 5184, 3456, 6016, 4016,
                 4032, 3024, 3000, 2048, 1536, 1600, 1200, 1280, 960, 1024, 768, 640, 480, 800, 600, 1920, 1080}


class RecoveryError(Exception):
    pass


# --------------------------------------------------------------------------- JPEG

def ijg_table(base, quality):
    scale = 5000 / quality if quality < 50 else 200 - 2 * quality
    return np.clip((base * scale + 50) // 100, 1, 255).astype(int)


def dht_segments():
    out = b''
    for tc, key in ((0x00, 'dc0'), (0x10, 'ac0'), (0x01, 'dc1'), (0x11, 'ac1')):
        bits, vals = STD[key]
        body = bytes([tc]) + bytes(bits) + bytes(vals)
        out += b'\xff\xc4' + struct.pack('>H', len(body) + 2) + body
    return out


def build_header(width, height, luma_sampling, qy, qc, ncomp):
    h = b'\xff\xd8\xff\xe0' + struct.pack('>H', 16) + b'JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
    for i, q in enumerate([qy] if ncomp == 1 else [qy, qc]):
        body = bytes([i]) + bytes(int(x) for x in np.asarray(q)[ZIGZAG])
        h += b'\xff\xdb' + struct.pack('>H', len(body) + 2) + body
    if ncomp == 1:
        sof = struct.pack('>BHHB', 8, height, width, 1) + bytes([1, 0x11, 0])
        sos = bytes([1, 1, 0x00, 0, 63, 0])
    else:
        sof = struct.pack('>BHHB', 8, height, width, 3) + bytes([1, luma_sampling, 0, 2, 0x11, 1, 3, 0x11, 1])
        sos = bytes([3, 1, 0x00, 2, 0x11, 3, 0x11, 0, 63, 0])
    h += b'\xff\xc0' + struct.pack('>H', len(sof) + 2) + sof + dht_segments()
    h += b'\xff\xda' + struct.pack('>H', len(sos) + 2) + sos
    return h


def last_invalid_marker(data, limit):
    """Offset of the last 0xFF byte that is illegal inside entropy-coded data."""
    last = -1
    i = data.find(b'\xff', 0, limit)
    while i != -1 and i + 1 < limit:
        nxt = data[i + 1]
        if not (nxt == 0 or 0xD0 <= nxt <= 0xD9):
            last = i
        i = data.find(b'\xff', i + 1, limit)
    return last


def advance_blocks(stream, bitpos, layout, count):
    """Return the bit position after decoding `count` blocks."""
    for i in range(count):
        positions, _, end, _, _ = decode(stream, bitpos, [layout[i]], limit=2)
        bitpos = positions[1] if len(positions) > 1 else end
    return bitpos


def synchronise(data, eoi):
    """Find where the intact entropy stream starts and which MCU layout it uses."""
    candidates = []
    if len(data) > PAYMEN45_HEADER + 1000:
        candidates.append(PAYMEN45_HEADER)
    guess = last_invalid_marker(data, min(eoi, 8 * 1024 * 1024))
    if guess >= 0:
        candidates.append(guess + 2)

    tried = set()
    for base in candidates:
        for offset in range(2048):
            start = base + offset
            if start in tried or start >= eoi or data[start - 1] == 0xFF:
                continue
            tried.add(start)
            stream = unstuff(data, start, eoi)
            for name, (layout, n_luma) in LAYOUTS.items():
                for bit in range(8):
                    for phase in range(len(layout)):
                        rotated = layout[phase:] + layout[:phase]
                        positions, _, _, _, ok = decode(stream, bit, rotated, limit=400)
                        if not ok or len(positions) < 400:
                            continue
                        first = bit
                        skip = (len(layout) - phase) % len(layout)
                        if skip:
                            first = advance_blocks(stream, bit, rotated, skip)
                        positions, dcs, end, _, ok = decode(stream, first, layout)
                        if not ok or len(positions) < 1000:
                            continue
                        return dict(stream=stream, start=start, layout=name, blocks=layout, n_luma=n_luma,
                                    positions=np.array(positions, dtype=np.int64),
                                    dcs=np.array(dcs, dtype=np.int64).reshape(-1, len(layout)), end=end)
            if base == PAYMEN45_HEADER and offset > 64:
                break
    return None


def cumulative_dc(dcs, n_luma):
    y = dcs[:, :n_luma].reshape(-1).cumsum().reshape(-1, n_luma)
    if dcs.shape[1] > n_luma:
        return y, dcs[:, n_luma].cumsum(), dcs[:, n_luma + 1].cumsum()
    return y, None, None


def autocorr(signal, lag):
    a, b = signal[:-lag], signal[lag:]
    return np.dot(a, b) / np.sqrt(np.dot(a, a) * np.dot(b, b) + 1e-9)


def detect_geometry(y, layout):
    """Return (MCUs per row, first full-row index, luma sampling byte, width, MCU height)."""
    mean = y.mean(1).astype(float)
    n = len(mean)
    sig = mean[min(3000, n // 10):]
    sig = sig - sig.mean()
    score, row = max((autocorr(sig, r), r) for r in range(40, min(1000, len(sig) // 4)))
    for k in (4, 3, 2):  # avoid locking onto a multiple of the true row length
        if row % k == 0 and row // k >= 40 and autocorr(sig, row // k) >= 0.75 * score:
            row //= k
            break

    jumps = np.abs(np.diff(mean))
    usable = (len(jumps) // row) * row
    profile = jumps[:usable].reshape(-1, row).mean(0)
    first = (int(np.argmax(profile)) + 1) % row

    if layout == '4:2:2':
        landscape_w, portrait_w = row * 16, row * 8
        if portrait_w in COMMON_WIDTHS and landscape_w not in COMMON_WIDTHS:
            portrait = True
        elif landscape_w in COMMON_WIDTHS and portrait_w not in COMMON_WIDTHS:
            portrait = False
        else:  # decide by smoothness of the DC image
            rows = n // row
            g = y[:rows * row].astype(float)
            side = g.reshape(rows, row * 2)
            stacked = g.reshape(rows, row, 2).transpose(0, 2, 1).reshape(rows * 2, row)
            rough = lambda im: np.abs(np.diff(im, axis=1)).mean() + np.abs(np.diff(im, axis=0)).mean()
            portrait = rough(stacked) < rough(side)
        return (row, first, 0x12, row * 8, 16) if portrait else (row, first, 0x21, row * 16, 8)
    if layout == '4:2:0':
        return row, first, 0x22, row * 16, 16
    return row, first, 0x11, row * 8, 8


def estimate_tables(y, layout, width):
    span = np.percentile(y, 99.99) - np.percentile(y, 0.01)
    camera_fine = layout == '4:2:2' and width in (3264, 2448, 1632, 4928, 3696, 2464) and span / 8 <= 300
    if camera_fine:  # DSLR "fine" quality: tables close to 1
        qy, qc = ijg_table(STD_LUMA_Q, 98), ijg_table(STD_CHROMA_Q, 98)
        qy[0] = qc[0] = 1
        return qy, qc
    q0 = max(1, int(np.floor(255 * 8 / max(span, 1) + 0.15)))
    qualities = [q for q in range(50, 101) if ijg_table(STD_LUMA_Q, q)[0] == q0]
    quality = qualities[len(qualities) // 2] if qualities else 90
    qy = ijg_table(STD_LUMA_Q, quality)
    qy[0] = q0
    return qy, ijg_table(STD_CHROMA_Q, quality)


def estimate_offsets(y, cb, cr, qy0, qc0, mode):
    """Estimate the lost absolute DC levels (brightness, Cb, Cr) in pixel units."""
    y = y.astype(float) * qy0 / 8
    y_min, y_max, y_avg = y.min(1), y.max(1), y.mean(1)
    if cb is None:
        lo, hi = -128 - np.percentile(y_min, 0.1), 127 - np.percentile(y_max, 99.9)
        return (max(hi - 3, lo) if hi >= lo else (lo + hi) / 2), 0.0, 0.0
    cb = cb * qc0 / 8.0
    cr = cr * qc0 / 8.0

    if mode == 'auto':
        dark_fraction = (y_max - y_max.min() < 0.08 * (y_max.max() - y_max.min())).mean()
        mode = 'dark' if dark_fraction > 0.35 else 'photo'
    if mode == 'dark':  # screenshots / ultrasound: black, neutral background
        dark = y_max <= np.percentile(y_max, 30)
        return -np.median(y_avg[dark]) - 126, -np.median(cb[dark]), -np.median(cr[dark])

    top = y_max >= np.percentile(y_max, 99.5)
    neutral_b, neutral_r = -np.median(cb[top]), -np.median(cr[top])
    for pct in (0.02, 0.1, 0.3, 1.0, 2.0, 4.0, 8.0):
        lo = lambda v: np.percentile(v, pct)
        hi = lambda v: np.percentile(v, 100 - pct)
        y_lo, y_hi = -128 - lo(y_min), 127 - hi(y_max)
        if y_hi < y_lo:
            continue
        r_, g_, b_ = y_avg + 1.402 * cr, y_avg - 0.344136 * cb - 0.714136 * cr, y_avg + 1.772 * cb
        OY = np.arange(y_lo, y_hi + 1e-9, 0.5)[:, None, None]
        OB = np.arange(-100, 100, 0.5)[None, :, None]
        OR = np.arange(-100, 100, 0.5)[None, None, :]
        r_off, g_off, b_off = OY + 1.402 * OR, OY - 0.344136 * OB - 0.714136 * OR, OY + 1.772 * OB
        ok = ((r_off >= -128 - lo(r_)) & (r_off <= 127 - hi(r_)) &
              (g_off >= -128 - lo(g_)) & (g_off <= 127 - hi(g_)) &
              (b_off >= -128 - lo(b_)) & (b_off <= 127 - hi(b_)))
        if not ok.any():
            continue
        idx = np.argwhere(ok)
        oy, ob, orr = OY.ravel()[idx[:, 0]], OB.ravel()[idx[:, 1]], OR.ravel()[idx[:, 2]]
        dist = (ob - neutral_b) ** 2 + (orr - neutral_r) ** 2
        sel = dist <= dist.min() + 1e-9
        return max(oy[sel].max() - 3, oy[sel].min()), ob[sel][0], orr[sel][0]

    y_lo, y_hi = -128 - np.percentile(y_min, 0.5), 127 - np.percentile(y_max, 99.5)
    return (y_hi - 3 if y_hi - 3 >= y_lo else (y_lo + y_hi) / 2), neutral_b, neutral_r


def splice_bits(prefix, stream, start_bit, end_bit):
    """Append stream[start_bit:end_bit] to a BitWriter's pending bits, pad, and byte-stuff."""
    raw = stream[start_bit >> 3:(end_bit + 7) >> 3]
    n = end_bit - start_bit
    value = int.from_bytes(raw, 'big') >> (len(raw) * 8 - (end_bit - (start_bit & ~7)))
    value &= (1 << n) - 1
    total, nbits = (prefix.acc << n) | value, prefix.n + n
    pad = -nbits % 8
    total, nbits = (total << pad) | ((1 << pad) - 1), nbits + pad
    entropy = bytes(prefix.out) + total.to_bytes(nbits // 8, 'big')
    return entropy.replace(b'\xff', b'\xff\x00')


def recover_jpeg(src, dst, color_mode='auto'):
    data = open(src, 'rb').read()
    eoi = find_eoi(data)
    if eoi < 0:
        if len(data) < PAYMEN45_HEADER + 8192:
            raise RecoveryError('file is fully encrypted (smaller than ~100 KB)')
        raise RecoveryError('no JPEG end-of-image marker found')

    sync = synchronise(data, eoi)
    if sync is None:
        raise RecoveryError('could not decode the intact data (custom Huffman tables or fully encrypted)')

    n_luma, blocks = sync['n_luma'], sync['blocks']
    y, cb, cr = cumulative_dc(sync['dcs'], n_luma)
    row, first, luma_sampling, width, mcu_h = detect_geometry(y, sync['layout'])
    total = len(sync['positions'])
    rows = (total - first) // row
    if rows < 2:
        raise RecoveryError('not enough intact image rows')

    qy, qc = estimate_tables(y, sync['layout'], width)
    oy, ob, orr = estimate_offsets(y[first:], None if cb is None else cb[first:],
                                   None if cr is None else cr[first:], qy[0], qc[0], color_mode)
    dc_shift = (oy * 8 / qy[0], ob * 8 / qc[0], orr * 8 / qc[0])

    # Re-encode the first output MCU with absolute DC values, copy the rest bit-exact.
    stream, positions = sync['stream'], sync['positions']
    last = first + rows * row
    _, _, _, coefs, _ = decode(stream, int(positions[first]), blocks, want={0}, limit=1)
    writer, seen = BW(), set()
    for block, comp in zip(coefs[0], blocks):
        if comp in seen:
            enc_block(writer, block, block[0], comp)
            continue
        seen.add(comp)
        rel = (y[first, 0], cb[first] if cb is not None else 0, cr[first] if cr is not None else 0)[comp]
        enc_block(writer, block, max(-2047, min(2047, int(round(rel + dc_shift[comp])))), comp)

    start_bit = int(positions[first + 1]) if first + 1 < total else sync['end']
    end_bit = int(positions[last]) if last < total else sync['end']
    entropy = splice_bits(writer, stream, start_bit, end_bit)
    ncomp = 1 if sync['layout'] == 'gray' else 3
    with open(dst, 'wb') as f:
        f.write(build_header(width, rows * mcu_h, luma_sampling, qy, qc, ncomp) + entropy + b'\xff\xd9')
    return f"{width}x{rows * mcu_h}, {sync['layout']}, intact data from byte {sync['start']}"


# --------------------------------------------------------------------------- AVI

def riff_chunk(cid, payload):
    return cid + struct.pack('<I', len(payload)) + payload + (b'\0' if len(payload) & 1 else b'')


def riff_list(kind, payload):
    return b'LIST' + struct.pack('<I', len(payload) + 4) + kind + payload


def build_avi(frames, keyframes, width, height, fourcc, fps=25):
    n, biggest = len(frames), max(len(f) for f in frames)
    avih = struct.pack('<IIIIIIIIII', int(1e6 / fps), 0, 0, 0x10, n, 0, 1, biggest, width, height) + b'\0' * 16
    strh = b'vids' + fourcc + struct.pack('<IHHIIIIIIIIhhhh', 0, 0, 0, 0, 1, fps, 0, n, biggest, 0xFFFFFFFF, 0, 0, 0, width, height)
    strf = struct.pack('<IiiHH4sIiiII', 40, width, height, 1, 24, fourcc, width * height * 3, 0, 0, 0, 0)
    hdrl = riff_list(b'hdrl', riff_chunk(b'avih', avih) + riff_list(b'strl', riff_chunk(b'strh', strh) + riff_chunk(b'strf', strf)))
    movi, index, offset = bytearray(), bytearray(), 4
    for frame, key in zip(frames, keyframes):
        chunk = riff_chunk(b'00dc', frame)
        index += b'00dc' + struct.pack('<III', 0x10 if key else 0, offset, len(frame))
        movi += chunk
        offset += len(chunk)
    body = b'AVI ' + hdrl + riff_list(b'movi', bytes(movi)) + riff_chunk(b'idx1', bytes(index))
    return b'RIFF' + struct.pack('<I', len(body)) + body


def extract_avi_frames(data, encrypted_end):
    pos = data.rfind(b'idx1')
    if pos < 0:
        return None
    size = struct.unpack('<I', data[pos + 4:pos + 8])[0]
    entries = [struct.unpack('<4sIII', data[pos + 8 + 16 * k:pos + 24 + 16 * k]) for k in range(size // 16)]
    video = [e for e in entries if e[0][2:4] in (b'dc', b'db')]

    # Calibrate the 'movi' base offset by matching an intact chunk against the index.
    base, p = None, encrypted_end
    while base is None:
        hits = [x for x in (data.find(b'00dc', p), data.find(b'00db', p)) if x >= 0]
        if not hits:
            return None
        p = min(hits)
        chunk_size = struct.unpack('<I', data[p + 4:p + 8])[0]
        for cid, _, off, sz in video:
            if sz == chunk_size and cid == data[p:p + 4]:
                base = p - off
                break
        p += 4

    frames, keys, started = [], [], False
    for _, flags, off, sz in video:
        start = base + off + 8
        if start < encrypted_end or (not started and not flags & 0x10):
            continue
        started = True
        frames.append(data[start:start + sz])
        keys.append(bool(flags & 0x10))
    return frames, keys


def recover_avi(src, dst_base):
    data = open(src, 'rb').read()
    result = extract_avi_frames(data, PAYMEN45_HEADER if len(data) > PAYMEN45_HEADER else 0)
    if not result or not result[0]:
        raise RecoveryError('no AVI index or intact keyframe found')
    frames, keys = result

    ffmpeg = shutil.which('ffmpeg')
    codec, width, height = b'MP42', 640, 480
    if ffmpeg:
        best = None
        probe = dst_base + '.probe.avi'
        for fourcc in (b'MP42', b'DIV3', b'MP43', b'WMV1', b'WMV2', b'XVID', b'DX50', b'MJPG'):
            for w, h in ((640, 480), (800, 600), (720, 576), (1024, 768), (512, 384), (352, 288), (720, 480), (1280, 720)):
                open(probe, 'wb').write(build_avi(frames[:3], keys[:3], w, h, fourcc))
                r = subprocess.run([ffmpeg, '-v', 'error', '-i', probe, '-f', 'null', '-'], capture_output=True, text=True)
                errors = len(r.stderr.strip().splitlines()) if r.stderr.strip() else 0
                if r.returncode == 0 and (best is None or errors < best[0]):
                    best = (errors, fourcc, w, h)
                if best and best[0] == 0:
                    break
            if best and best[0] == 0:
                break
        os.remove(probe)
        if best:
            _, codec, width, height = best

    out = dst_base + '.avi'
    open(out, 'wb').write(build_avi(frames, keys, width, height, codec))
    msg = f'{len(frames)} frames, {codec.decode()} {width}x{height}'
    if ffmpeg:
        subprocess.run([ffmpeg, '-v', 'error', '-y', '-i', out, '-c:v', 'libx264', '-preset', 'veryfast',
                        '-crf', '16', '-pix_fmt', 'yuv420p', dst_base + '.mp4'])
        msg += ', mp4 exported'
    else:
        msg += ' (ffmpeg not found: codec not verified, try VLC)'
    return msg


# --------------------------------------------------------------------------- CLI

def file_kind(path):
    exts = os.path.basename(path).lower().split('.')[1:]
    if any(e in ('jpg', 'jpeg', 'jpe') for e in exts):
        return 'jpeg'
    if 'avi' in exts:
        return 'avi'
    return None


def output_name(path):
    parts = os.path.basename(path).split('.')
    for i, p in enumerate(parts[1:], 1):
        if p.lower() in ('jpg', 'jpeg', 'jpe', 'avi'):
            return '.'.join(parts[:i])
    return parts[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description='Recover JPEG photos and AVI videos partially encrypted by ransomware.')
    ap.add_argument('paths', nargs='+', help='a folder, or one or more encrypted files')
    ap.add_argument('-o', '--output', help='output folder (default: <folder>_recovered)')
    ap.add_argument('--color', choices=('auto', 'photo', 'dark'), default='auto',
                    help="colour estimation: 'photo' for camera pictures, 'dark' for screenshots/ultrasound")
    args = ap.parse_args(argv)

    if len(args.paths) == 1 and os.path.isdir(args.paths[0]):
        root = os.path.abspath(args.paths[0])
        out_root = args.output or root.rstrip('\\/') + '_recovered'
        files = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs]
    else:
        root = os.getcwd()
        out_root = args.output or os.path.join(root, 'recovered')
        files = [os.path.abspath(p) for p in args.paths]
    files = sorted(f for f in files if file_kind(f) and not f.startswith(os.path.abspath(out_root)))

    print(f'{len(files)} candidate file(s). Output: {out_root}\n')
    report, recovered, t0 = [], 0, time.time()
    for i, path in enumerate(files, 1):
        rel = os.path.relpath(os.path.dirname(path), root) if os.path.isdir(args.paths[0]) else '.'
        out_dir = os.path.normpath(os.path.join(out_root, rel))
        os.makedirs(out_dir, exist_ok=True)
        base = os.path.join(out_dir, output_name(path))
        t = time.time()
        try:
            if file_kind(path) == 'jpeg':
                msg = recover_jpeg(path, base + '.jpg', args.color)
            else:
                msg = recover_avi(path, base)
            status = 'OK    '
            recovered += 1
        except RecoveryError as e:
            status, msg = 'FAILED', str(e)
        except Exception as e:  # keep going on unexpected input
            status, msg = 'ERROR ', repr(e)
        line = f'[{i}/{len(files)}] {status} {os.path.basename(path)} -> {msg} ({time.time() - t:.1f}s)'
        print(line)
        report.append(line)

    os.makedirs(out_root, exist_ok=True)
    report_path = os.path.join(out_root, 'report.txt')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    print(f'\nDone: {recovered}/{len(files)} recovered in {time.time() - t0:.0f}s. Report: {report_path}')
    return 0 if recovered else 1


if __name__ == '__main__':
    sys.exit(main())
