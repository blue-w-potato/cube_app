"""用假的藍牙套件檢查連線流程。假方塊和真的一樣：金鑰不對的指令，它聽不懂就不回應。"""
import asyncio
import time
from types import SimpleNamespace

import pytest
from bleak.exc import BleakError

from core.cube import SOLVED_FACELETS
from core.cube_source import Connection
from sources import bluetooth_cube
from sources.bluetooth_cube import BluetoothCube, candidate_macs
from sources.moyu_protocol import MoyuCipher
from tests.moyu_packets import MAC, battery_packet, orientation_packet, status_packet, turn_packet


class Device:
    def __init__(self, name="WCU_MY32_A684", address=MAC):
        self.name, self.address = name, address


class Advertisement:
    def __init__(self, mac=None):
        data = bytes(int(part, 16) for part in reversed(mac.split(":"))) if mac else b""
        self.manufacturer_data = {0: b"\x01" + data}


class FakeBluetooth:
    """同時扮演 BleakScanner 與 BleakClient，並記錄發生過的事。"""

    def __init__(self):
        self.device, self.advertisement, self.misses = Device(), Advertisement(), 0
        self.clients, self.turn_count, self.answers_state = [], 0, True
        self.accepts_response = True

    async def find_device_by_filter(self, matches, timeout):
        await asyncio.sleep(0.005)
        if self.misses:
            self.misses -= 1
            return None
        return self.device if matches(self.device, self.advertisement) else None

    def connect(self, device, disconnected_callback):
        self.clients.append(FakeClient(self, disconnected_callback))
        return self.clients[-1]


class FakeClient:
    def __init__(self, bluetooth, on_disconnect):
        self.bluetooth, self.on_disconnect, self.requests = bluetooth, on_disconnect, []
        self.is_open, self.fails_to_close = False, False

    async def __aenter__(self):
        self.is_open, self.loop = True, asyncio.get_running_loop()
        return self

    async def __aexit__(self, *_):
        self.is_open = False
        if self.fails_to_close:
            raise BleakError("關閉失敗")

    async def start_notify(self, _uuid, callback):
        self.callback = callback

    async def write_gatt_char(self, _uuid, data, response):
        if response and not self.bluetooth.accepts_response:
            raise BleakError("不支援")
        plain = MoyuCipher(MAC).decrypt(data)
        if any(plain[1:]):
            return
        self.requests.append(plain[0])
        if plain[0] == 163 and self.bluetooth.answers_state:
            self.callback(None, status_packet(self.bluetooth.turn_count, SOLVED_FACELETS))
        elif plain[0] == 164:
            self.callback(None, battery_packet(88))

    def send(self, packet):
        self.loop.call_soon_threadsafe(self.callback, None, bytearray(packet))

    def drop(self):
        self.loop.call_soon_threadsafe(self.on_disconnect, self)


class Recorder:
    def __init__(self):
        self.connections, self.messages, self.states, self.turns, self.batteries = [], [], [], [], []
        self.times, self.orientations = [], []

    def on_connection(self, connection, message):
        self.connections.append(connection)
        self.messages.append(message)

    def on_state(self, facelets):
        self.states.append(facelets)

    def on_turn(self, notation, seconds):
        self.turns.append(notation)
        self.times.append(seconds)

    def on_orientation(self, orientation):
        self.orientations.append(orientation)

    def on_battery(self, percent):
        self.batteries.append(percent)


@pytest.fixture
def bluetooth(monkeypatch):
    fake = FakeBluetooth()
    monkeypatch.setattr(bluetooth_cube, "BleakScanner", fake)
    monkeypatch.setattr(bluetooth_cube, "BleakClient", fake.connect)
    return fake


@pytest.fixture
def cube():
    cube = BluetoothCube(retry_seconds=0.02, reply_seconds=0.08)
    yield cube
    cube.stop()


def wait_for(condition):
    deadline = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < deadline, "等太久"
        time.sleep(0.005)


def connect(cube):
    recorder = Recorder()
    cube.start(recorder)
    wait_for(lambda: Connection.CONNECTED in recorder.connections)
    return recorder


def test_candidate_macs_are_ordered_and_unique():
    other = "11:22:33:44:55:66"
    assert candidate_macs(Device(), Advertisement(other)) == [other, MAC]
    assert candidate_macs(Device(address="6F1B2C3D-0000"), Advertisement()) == [MAC]
    assert candidate_macs(Device("別的", "6F1B2C3D-0000"), Advertisement()) == []


def test_connects_and_reports_everything(bluetooth, cube):
    recorder = connect(cube)
    assert recorder.connections == [Connection.SEARCHING, Connection.CONNECTING, Connection.CONNECTED]
    assert recorder.states == [SOLVED_FACELETS]
    bluetooth.clients[0].send(turn_packet(1, ["R"], [100]))
    bluetooth.clients[0].send(turn_packet(2, ["U'", "R"], [250, 100]))
    wait_for(lambda: recorder.turns == ["R", "U'"] and recorder.batteries == [88])


def test_keeps_searching_and_says_what_to_do(bluetooth, cube):
    bluetooth.misses = 2
    recorder = connect(cube)
    assert sum("找不到方塊" in message for message in recorder.messages) == 2


def test_tries_the_next_mac_when_the_cube_does_not_answer(bluetooth, cube):
    bluetooth.advertisement = Advertisement("11:22:33:44:55:66")
    assert connect(cube).states == [SOLVED_FACELETS]


def test_no_answer_is_reported_and_retried(bluetooth, cube):
    bluetooth.answers_state = False
    recorder = Recorder()
    cube.start(recorder)
    wait_for(lambda: len(bluetooth.clients) >= 2)
    assert any("沒有回應" in message for message in recorder.messages)
    assert not bluetooth.clients[0].is_open


def test_reconnects_and_synchronizes_again(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.turn_count = 40                       # 斷線期間轉了很多步
    bluetooth.clients[0].drop()
    wait_for(lambda: recorder.connections.count(Connection.CONNECTED) == 2)
    assert Connection.DISCONNECTED in recorder.connections and len(recorder.states) == 2
    bluetooth.clients[1].send(turn_packet(41, ["F"], [100]))
    wait_for(lambda: recorder.turns == ["F"])


def test_too_many_lost_turns_asks_the_cube_instead_of_guessing(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.turn_count = 20
    bluetooth.clients[0].send(turn_packet(20, ["R"], [100]))
    wait_for(lambda: len(recorder.states) == 2)
    assert recorder.turns == []
    bluetooth.clients[0].send(turn_packet(21, ["F"], [100]))
    wait_for(lambda: recorder.turns == ["F"])


def test_falls_back_to_writing_without_response(bluetooth, cube):
    bluetooth.accepts_response = False
    assert connect(cube).states == [SOLVED_FACELETS]


def test_request_state(bluetooth, cube):
    recorder = connect(cube)
    cube.request_state()
    wait_for(lambda: len(recorder.states) == 2)


def test_garbage_does_not_break_the_connection(bluetooth, cube):
    recorder = connect(cube)
    for garbage in (b"", b"123", bytes(20), b"\xff" * 20):
        bluetooth.clients[0].send(garbage)
    bluetooth.clients[0].send(turn_packet(1, ["R"], [100]))
    wait_for(lambda: recorder.turns == ["R"])


def test_stop_is_quick_and_disconnects(bluetooth, cube):
    connect(cube)
    started = time.monotonic()
    cube.stop()
    assert time.monotonic() - started < 1 and not bluetooth.clients[0].is_open
    cube.stop()                                     # 重複停止不出錯


def test_stop_while_searching_and_before_start(bluetooth, cube):
    cube.stop()
    cube.request_state()                            # 還沒連線時按重新同步也不出錯
    bluetooth.misses = 10_000
    cube.start(Recorder())
    cube.stop()


def test_stop_says_so_and_can_start_again(bluetooth, cube):
    recorder = connect(cube)
    cube.stop()
    assert (recorder.connections[-1], recorder.messages[-1]) == (Connection.IDLE, "")
    clients = len(bluetooth.clients)
    time.sleep(0.1)
    assert len(bluetooth.clients) == clients         # 不會自己重連
    assert connect(cube).states == [SOLVED_FACELETS]


@pytest.fixture
def impatient_cube():
    cube = BluetoothCube(retry_seconds=0.02, reply_seconds=0.08, give_up_seconds=0.3)
    yield cube
    cube.stop()


def test_gives_up_when_the_cube_is_not_found(bluetooth, impatient_cube):
    bluetooth.misses = 10_000
    recorder, started = Recorder(), time.monotonic()
    impatient_cube.start(recorder)
    wait_for(lambda: Connection.IDLE in recorder.connections)
    assert 0.25 < time.monotonic() - started < 1
    assert "已停止" in recorder.messages[-1] and "找不到方塊" in recorder.messages[-1]
    bluetooth.misses = 0
    assert connect(impatient_cube).states == [SOLVED_FACELETS]


def test_waits_again_after_losing_the_connection(bluetooth, impatient_cube):
    recorder = connect(impatient_cube)
    time.sleep(0.5)                                  # 連上之後不受逾時限制
    assert recorder.connections[-1] is Connection.CONNECTED
    bluetooth.misses, dropped = 10_000, time.monotonic()
    bluetooth.clients[0].drop()
    wait_for(lambda: Connection.IDLE in recorder.connections)
    assert time.monotonic() - dropped > 0.25


def test_default_patience_is_30_seconds():
    assert BluetoothCube()._give_up_seconds == 30


def test_gives_up_even_when_a_command_fails_while_disconnecting(bluetooth, impatient_cube):
    recorder = connect(impatient_cube)

    async def fail(*_, **__):
        raise BleakError("已斷線")
    bluetooth.misses, bluetooth.clients[0].write_gatt_char = 10_000, fail
    failed = time.monotonic()
    impatient_cube.request_state()
    wait_for(lambda: Connection.IDLE in recorder.connections)
    assert time.monotonic() - failed > 0.25 and "已停止" in recorder.messages[-1]


def test_stops_even_when_closing_the_connection_fails(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.clients[0].fails_to_close = True
    cube.stop()
    assert recorder.connections[-1] is Connection.IDLE and len(bluetooth.clients) == 1


def test_gives_up_even_when_closing_fails_at_that_moment(bluetooth, monkeypatch):
    """方塊一直不回應，時間到的那一刻關閉連線又出錯。"""
    bluetooth.answers_state = False
    connect_normally = bluetooth.connect

    def connect_badly(*arguments, **options):
        client = connect_normally(*arguments, **options)
        client.fails_to_close = True
        return client
    monkeypatch.setattr(bluetooth_cube, "BleakClient", connect_badly)
    cube, recorder = BluetoothCube(retry_seconds=0.02, reply_seconds=5, give_up_seconds=0.2), Recorder()
    cube.start(recorder)
    wait_for(lambda: Connection.IDLE in recorder.connections)
    assert "已停止" in recorder.messages[-1]


def test_gap_across_a_reconnection_is_correct(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.turn_count = 1
    bluetooth.clients[0].send(turn_packet(1, ["R"], [100]))
    wait_for(lambda: recorder.turns == ["R"])
    bluetooth.clients[0].drop()
    wait_for(lambda: recorder.connections.count(Connection.CONNECTED) == 2)
    bluetooth.clients[1].send(turn_packet(2, ["F"], [6000]))
    wait_for(lambda: recorder.turns == ["R", "F"])
    assert recorder.times[1] - recorder.times[0] == pytest.approx(6)


def test_orientation_uses_the_same_timeline_as_turns(bluetooth, cube, monkeypatch):
    recorder, clock = connect(cube), SimpleNamespace(now=0.0)
    monkeypatch.setattr(bluetooth_cube, "time", SimpleNamespace(perf_counter=lambda: clock.now))

    def arrive(now, packet):
        clock.now, count = now, len(recorder.turns) + len(recorder.orientations)
        bluetooth.clients[0].send(packet)
        wait_for(lambda: len(recorder.turns) + len(recorder.orientations) > count)

    arrive(98.5, orientation_packet(1, 0, 0, 0))
    arrive(99.0, turn_packet(1, ["R"], [100]))
    arrive(100.05, turn_packet(2, ["U"], [1000]))
    arrive(100.55, orientation_packet(0, -0.6, 0.8, 0))
    assert recorder.times == pytest.approx([99, 100])
    first, second = recorder.orientations
    assert (first.seconds, first.w, first.x, first.y, first.z) == pytest.approx((98.5, 1, 0, 0, 0))
    assert (second.seconds, second.w, second.x, second.y, second.z) == pytest.approx((100.5, 0, -0.6, 0.8, 0))


def test_bad_orientation_does_not_break_the_connection(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.clients[0].send(orientation_packet(0.5, 0, 0, 0))
    bluetooth.clients[0].send(MoyuCipher(MAC).encrypt(bytes([171, 0, 0, 0, 64]) + bytes(11)))      # 只有 16 位元組
    bluetooth.clients[0].send(turn_packet(1, ["R"], [100]))
    wait_for(lambda: recorder.turns == ["R"])
    assert recorder.orientations == [] and len(bluetooth.clients) == 1


def test_orientation_is_ignored_until_the_key_is_confirmed(bluetooth, cube):
    """用錯的金鑰解密，也可能剛好像方向封包。"""
    bluetooth.answers_state = False
    recorder = Recorder()
    cube.start(recorder)
    wait_for(lambda: bluetooth.clients and bluetooth.clients[0].requests)
    bluetooth.clients[0].send(orientation_packet(1, 0, 0, 0))
    wait_for(lambda: len(bluetooth.clients) >= 2)
    assert recorder.orientations == []
    bluetooth.answers_state = True
    wait_for(lambda: Connection.CONNECTED in recorder.connections)
    bluetooth.clients[-1].send(orientation_packet(1, 0, 0, 0))
    wait_for(lambda: len(recorder.orientations) == 1)


def test_orientation_is_ignored_until_the_key_is_confirmed_again(bluetooth, cube):
    recorder = connect(cube)
    bluetooth.answers_state = False
    bluetooth.clients[0].drop()
    wait_for(lambda: len(bluetooth.clients) == 2 and bluetooth.clients[1].requests)
    bluetooth.clients[1].send(orientation_packet(1, 0, 0, 0))
    wait_for(lambda: len(bluetooth.clients) >= 3)
    assert recorder.orientations == []
