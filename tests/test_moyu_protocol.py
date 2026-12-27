import os

import pytest

from core.cube import SOLVED_FACELETS, Cube, parse_turn
from sources.moyu_protocol import (
    BatteryPacket, MoyuCipher, OrientationPacket, StatusPacket, TurnPacket, mac_from_name, parse_packet, request)
from tests.moyu_packets import MAC, battery_packet, encrypt_bits, orientation_packet, status_packet, turn_packet


def parse(encrypted):
    return parse_packet(MoyuCipher(MAC).decrypt(encrypted))


def scrambled():
    cube = Cube()
    for notation in ("R", "U'", "F", "L", "D", "B'"):
        cube.turn(parse_turn(notation))
    return cube.facelets()


@pytest.mark.parametrize("size", [16, 20])
def test_encryption_round_trip(size):
    data = os.urandom(size)
    cipher = MoyuCipher(MAC)
    assert cipher.decrypt(cipher.encrypt(data)) == data
    assert cipher.encrypt(data) != MoyuCipher("CF:30:16:00:A6:85").encrypt(data)


@pytest.mark.parametrize("bad", ["", "CF:30:16", "CF:30:16:00:A6:84:00", "CF:30:16:00:A6:ZZ"])
def test_bad_mac_rejected(bad):
    with pytest.raises(ValueError):
        MoyuCipher(bad)


def test_mac_from_name():
    assert mac_from_name("WCU_MY32_a684") == MAC
    assert mac_from_name("WCU_MY32") is None


@pytest.mark.parametrize("facelets", [SOLVED_FACELETS, scrambled()])
def test_status(facelets):
    assert parse(status_packet(200, facelets)) == StatusPacket(200, facelets)


def test_battery():
    assert parse(battery_packet(87)) == BatteryPacket(87)


def test_turns_are_listed_oldest_first():
    packet = parse(turn_packet(9, ["F'", "U", "R", "L", "B'"], [1200, 150, 300, 40, 50]))
    assert packet == TurnPacket(9, (("B'", 0.05), ("L", 0.04), ("R", 0.3), ("U", 0.15), ("F'", 1.2)))


def test_orientation_measured_on_a_real_cube():
    packet = parse_packet(bytes.fromhex("abbed2db004e3c543580455423997ec401000000"))
    assert isinstance(packet, OrientationPacket)
    assert (packet.w, packet.x, packet.y, packet.z) == pytest.approx((0.0134, 0.8333, 0.552, 0.0276), abs=0.0001)


def test_orientation_can_be_negative():
    assert parse_packet(bytes.fromhex("ab" + "000000e0" * 3 + "00000020")) == OrientationPacket(-0.5, -0.5, -0.5, 0.5)
    packet = parse(orientation_packet(0, -0.6, 0.8, 0))
    assert (packet.w, packet.x, packet.y, packet.z) == pytest.approx((0, -0.6, 0.8, 0))


@pytest.mark.parametrize("length, is_valid", [(0, False), (0.989, False), (0.991, True), (1.009, True), (1.011, False)])
def test_orientation_length_must_be_near_1(length, is_valid):
    data = orientation_packet(0, length, 0, 0)
    if is_valid:
        assert parse(data).x == pytest.approx(length)
    else:
        with pytest.raises(ValueError):
            parse(data)


def test_short_orientation_rejected():
    data = bytes.fromhex("ab" + "00000040" + "00000000" * 3)          # 少掉的位元組是 0，長度仍然是 1
    assert parse_packet(data) == OrientationPacket(1, 0, 0, 0)
    with pytest.raises(ValueError):
        parse_packet(data[:16])


def test_unknown_packet_is_ignored():
    assert parse(encrypt_bits(f"{99:08b}")) is None


@pytest.mark.parametrize("bits", [
    f"{165:08b}" + "0" * 80 + f"{1:08b}" + f"{13:05b}",       # 沒有這種轉動
    f"{163:08b}" + "0" * 144,                                 # 整顆同色
    f"{163:08b}" + "1" * 144,                                 # 沒有這種顏色
])
def test_impossible_content_rejected(bits):
    with pytest.raises(ValueError):
        parse(encrypt_bits(bits))


def test_short_data_rejected():
    with pytest.raises(ValueError):
        MoyuCipher(MAC).decrypt(b"123")


def test_request_format():
    assert MoyuCipher(MAC).decrypt(request(MoyuCipher(MAC), 163)) == bytes([163]) + bytes(19)
