"""威龍 WCU_MY32 的通訊格式：加解密，以及位元組與封包之間的轉換。

協定內容取自開源專案 cstimer 的 moyu32cube.js（GPLv3），完整說明在 specs/03-即時連線.md。
陀螺儀封包的格式取自 poliva/smartcube-web-bluetooth 的 moyu32.ts（MIT），已用真方塊證實，見 specs/15-記錄拿法.md。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from Crypto.Cipher import AES

from core.cube import Cube

NOTIFY_UUID = "0783b03e-7735-b5a0-1760-a305d2795cb1"     # 方塊 → 電腦
WRITE_UUID = "0783b03e-7735-b5a0-1760-a305d2795cb2"      # 電腦 → 方塊
INFO, STATUS, BATTERY, TURN, GYRO = 161, 163, 164, 165, 171

_BASE_KEY = bytes([21, 119, 58, 92, 103, 14, 45, 31, 23, 103, 42, 19, 155, 103, 82, 87])
_BASE_IV = bytes([17, 35, 38, 37, 134, 42, 44, 59, 85, 6, 127, 49, 126, 103, 33, 87])
_FACES = "FBUDLR"            # 這款方塊給各面的編號順序
_BLOCK = 16                  # AES 一次處理 16 位元組
_LENGTH_TOLERANCE = 0.01     # 四元數的長度應該是 1，相差更多就不是方向


@dataclass(frozen=True)
class StatusPacket:
    turn_count: int          # 0～255 循環
    facelets: str


@dataclass(frozen=True)
class BatteryPacket:
    percent: int


@dataclass(frozen=True)
class TurnPacket:
    turn_count: int
    recent: tuple[tuple[str, float], ...]     # 最近 5 步（步法、與前一步間隔的秒數），由舊到新


@dataclass(frozen=True)
class OrientationPacket:
    """中心塊的方向，長度為 1 的四元數。"""
    w: float
    x: float
    y: float
    z: float


class MoyuCipher:
    """每顆方塊的金鑰不同，由它的 MAC 位址推導。"""

    def __init__(self, mac: str):
        if not re.fullmatch(r"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}", mac):
            raise ValueError(f"MAC 格式不對：{mac!r}")
        reversed_mac = bytes(int(part, 16) for part in reversed(mac.split(":")))
        self._iv = _mix(_BASE_IV, reversed_mac)
        self._aes = AES.new(_mix(_BASE_KEY, reversed_mac), AES.MODE_ECB)

    def decrypt(self, data: bytes) -> bytes:
        """先解最後 16 位元組，再解最前 16 位元組。封包是 20 位元組，兩段會重疊，順序不能換。"""
        result = bytearray(_require_block(data))
        for start in (len(result) - _BLOCK, 0) if len(result) > _BLOCK else (0,):
            block = self._aes.decrypt(bytes(result[start:start + _BLOCK]))
            result[start:start + _BLOCK] = self._xor_iv(block)
        return bytes(result)

    def encrypt(self, data: bytes) -> bytes:
        """decrypt 的反向，所以兩段的順序也相反。"""
        result = bytearray(_require_block(data))
        for start in (0, len(result) - _BLOCK) if len(result) > _BLOCK else (0,):
            block = self._xor_iv(bytes(result[start:start + _BLOCK]))
            result[start:start + _BLOCK] = self._aes.encrypt(block)
        return bytes(result)

    def _xor_iv(self, block: bytes) -> bytes:
        return bytes(value ^ mask for value, mask in zip(block, self._iv))


def mac_from_name(name: str) -> str | None:
    """WCU_MY32_A684 → CF:30:16:00:A6:84，拿不到真正 MAC 時的備案。"""
    match = re.fullmatch(r"WCU_MY32_([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})", name)
    return f"CF:30:16:00:{match[1]}:{match[2]}".upper() if match else None


def request(cipher: MoyuCipher, kind: int) -> bytes:
    """要求方塊回報某種資料的指令。"""
    return cipher.encrypt(bytes([kind]) + bytes(19))


def parse_packet(data: bytes) -> StatusPacket | BatteryPacket | TurnPacket | OrientationPacket | None:
    """解析解密後的封包。用不到的種類（例如方塊資訊）回傳 None；內容不合理丟出 ValueError。"""
    bits = "".join(f"{byte:08b}" for byte in data)

    def number(start: int, length: int) -> int:
        return int(bits[start:start + length], 2)

    if data[0] == STATUS:
        return StatusPacket(number(152, 8), _parse_facelets([number(8 + i * 3, 3) for i in range(48)]))
    if data[0] == BATTERY:
        return BatteryPacket(number(8, 8))
    if data[0] == TURN:
        newest_first = [
            (_parse_turn(number(96 + i * 5, 5)), number(8 + i * 16, 16) / 1000) for i in range(5)]
        return TurnPacket(number(88, 8), tuple(reversed(newest_first)))
    if data[0] == GYRO:
        return _parse_orientation(data)
    return None


def _parse_orientation(data: bytes) -> OrientationPacket:
    """第 1～16 位元組是 4 個有號 32 位元整數（低位在前），除以 2^30 得到 w、x、y、z。"""
    if len(data) < 17:
        raise ValueError("方向封包太短")
    values = [int.from_bytes(data[i:i + 4], "little", signed=True) / 2**30 for i in (1, 5, 9, 13)]
    if abs(math.hypot(*values) - 1) > _LENGTH_TOLERANCE:
        raise ValueError("方向的長度不是 1")
    return OrientationPacket(*values)


def _parse_turn(code: int) -> str:
    if code >= 12:
        raise ValueError(f"沒有這種轉動代碼：{code}")
    return _FACES[code >> 1] + ("'" if code & 1 else "")


def _parse_facelets(colors: list[int]) -> str:
    """封包每面只有 8 格，因為中心固定不動；補上中心，並換成標準的面順序。"""
    if max(colors) >= len(_FACES):
        raise ValueError("沒有這種顏色代碼")
    faces = {}
    for index, face in enumerate(_FACES):
        around = "".join(_FACES[color] for color in colors[index * 8:index * 8 + 8])
        faces[face] = around[:4] + face + around[4:]
    return Cube("".join(faces[face] for face in "URFDLB")).facelets()     # 由 Cube 檢查顏色數量


def _mix(base: bytes, reversed_mac: bytes) -> bytes:
    return bytes((value + extra) % 255 for value, extra in zip(base, reversed_mac)) + base[6:]


def _require_block(data: bytes) -> bytes:
    if len(data) < _BLOCK:
        raise ValueError("封包太短")
    return data
