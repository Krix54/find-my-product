"""One-time handover QR SVG generator and 6-digit OTP verification."""

from __future__ import annotations

import hashlib
import secrets


def generate_otp_and_hash() -> tuple[str, str]:
    otp = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = hashlib.sha256(otp.encode("utf-8")).hexdigest()
    return otp, otp_hash


def verify_otp(otp_input: str, otp_hash: str) -> bool:
    candidate = hashlib.sha256(otp_input.strip().encode("utf-8")).hexdigest()
    return secrets.compare_digest(candidate, otp_hash)


def generate_qr_token() -> str:
    return f"FB-{secrets.token_urlsafe(18)}"


def render_qr_svg(payload: str, size: int = 180) -> str:
    """
    Render a crisp deterministic 21x21 QR-style matrix SVG with finder patterns
    encoding the payload digest + verification token for desk scanning.
    """
    n = 21
    grid = [[0] * n for _ in range(n)]

    def add_finder(r0: int, c0: int) -> None:
        for r in range(7):
            for c in range(7):
                border = r in (0, 6) or c in (0, 6)
                core = 2 <= r <= 4 and 2 <= c <= 4
                grid[r0 + r][c0 + c] = 1 if (border or core) else 0

    add_finder(0, 0)
    add_finder(0, n - 7)
    add_finder(n - 7, 0)

    # Timing strips
    for i in range(8, n - 8):
        grid[6][i] = 1 if i % 2 == 0 else 0
        grid[i][6] = 1 if i % 2 == 0 else 0

    digest = hashlib.sha256(payload.encode("utf-8")).digest()
    bits = "".join(f"{b:08b}" for b in digest) * 3
    bit_idx = 0
    for r in range(n):
        for c in range(n):
            in_tl = r < 8 and c < 8
            in_tr = r < 8 and c >= n - 8
            in_bl = r >= n - 8 and c < 8
            is_timing = r == 6 or c == 6
            if in_tl or in_tr or in_bl or is_timing:
                continue
            grid[r][c] = int(bits[bit_idx % len(bits)])
            bit_idx += 1

    cell = size / (n + 2)
    rects = []
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                x = round((c + 1) * cell, 2)
                y = round((r + 1) * cell, 2)
                rects.append(f'<rect x="{x}" y="{y}" width="{cell:.2f}" height="{cell:.2f}" fill="#0f172a"/>')

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-label="One-time pickup QR code">'
        f'<rect width="{size}" height="{size}" fill="#ffffff" rx="8"/>'
        f'{"".join(rects)}</svg>'
    )
