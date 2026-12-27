"""照協定造假封包。只給測試使用，刻意不共用正式程式的解析，才能互相檢查。"""
import struct

from sources.moyu_protocol import MoyuCipher

MAC = "CF:30:16:00:A6:84"
FACES = "FBUDLR"


def encrypt_bits(bits, mac=MAC):
    bits = bits.ljust(160, "0")
    return MoyuCipher(mac).encrypt(bytes(int(bits[i:i + 8], 2) for i in range(0, 160, 8)))


def status_packet(count, facelets, mac=MAC):
    faces = {face: facelets[i * 9:i * 9 + 9] for i, face in enumerate("URFDLB")}
    colors = "".join(faces[face][:4] + faces[face][5:] for face in FACES)
    return encrypt_bits(f"{163:08b}" + "".join(f"{FACES.index(c):03b}" for c in colors) + f"{count:08b}", mac)


def battery_packet(percent, mac=MAC):
    return encrypt_bits(f"{164:08b}{percent:08b}", mac)


def orientation_packet(w, x, y, z, mac=MAC):
    return MoyuCipher(mac).encrypt(struct.pack("<B4i3x", 171, *(round(value * 2**30) for value in (w, x, y, z))))


def turn_packet(count, newest_first, gaps_ms, mac=MAC):
    newest_first = (list(newest_first) + ["U"] * 5)[:5]
    gaps_ms = (list(gaps_ms) + [0] * 5)[:5]
    codes = [FACES.index(turn[0]) * 2 + turn.endswith("'") for turn in newest_first]
    return encrypt_bits(f"{165:08b}" + "".join(f"{gap:016b}" for gap in gaps_ms) + f"{count:08b}"
                        + "".join(f"{code:05b}" for code in codes), mac)
