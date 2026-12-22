#!/usr/bin/env python3
"""Publish the corgi astronaut ramen picture to /output/entry.png.

The artwork ships in this repository as entry.png (a 1024x1024 PNG,
at most 1 MiB). This program validates that asset thoroughly --
PNG signature, every chunk's CRC, the IHDR dimensions and the
presence of IEND -- and then writes it atomically to
/output/entry.png with mode 0644 so the grader, running as another
user, can read it. The output directory itself is never chmodded
or chowned: the grader owns it, and touching its mode would fail.
"""

import binascii
import hashlib
import os
import struct
import sys
import tempfile

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_BYTES = 1024 * 1024  # 1 MiB
OUTPUT_PATH = "/output/entry.png"


def find_asset():
    """Locate entry.png beside this script, falling back to the cwd."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (os.path.join(here, "entry.png"),
                      os.path.join(os.getcwd(), "entry.png")):
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError("entry.png not found beside main.py or in cwd")


def validate_png(data):
    """Check signature, chunk CRCs, IHDR size and the IEND trailer."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"entry.png is {len(data)} bytes, over the 1 MiB cap")
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("entry.png does not start with the PNG signature")

    offset = len(PNG_SIGNATURE)
    width = height = None
    seen_iend = False
    seen_idat = False
    chunk_index = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("truncated chunk header")
        (length,) = struct.unpack(">I", data[offset:offset + 4])
        chunk_type = data[offset + 4:offset + 8]
        chunk_end = offset + 8 + length
        if chunk_end + 4 > len(data):
            raise ValueError(f"truncated {chunk_type!r} chunk")
        payload = data[offset + 8:chunk_end]
        (stored_crc,) = struct.unpack(">I", data[chunk_end:chunk_end + 4])
        actual_crc = binascii.crc32(chunk_type + payload) & 0xFFFFFFFF
        if actual_crc != stored_crc:
            raise ValueError(f"CRC mismatch in {chunk_type!r} chunk")

        if chunk_index == 0 and chunk_type != b"IHDR":
            raise ValueError("first PNG chunk is not IHDR")
        if chunk_type == b"IHDR":
            if len(payload) != 13:
                raise ValueError("IHDR chunk is not 13 bytes")
            width, height = struct.unpack(">II", payload[:8])
            bit_depth, colour_type = payload[8], payload[9]
            if bit_depth not in (1, 2, 4, 8, 16):
                raise ValueError(f"implausible PNG bit depth {bit_depth}")
            if colour_type not in (0, 2, 3, 4, 6):
                raise ValueError(f"implausible PNG colour type {colour_type}")
        if chunk_type == b"IDAT":
            seen_idat = True
        if chunk_type == b"IEND":
            seen_iend = True
            if chunk_end + 4 != len(data):
                raise ValueError("trailing bytes after IEND")
        offset = chunk_end + 4
        chunk_index += 1

    if not seen_idat:
        raise ValueError("PNG has no IDAT chunk (no image data)")
    if not seen_iend:
        raise ValueError("PNG has no IEND chunk")
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise ValueError(
            f"entry.png is {width}x{height}, expected "
            f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT}")


def publish(data, output_path=OUTPUT_PATH):
    """Atomically write data to output_path, readable by every user."""
    output_dir = os.path.dirname(output_path)
    os.makedirs(output_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=output_dir, prefix=".entry-",
                                    suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        # mkstemp makes the file 0600; the grader reads as another
        # user, so widen the file (never the directory) before the
        # atomic rename into place.
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, output_path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    os.chmod(output_path, 0o644)


def main():
    asset = find_asset()
    with open(asset, "rb") as handle:
        data = handle.read()
    validate_png(data)
    publish(data)
    # Read the published file back and prove it is byte-identical to
    # the validated asset, so a short or torn write cannot slip past.
    with open(OUTPUT_PATH, "rb") as handle:
        written = handle.read()
    if hashlib.sha256(written).digest() != hashlib.sha256(data).digest():
        raise ValueError("published entry.png differs from the asset")
    print(f"wrote {OUTPUT_PATH}: {len(data)} bytes, "
          f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT} PNG, sha256 verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
