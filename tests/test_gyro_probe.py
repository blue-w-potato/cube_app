"""用假藍牙檢查陀螺儀測試工具。不碰真藍牙，也不等真人按鍵。171 的內容照第三方專案的格式編造。"""
import asyncio
import json
import logging
import math
import subprocess
import time
from pathlib import Path

import pytest
from bleak.exc import BleakError

from core.cube import Cube, parse_turn
from sources import bluetooth_cube
from sources.moyu_protocol import MoyuCipher
from tests.moyu_packets import MAC, orientation_packet, turn_packet
from tests.test_bluetooth_cube import Advertisement, FakeBluetooth, FakeClient, wait_for
from tools import gyro_probe
from tools.gyro_probe import STEPS, Packet, ProbeCube, Segment, Session, output_folder, run, summarize

STEP = {step.key: step for step in STEPS}
ROOT = Path(__file__).parent.parent
MAC_BYTES = bytes.fromhex(MAC.replace(":", ""))
ENABLE_GYRO = bytes([172, 0, 1]) + bytes(17)
NO_GYRO = "沒有收到陀螺儀封包"


def encrypted(*values):
    return MoyuCipher(MAC).encrypt(bytes(values).ljust(20, b"\0"))


# ── 摘要：純函式，直接給資料 ──

def packet(kind, *values, segment="c", time=1.0):
    return Packet(time, kind, bytes([kind, *values]).ljust(20, b"\0").hex(), segment)


def turned(count, newest_first, segment="c", time=1.0, gap_ms=100):
    """方塊以白色朝上回報，使用者拿黃色朝上，所以手上的 L 會回報成 R。"""
    plain = MoyuCipher(MAC).decrypt(turn_packet(count, newest_first, [gap_ms] * 5))
    return Packet(time, 165, plain.hex(), segment)


def session(*packets):
    return Session([Segment("c", "L' 五次", 0.0, 2.0, True), Segment("d", "r' 五次", 3.0, 5.0, True)], list(packets))


def test_summary_counts_and_rates():
    text = summarize(session(*[packet(171)] * 4, packet(99)))
    assert "171（可能是陀螺儀）4 包，每秒 2.0 包" in text and "99（未知）1 包，每秒 0.5 包" in text
    assert "沒有收到任何封包" in text.split("r' 五次")[1]


def test_summary_lists_turns_and_fills_in_lost_packets():
    text = summarize(session(turned(255, ["R'"]), turned(1, ["R'", "R'", "R'"]), turned(2, ["R"], "d")))
    assert "步法（3 步）：L' L' L'" in text and "步法（1 步）：L\n" in text


def test_summary_says_when_turns_are_missing():
    assert "有轉動遺漏" in summarize(session(turned(1, ["R"]), turned(90, ["R"])))


def gyro(degrees, time, segment="c", length=1.0):
    """繞 x 軸轉了 degrees 度時的 171 封包。"""
    half = math.radians(degrees / 2)
    return quaternion((math.cos(half) * length, math.sin(half) * length, 0, 0), time, segment)


def quaternion(values, time, segment="c"):
    numbers = [round(value * 2**30) for value in values]
    content = b"".join(number.to_bytes(4, "little", signed=True) for number in numbers)
    return Packet(time, 171, (bytes([171]) + content + bytes(3)).hex(), segment)


def test_summary_without_gyro_explains_what_to_do():
    text = summarize(session(turned(1, ["R"])))
    assert NO_GYRO in text and "不代表方塊沒有陀螺儀" in text and "--enable-gyro" in text
    assert "四元數" not in text
    enabled = summarize(Session([], [turned(1, ["R"])], gyro_enabled=True))
    assert NO_GYRO in enabled and "已經送過開啟指令" in enabled and "--enable-gyro" not in enabled


def test_summary_explains_what_the_cube_cannot_tell_apart():
    steps = [Segment(step.key, step.name, 0.0, 1.0, True) for step in STEPS]
    text = summarize(Session(steps, [packet(99)]))
    assert "顯示 L' 是正常的" in text.split("(d)")[1].split("(e)")[0]
    assert "不應該有轉動" in text.split("(e)")[1].split("(f)")[0]
    assert "顯示 L 是正常的" in text.split("(g)")[1]


def test_summary_shows_changing_bytes():
    text = summarize(session(packet(171, 0, 5, 9), packet(171, 1, 5, 9), packet(171, 7, segment="d")))
    assert NO_GYRO not in text and "會變動的位元組：1\n" in text and "少於 2 包" in text


def test_summary_shows_the_angle_of_each_segment_and_turn():
    packets = [gyro(0, 0.2), gyro(0, 0.5), turned(1, ["R'"]), gyro(3, 1.5), gyro(30, 1.8),        # 只轉左面
               gyro(0, 3.2, "d"), gyro(0, 3.5, "d"), turned(2, ["R'"], "d", 4.0), gyro(90, 4.5, "d")]
    text = summarize(session(*packets))
    assert "依第三方格式，未在這顆方塊驗證" in text and "長度 1.00～1.00" in text
    first, second = text.split("171 的內容")[1].split("(d) r'")
    assert "開始到結束的夾角 30 度" in first and "夾角：L' 3 度" in first
    assert "開始到結束的夾角 90 度" in second and "夾角：L' 90 度" in second
    assert "前後 0.5 秒" in text and "轉得太慢或太快時都會偏離 90 度，請比較 (c) 和 (d)" in text


@pytest.mark.parametrize("first, second, degrees", [
    ((1, 0, 0, 0), (math.cos(math.radians(30)), 0, 0, math.sin(math.radians(30))), 60),      # 繞 z 軸
    ((0.5, 0.5, 0.5, 0.5), (0.5, -0.5, 0.5, 0.5), 120),                                      # 斜的軸
])
def test_angles_around_other_axes(first, second, degrees):
    text = summarize(session(quaternion(first, 0.1), quaternion(second, 0.5)))
    assert f"開始到結束的夾角 {degrees} 度" in text


def test_recovered_turns_use_their_own_moment():
    """第 3 秒的封包補回一步，它其實發生在第 2 秒，要用第 2 秒前後的方向比較。"""
    text = summarize(session(turned(1, ["R'"], time=0.0), gyro(0, 1.5), gyro(90, 2.5),
                             turned(3, ["R'", "R'"], time=3.0, gap_ms=1000), gyro(90, 3.5)))
    assert "夾角：L' 無法比較、L' 90 度、L' 0 度" in text


def test_opposite_signs_are_the_same_direction():
    """四元數 q 與 -q 代表同一個方向；轉 360 度後的夾角是 0。"""
    assert "開始到結束的夾角 0 度" in summarize(session(gyro(0, 0.1), gyro(360, 0.5)))


def test_turn_without_nearby_gyro_is_not_guessed():
    assert "L' 無法比較" in summarize(session(gyro(0, 0.1), gyro(0, 0.2), turned(1, ["R'"])))


@pytest.mark.parametrize("length", [0, 0.5, 1.5])
def test_wrong_length_means_the_format_may_be_different(length):
    text = summarize(session(gyro(0, 0.7, length=length), turned(1, ["R'"]), gyro(90, 1.3, length=length)))
    assert "格式可能不同" in text and "度" not in text.split("格式可能不同")[1].split("(d)")[0]


def test_summary_survives_bad_or_hidden_content():
    broken = Packet(1.0, 165, "a5" + "ff" * 19, "c")
    text = summarize(session(broken, Packet(1.0, None, "010203", "c"), Packet(1.0, 171, "", "c")))
    assert "1 包轉動無法解析" in text and "無法解密 1 包" in text
    assert "沒有任何封包" in summarize(Session())


# ── 整個流程：假藍牙加上預先排好的按鍵 ──

class RecordingClient(FakeClient):
    async def write_gatt_char(self, uuid, data, response):
        self.bluetooth.commands.append(MoyuCipher(MAC).decrypt(data))
        await super().write_gatt_char(uuid, data, response)


class RecordingBluetooth(FakeBluetooth):
    """另外記下送給方塊的每一個完整指令。"""

    def __init__(self):
        super().__init__()
        self.commands = []

    def connect(self, device, disconnected_callback):
        self.clients.append(RecordingClient(self, disconnected_callback))
        return self.clients[-1]


class Probe:
    """假的使用者。每次要按 Enter 時，先執行那一次安排好的事；第 0 次是開始找方塊，之後每段各兩次。
    (a) 會收到一包 171，不然 (b) 之後會多問一次要不要繼續。"""

    def __init__(self, bluetooth, folder):
        self.bluetooth, self.folder = bluetooth, folder
        self.actions, self.presses, self.lines, self.enable_gyro = {}, 0, [], False
        self.during("a", lambda: self.send(encrypted(171)))

    def during(self, key, action):
        """在某一段進行中（按下「開始」之後）做 action。"""
        self.actions[2 + 2 * [segment.key for segment in STEPS].index(key)] = action

    def ask(self, text):
        self.lines.append(text)
        self.presses += 1
        return self.actions.get(self.presses - 1, lambda: "")() or ""

    def run(self):
        cube = ProbeCube(self.enable_gyro, retry_seconds=0.02, reply_seconds=0.05, give_up_seconds=0.4)
        self.code = run(cube, self.ask, self.lines.append, self.folder)
        assert all(not client.is_open for client in self.bluetooth.clients)
        self.screen = "\n".join(self.lines)
        files = list(self.folder.glob("*")) if self.folder.exists() else []
        assert len(files) <= 1
        self.text = files[0].read_text(encoding="utf-8") if files else None
        self.data = json.loads(self.text) if files else None
        return self

    def send(self, *packets):
        for data in packets:
            self.bluetooth.clients[0].send(data)
        self.settle()

    def drop(self):
        self.bluetooth.clients[0].drop()
        self.settle()

    def settle(self):
        """等藍牙執行緒把前面的事做完。"""
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0.02), self.bluetooth.clients[0].loop).result(3)

    def saved(self, kind):
        return [packet for packet in self.data["packets"] if packet["kind"] == kind]


@pytest.fixture
def probe(monkeypatch, tmp_path):
    bluetooth = RecordingBluetooth()
    monkeypatch.setattr(bluetooth_cube, "BleakScanner", bluetooth)
    monkeypatch.setattr(bluetooth_cube, "BleakClient", bluetooth.connect)
    return Probe(bluetooth, tmp_path / "gyro")


def interrupt():
    raise KeyboardInterrupt


def test_full_run_records_every_segment(probe):
    probe.during("a", lambda: probe.send(encrypted(171, 1, 2)))
    probe.during("d", lambda: probe.send(encrypted(171, 9, 9), turn_packet(1, ["R'"], [100])))
    probe.run()
    assert probe.code == 0
    assert [(s["key"], s["completed"]) for s in probe.data["segments"]] == [(key, True) for key in "abcdefg"]
    assert [(p["segment"], p["hex"][:6]) for p in probe.saved(171)] == [("a", "ab0102"), ("d", "ab0909")]
    assert probe.saved(171)[0]["time"] < probe.saved(171)[1]["time"]
    assert "步法（1 步）：L'" in probe.screen and str(probe.folder) in probe.screen and NO_GYRO not in probe.screen


@pytest.mark.parametrize("answer", ["n", "ㄙ"])      # 注音輸入法下按 n 會變成ㄙ
def test_asks_whether_to_continue_when_no_gyro_arrives(probe, answer):
    probe.during("a", lambda: None)
    probe.actions[5] = lambda: answer
    probe.run()
    assert probe.code == 1 and [s["key"] for s in probe.data["segments"]] == ["a", "b"]
    asked = next(i for i, line in enumerate(probe.lines) if "要繼續嗎" in line)
    assert NO_GYRO in probe.lines[asked - 1] and "--enable-gyro" in probe.lines[asked - 1]


def test_can_continue_without_gyro(probe):
    probe.during("a", lambda: None)
    probe.run()
    assert probe.code == 0 and len(probe.data["segments"]) == 7 and NO_GYRO in probe.screen


def test_valid_gyro_packets_do_not_disturb_the_tool(probe, caplog):
    probe.during("c", lambda: probe.send(orientation_packet(1, 0, 0, 0), encrypted(99)))
    probe.run()
    assert caplog.records == []                      # 通知裡出錯時，asyncio 只會記錄下來，不會讓測試失敗
    assert probe.code == 0 and len(probe.saved(171)) == 2 and len(probe.saved(99)) == 1


def test_unknown_and_broken_packets_are_kept(probe):
    probe.during("b", lambda: probe.send(
        encrypted(99, 7), b"", b"\x01\x02", encrypted(165, *[255] * 19)))
    probe.run()
    assert probe.code == 0 and len(probe.saved(99)) == len(probe.saved(165)) == 1
    assert [p["hex"] for p in probe.saved(None)] == ["", "0102"]


def test_packets_between_segments_are_kept_without_a_segment(probe):
    probe.actions[1] = lambda: probe.send(encrypted(171, 1))
    probe.run()
    assert probe.saved(171)[0]["segment"] is None and NO_GYRO not in probe.screen


def test_disconnecting_keeps_the_data_and_ends(probe):
    probe.during("b", lambda: (probe.send(encrypted(171, 1)), probe.drop()))
    probe.run()
    assert probe.code == 1 and "連線中斷" in probe.screen and "請按 Enter" in probe.screen
    assert len(probe.saved(171)) == 2 and probe.presses == 5
    assert [s["completed"] for s in probe.data["segments"]] == [True, False]


@pytest.mark.parametrize("error", [KeyboardInterrupt, EOFError])
def test_interrupting_keeps_the_data(probe, error):
    def stop():
        probe.send(encrypted(171, 1))
        raise error
    probe.during("c", stop)
    probe.run()
    assert probe.code == 1 and "已中斷" in probe.screen and len(probe.saved(171)) == 2
    assert probe.data["segments"][-1]["completed"] is False


def test_interrupting_before_connecting_saves_nothing(probe):
    probe.actions[0] = interrupt
    assert probe.run().data is None and probe.code == 1 and "沒有資料" in probe.screen


def test_cube_not_found(probe):
    probe.bluetooth.misses = 10_000
    probe.run()
    assert probe.code == 1 and "找不到方塊" in probe.screen and probe.data is None and probe.presses == 1


def test_wrong_key_is_explained(probe):
    probe.bluetooth.answers_state = False
    probe.run()
    assert probe.code == 1 and "沒有回應" in probe.screen and "金鑰" in probe.screen


def test_unwritable_folder_is_reported_before_connecting(probe):
    probe.folder.write_text("這是檔案，不是資料夾", encoding="utf-8")
    lines = []
    assert run(ProbeCube(), probe.ask, lines.append, probe.folder) == 1
    assert "無法存檔" in "\n".join(lines) and probe.presses == 0 and probe.bluetooth.clients == []


def test_failing_to_save_still_shows_the_summary(probe, monkeypatch):
    def fail(*_):
        raise OSError("磁碟滿了")
    monkeypatch.setattr(gyro_probe, "save", fail)
    probe.run()
    assert probe.code == 1 and "存檔失敗：磁碟滿了" in probe.screen and "每一段收到的封包" in probe.screen


def test_saves_after_every_segment(probe):
    seen = []

    def look():
        files = list(probe.folder.glob("*"))
        seen.append([len(json.loads(file.read_text(encoding="utf-8"))["segments"]) for file in files])
    for step in "bcdefg":
        probe.during(step, look)
    probe.run()
    assert seen == [[1], [2], [3], [4], [5], [6]]     # 一直是同一個檔案，沒有留下暫存檔


def test_interrupted_saving_keeps_the_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "gyro.json"
    gyro_probe.save(session(packet(1)), path)
    before = path.read_text(encoding="utf-8")

    def fail(*_):
        raise OSError("中斷")
    monkeypatch.setattr(gyro_probe, "_RETRY_SECONDS", 0)
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match=r"完整資料在.*gyro\.tmp"):
        gyro_probe.save(session(), path)
    assert path.read_text(encoding="utf-8") == before
    assert json.loads((tmp_path / "gyro.tmp").read_text(encoding="utf-8"))["packets"] == []


def test_saving_is_retried_when_the_file_is_busy(tmp_path, monkeypatch):
    """防毒軟體或 OneDrive 可能剛好開著檔案。"""
    failures, replace = [1, 2], Path.replace

    def busy_twice(*arguments):
        if failures:
            failures.pop()
            raise PermissionError("使用中")
        return replace(*arguments)
    monkeypatch.setattr(gyro_probe, "_RETRY_SECONDS", 0)
    monkeypatch.setattr(Path, "replace", busy_twice)
    gyro_probe.save(session(), tmp_path / "gyro.json")
    assert [file.name for file in tmp_path.iterdir()] == ["gyro.json"]


def test_saves_before_disconnecting(probe, monkeypatch):
    saved, stop = [], ProbeCube.stop

    def check_then_stop(cube):
        saved.append(len(json.loads(next(probe.folder.glob("*.json")).read_text(encoding="utf-8"))["segments"]))
        stop(cube)
    monkeypatch.setattr(ProbeCube, "stop", check_then_stop)
    probe.during("c", interrupt)
    probe.run()
    assert saved == [3]                               # 沒做完的 (c) 也已經存好


def test_segment_times_and_packet_lengths(probe):
    for step in "bcdefg":
        probe.during(step, lambda: probe.send(encrypted(171), encrypted(99)))
    probe.run()
    segments = {s["key"]: s for s in probe.data["segments"]}
    inside = [p for p in probe.data["packets"] if p["segment"] and p["kind"] != 163]
    assert len(inside) == 13 and all(len(p["hex"]) == 40 for p in probe.data["packets"])
    assert all(segments[p["segment"]]["start"] <= p["time"] <= segments[p["segment"]]["end"] for p in inside)
    times = [moment for s in segments.values() for moment in (s["start"], s["end"])]
    assert times == sorted(times) and all(s["end"] > s["start"] for s in segments.values())


def test_nothing_is_recorded_after_disconnecting(probe):
    def drop_then_send():
        probe.drop()
        probe.send(encrypted(99))
        time.sleep(0.15)                              # 使用者過了一會才按 Enter
    probe.during("b", drop_then_send)
    probe.run()
    assert probe.saved(99) == []
    segment = probe.data["segments"][-1]
    assert segment["key"] == "b" and segment["end"] - segment["start"] < 0.1    # 結束時間是斷線時，不是按 Enter 時


def test_shows_counts_after_every_segment(probe):
    probe.during("c", lambda: probe.send(turn_packet(1, ["R'"], [100]), encrypted(171), encrypted(171)))
    assert "收到轉動 1 包、171 共 2 包" in probe.run().screen


def test_losing_the_first_turn_packet_is_noticed(probe):
    probe.during("c", lambda: probe.send(turn_packet(2, ["R'", "R'"], [100, 100])))
    assert "步法（2 步）：L' L'" in probe.run().screen


def test_address_in_errors_is_hidden(probe, monkeypatch):
    async def fail(*_):
        raise OSError(f"Device {MAC} / {MAC.lower().replace(':', '-')} unreachable")
    monkeypatch.setattr(RecordingClient, "__aenter__", fail)
    probe.run()
    assert "Device （位址） / （位址） unreachable" in probe.screen and "a6" not in probe.screen.lower()


def test_directions_in_the_instructions():
    """用核心的方塊規則對照：左面做 L'，前面的顏色會跑到上面；右面做 R'，前面的顏色會跑到下面。"""
    left, right = Cube(), Cube()
    left.turn(parse_turn("L'"))
    right.turn(parse_turn("R'"))
    assert left.facelets()[0] == "F" and right.facelets()[27 + 2] == "F"
    assert "左面" in STEP["c"].how and "往上" in STEP["c"].how and "往下" not in STEP["c"].how
    assert "右邊兩層" in STEP["d"].how and "往下" in STEP["d"].how and "往上" not in STEP["d"].how
    assert "往下" in STEP["e"].how and "往下" in STEP["f"].how and "往上" in STEP["g"].how


def test_file_contains_nothing_that_identifies_the_cube(probe):
    name = b"WCU_MY32"
    probe.during("a", lambda: probe.send(
        encrypted(161, *name), encrypted(98, *name), encrypted(97, *MAC_BYTES), encrypted(96, *reversed(MAC_BYTES))))
    probe.run()
    for kind in (161, 98, 97, 96):                  # 內容隱藏，但仍看得出收到過
        assert [p["hex"] for p in probe.saved(kind)] == [""]
    text = probe.text.lower()
    for secret in (MAC, MAC_BYTES.hex(), MAC_BYTES[::-1].hex(), "WCU", name.hex(), "A684"):
        assert secret.lower() not in text


def test_only_known_commands_are_sent_by_default(probe):
    probe.run()
    assert {command[0] for command in probe.bluetooth.commands} == {161, 163, 164}
    assert all(command[1:] == bytes(19) for command in probe.bluetooth.commands)
    assert probe.data["gyro_enabled"] is None and "正在送出" not in probe.screen


@pytest.mark.parametrize("accepts_response", [True, False])
def test_enabling_gyro_sends_one_fixed_command(probe, accepts_response):
    probe.enable_gyro, probe.bluetooth.accepts_response = True, accepts_response
    probe.run()
    others = [command for command in probe.bluetooth.commands if command[0] not in (161, 163, 164)]
    # 方塊不支援「需回應」的寫入時，第一次會失敗，要改用另一種方式再送
    assert others == [ENABLE_GYRO] * (1 if accepts_response else 2)
    assert "不知道斷線後會不會自動關閉" in probe.screen and "耗電" in probe.screen
    assert "正在送出開啟陀螺儀的指令" in probe.screen and probe.data["gyro_enabled"] is True


def test_failing_to_enable_gyro_is_not_repeated(probe, monkeypatch):
    write = RecordingClient.write_gatt_char

    async def reject_enabling(client, uuid, data, response):
        await write(client, uuid, data, response)
        if MoyuCipher(MAC).decrypt(data) == ENABLE_GYRO:
            raise BleakError("寫入失敗")
    monkeypatch.setattr(RecordingClient, "write_gatt_char", reject_enabling)
    probe.enable_gyro = True
    probe.actions = {2: lambda: (probe.bluetooth.clients[-1].send(encrypted(171)), time.sleep(0.05))}
    probe.run()
    assert probe.bluetooth.commands.count(ENABLE_GYRO) == 2          # 需回應、不需回應各一次
    assert len(probe.bluetooth.clients) == 2 and "寫入失敗" in probe.screen
    assert probe.code == 0 and len(probe.saved(171)) == 1
    assert probe.data["gyro_enabled"] is False


def test_failed_command_is_not_suggested_again():
    text = summarize(Session([], [turned(1, ["R"])], gyro_enabled=False))
    assert "送出開啟指令時失敗" in text and "--enable-gyro" not in text


def test_gyro_is_enabled_only_after_the_key_is_confirmed(probe):
    probe.enable_gyro = True
    probe.bluetooth.advertisement = Advertisement("11:22:33:44:55:66")      # 第一個嘗試的金鑰不對
    probe.run()
    commands = probe.bluetooth.commands
    unreadable = [command for command in commands if command[0] not in (161, 163, 164, 172)]
    assert len(unreadable) == 4 and commands[:4] == unreadable       # 錯的金鑰只送了三個查詢，加上重問一次
    assert commands.count(ENABLE_GYRO) == 1
    assert commands.index(ENABLE_GYRO) > [command[0] for command in commands].index(163)


def test_gyro_is_never_enabled_without_a_confirmed_key(probe):
    probe.enable_gyro, probe.bluetooth.answers_state = True, False
    probe.run()
    assert {command[0] for command in probe.bluetooth.commands} == {161, 163, 164}


def test_enabling_gyro_is_not_repeated_after_reconnecting(probe):
    def drop_and_wait():
        probe.drop()
        wait_for(lambda: len(probe.bluetooth.clients) == 2 and probe.bluetooth.clients[1].requests.count(163))
    probe.enable_gyro = True
    probe.during("b", drop_and_wait)
    probe.run()
    assert probe.bluetooth.commands.count(ENABLE_GYRO) == 1


# ── 指令列與鍵盤 ──

@pytest.mark.parametrize("arguments, expected", [([], False), (["--enable-gyro"], True)])
def test_command_line(monkeypatch, arguments, expected):
    cubes = []
    monkeypatch.setattr(gyro_probe, "run", lambda cube, *_: cubes.append(cube) or 0)
    assert gyro_probe.main(arguments) == 0 and cubes[0].enable_gyro is expected
    assert logging.getLogger("bleak").level == logging.ERROR


def test_extra_key_presses_are_discarded_before_waiting(monkeypatch):
    class Keyboard:
        waiting = ["\r", "\r"]

        def kbhit(self):
            return bool(self.waiting)

        def getwch(self):
            return self.waiting.pop()
    monkeypatch.setattr(gyro_probe, "msvcrt", Keyboard())
    monkeypatch.setattr(gyro_probe, "_SETTLE_SECONDS", 0)
    monkeypatch.setattr("builtins.input", lambda text: f"{text}{len(Keyboard.waiting)}")
    assert gyro_probe.ask_on_console("剩下：") == "剩下：0"


def test_output_is_ignored_by_git():
    file = output_folder() / "gyro-20261227-120000.json"
    assert file.is_relative_to(ROOT)
    assert subprocess.run(["git", "check-ignore", "-q", file], cwd=ROOT).returncode == 0
