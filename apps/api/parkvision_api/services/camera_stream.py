"""One bounded network observation per tick to avoid buffering stale frames."""

import http.client
import json
import re
from io import BytesIO
from ipaddress import IPv4Address, ip_network
from time import monotonic
from urllib.parse import urlsplit

from fastapi import HTTPException

LAN = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
LIMIT = 4 * 1024**2


def approved(settings, url, kind):
    # No DNS, redirects, URL credentials, tokens or user-selectable subpaths.
    if (
        url in settings.camera_urls
        and len(url) <= 512
        and re.fullmatch(
            r"https?://[0-9.]+(?::[1-9][0-9]{0,4})?/[A-Za-z0-9_./~-]*", url
        )
        and ".." not in url
    ):
        try:
            parts = urlsplit(url)
            addr = IPv4Address(parts.hostname)
            if (parts.port or 80) and any(addr in block for block in LAN):
                return parts
        except ValueError:
            pass
    raise HTTPException(
        403, "Camera endpoint not authorized. Use an approved LAN camera URL."
    )


def read_jpeg(connection, path, headers):
    deadline = monotonic() + 6
    connection.request("GET", path, headers=headers)
    with connection.getresponse() as response:
        if response.status != 200 or response.headers.get_content_type() not in {
            "image/jpeg",
            "multipart/x-mixed-replace",
        }:
            raise ValueError("Unexpected camera response")
        data = bytearray()
        start = -1
        while len(data) < LIMIT and monotonic() < deadline:
            cursor = max(0, len(data) - 1)
            chunk = response.read1(min(16384, LIMIT - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if start < 0:
                start = data.find(b"\xff\xd8", cursor)
                if start < 0 and len(data) > 32768:
                    break
            if start >= 0:
                end = data.find(b"\xff\xd9", max(cursor, start + 2))
                if end >= 0:
                    return bytes(data[start : end + 2])
    raise ValueError("No complete JPEG")


def network_frame(settings, url, kind):
    import cv2
    import numpy as np
    from PIL import Image

    parts = approved(settings, url, kind)
    secure = parts.scheme == "https"
    factory = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    headers = {}
    if secure and settings.camera_auth_file:
        auth = json.loads(settings.camera_auth_file.read_text(encoding="utf8")).get(url)
        if auth:
            headers["Authorization"] = auth
    conn = factory(parts.hostname, parts.port, timeout=4)
    try:
        data = read_jpeg(conn, parts.path, headers)
    finally:
        conn.close()
    with Image.open(BytesIO(data), formats=["JPEG"]) as image:
        if max(image.size) > 4096 or image.width * image.height > 8294400:
            raise ValueError("Camera resolution too high")
    frame = cv2.imdecode(
        np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    )
    if frame is None:
        raise ValueError("Camera decode failed")
    return frame
