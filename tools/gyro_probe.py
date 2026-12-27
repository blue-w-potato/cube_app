"""測試方塊會不會送出陀螺儀資料。用法：python -m tools.gyro_probe [--enable-gyro]

想知道能不能分辨 L'（只轉左面）與 r'（右邊兩層一起轉）：兩者方塊回報的轉動相同，差別是 r' 時中心塊會跟著轉。
這個工具只收集資料並列出觀察到的數字，不下結論。

三個部分：收集（ProbeCube、Collector）、整理成摘要（summarize）、主控台引導（run）。
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import msvcrt
import re
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from bleak.exc import BleakError

from core.cube_source import Connection
from core.orientation import Orientation
from sources.bluetooth_cube import BluetoothCube
from sources.moyu_protocol import (
    BATTERY, GYRO, INFO, STATUS, TURN, WRITE_UUID, StatusPacket, TurnPacket, parse_packet,
)
from sources.turn_tracker import TurnTracker
from storage.user_folder import user_history_path
from ui.payloads import shown_notation

# 取自開源專案 poliva/smartcube-web-bluetooth（MIT）的 src/smartcube/protocols/moyu32.ts。
# 2026-12-27 在使用者的方塊上實測，不送這個指令就有陀螺儀資料；指令本身沒有驗證過
_ENABLE_GYRO = bytes([172, 0, 1]) + bytes(17)
_ENABLE_COMMAND = r".venv\Scripts\python -m tools.gyro_probe --enable-gyro"

_KIND_NAMES = {INFO: "方塊資訊", STATUS: "狀態", BATTERY: "電量", TURN: "轉動", GYRO: "可能是陀螺儀"}


# ── 資料 ──

@dataclass(frozen=True)
class Step:
    """請使用者做的一段動作。"""
    key: str
    name: str
    how: str
    note: str = ""              # 顯示在摘要，說明怎麼看結果


@dataclass
class Segment:
    """實際做過的一段。時刻都是從連上方塊起算的秒數。"""
    key: str
    name: str
    start: float
    end: float
    completed: bool             # 中斷或斷線時是 False


@dataclass(frozen=True)
class Packet:
    time: float
    kind: int | None            # 解密後的第一個位元組；無法解密時是 None
    hex: str                    # 解密後的完整內容；無法解密時是原始內容；會洩漏是哪一顆方塊時是空字串
    segment: str | None         # 屬於哪一段；兩段之間收到的是 None


@dataclass
class Session:
    segments: list[Segment] = field(default_factory=list)
    packets: list[Packet] = field(default_factory=list)
    gyro_enabled: bool | None = None      # 開啟陀螺儀的指令：None 沒送、False 送出失敗、True 成功送出


STEPS = (
    Step("a", "靜止放桌上", "把方塊放在桌上不要碰，等約 5 秒。"),
    Step("b", "拿著不動", "雙手拿好方塊，盡量不動，約 5 秒。"),
    Step("c", "L' 五次", "只轉左面：左面靠近你的那一側往上推 90 度，其他層不動。做五次。"),
    Step("d", "r' 五次", "右邊兩層（右面加中間層）一起轉：靠近你的那一側往下轉 90 度，左面不動。做五次。\n"
                         "  每次之後中心塊會換位置，這是正常的；下一次仍然轉「手上右邊兩層」，不要把方塊轉回來。",
         "方塊分不出 r' 和 L'，步法顯示 L' 是正常的"),
    Step("e", "x' 五次", "整顆方塊一起翻：靠近你的那一面往下翻 90 度，任何一層都不要轉。做五次。",
         "這一段不應該有轉動；有的話，是翻的時候不小心轉到了"),
    Step("f", "L 五次", "只轉左面：左面靠近你的那一側往下拉 90 度，其他層不動。做五次。"),
    Step("g", "r 五次", "右邊兩層一起轉：靠近你的那一側往上轉 90 度，左面不動。做五次。\n"
                        "  和 r' 一樣，中心塊會換位置，每次都轉「手上右邊兩層」。",
         "方塊分不出 r 和 L，步法顯示 L 是正常的"),
)
_NOTES = {step.key: step.note for step in STEPS}


# ── 收集：在藍牙執行緒執行，所以主控台等待按鍵時仍然收得到封包 ──

class ProbeCube(BluetoothCube):
    """和正式程式一樣連線，另外把每一個封包的原始內容交給 listener.on_packet。"""

    def __init__(self, enable_gyro: bool = False, **timings: float):
        super().__init__(**timings)
        self.enable_gyro = enable_gyro
        self._has_tried_enabling = False

    async def _find_working_key(self, client, macs: list[str]) -> bool:
        is_found = await super()._find_working_key(client, macs)
        if is_found and self.enable_gyro and not self._has_tried_enabling:
            self._has_tried_enabling = True       # 先記下來：就算失敗，自動重連時也不再送
            self._listener.on_enabling_gyro()
            await self._send_enable_gyro(client)
            self._listener.on_gyro_enabled()
        return is_found

    async def _send_enable_gyro(self, client) -> None:
        command = self._cipher.encrypt(_ENABLE_GYRO)
        try:
            await client.write_gatt_char(WRITE_UUID, command, response=True)
        except BleakError:                        # 有些方塊不支援「需回應」的寫入
            await client.write_gatt_char(WRITE_UUID, command, response=False)

    def _use_mac(self, mac: str) -> None:
        super()._use_mac(mac)
        self._mac_bytes = bytes.fromhex(mac.replace(":", ""))

    def _on_notification(self, characteristic, data: bytearray) -> None:
        arrived_at = time.perf_counter()
        try:
            content = self._cipher.decrypt(bytes(data))
            kind = content[0]
        except ValueError:
            content, kind = bytes(data), None
        if self._identifies_cube(kind, content):
            content = b""
        self._listener.on_packet(arrived_at, kind, content)
        super()._on_notification(characteristic, data)

    def _identifies_cube(self, kind: int | None, content: bytes) -> bool:
        """方塊資訊封包可能有裝置名稱；其他封包也檢查一次，避免把 MAC 或名稱存進檔案。"""
        secrets = (self._mac_bytes, self._mac_bytes[::-1], b"WCU_MY32")
        return kind == INFO or any(secret in content for secret in secrets)


class Collector:
    """實作 CubeListener。連上後開始記錄封包，斷線後就不再記錄。"""

    def __init__(self, say: Callable[[str], None]):
        self.session = Session()
        self.is_connected = threading.Event()
        self.is_lost = threading.Event()
        self.has_given_up = threading.Event()     # 太久沒連上
        self._say = say
        self._started_at = 0.0
        self._lost_at = 0.0
        self._segment: Segment | None = None      # 正在進行的那一段

    def begin(self, step: Step) -> None:
        now = self._seconds(time.perf_counter())
        self._segment = Segment(step.key, step.name, now, now, False)
        self.session.segments.append(self._segment)

    def end(self, completed: bool) -> None:
        segment, self._segment = self._segment, None
        if segment:
            is_lost = self.is_lost.is_set()
            segment.end = max(segment.start, self._lost_at) if is_lost else self._seconds(time.perf_counter())
            segment.completed = completed and not is_lost

    def count(self, kind: int, key: str | None = None) -> int:
        """收到幾包這種封包；key 是只算某一段。"""
        return sum(packet.kind == kind and key in (None, packet.segment) for packet in list(self.session.packets))

    def _seconds(self, moment: float) -> float:
        return round(moment - self._started_at, 4)

    # 以下由藍牙執行緒呼叫

    def on_packet(self, arrived_at: float, kind: int | None, content: bytes) -> None:
        if not self.is_connected.is_set() or self.is_lost.is_set():
            return
        seconds, segment = self._seconds(arrived_at), self._segment
        is_inside = segment is not None and seconds >= segment.start      # 可能剛好在開始前一刻收到
        self.session.packets.append(Packet(seconds, kind, content.hex(), segment.key if is_inside else None))

    def on_enabling_gyro(self) -> None:
        self.session.gyro_enabled = False         # 寫入成功才會改成 True
        self._say("正在送出開啟陀螺儀的指令……")

    def on_gyro_enabled(self) -> None:
        self.session.gyro_enabled = True

    def on_connection(self, connection: Connection, message: str) -> None:
        if self.is_lost.is_set():
            return                                # 已經要結束了，之後的自動重連與這次測試無關
        if connection is Connection.CONNECTED:
            self._started_at = time.perf_counter()
            self.is_connected.set()
        elif connection is Connection.DISCONNECTED and self.is_connected.is_set():
            self._lost_at = self._seconds(time.perf_counter())
            self.is_lost.set()
            self._say("\n連線中斷了。請按 Enter 結束，已收集的資料會存下來。")
        else:
            if message:
                self._say(_hide_address(message))
            if connection is Connection.IDLE:
                self.has_given_up.set()

    def on_state(self, facelets: str) -> None: ...

    def on_turn(self, notation: str, seconds: float) -> None: ...

    def on_orientation(self, orientation: Orientation) -> None: ...

    def on_battery(self, percent: int) -> None: ...


def _hide_address(text: str) -> str:
    return re.sub(r"(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", "（位址）", text)


# ── 摘要：純函式，只看資料，不碰藍牙與檔案 ──

@dataclass
class Turns:
    """某一段的轉動，由封包解析出來。"""
    steps: list[tuple[str, float]] = field(default_factory=list)      # 步法（黃色朝上的拿法）、時刻
    has_lost: bool = False
    unreadable: int = 0                                               # 無法解析的轉動封包數


def summarize(session: Session) -> str:
    if not session.packets:
        return "沒有收到陀螺儀封包（171）：沒有任何封包。\n"
    turns = _turns_by_segment(session.packets)
    lines = ["每一段收到的封包："]
    for segment in session.segments:
        lines += _describe_segment(segment, _within(session.packets, segment.key), turns.get(segment.key, Turns()))
    if between := _count_kinds(_within(session.packets, None)):
        lines += ["兩段之間", *(f"  {name}{count} 包" for name, count in between)]
    return "\n".join([*lines, "", *_describe_gyro(session, turns)]) + "\n"


def _within(packets: list[Packet], key: str | None) -> list[Packet]:
    return [packet for packet in packets if packet.segment == key]


def _count_kinds(packets: list[Packet]) -> list[tuple[str, int]]:
    counts = sorted(Counter(packet.kind for packet in packets).items(), key=lambda item: item[0] or 0)
    return [("無法解密 " if kind is None else f"{kind}（{_KIND_NAMES.get(kind, '未知')}）", count)
            for kind, count in counts]


def _describe_segment(segment: Segment, packets: list[Packet], turns: Turns) -> list[str]:
    seconds = segment.end - segment.start
    lines = [f"({segment.key}) {segment.name}，{seconds:.1f} 秒" + ("" if segment.completed else "（沒有做完）")]
    if not packets:
        lines.append("  沒有收到任何封包")
    for name, count in _count_kinds(packets):
        lines.append(f"  {name}{count} 包" + (f"，每秒 {count / seconds:.1f} 包" if seconds > 0 else ""))
    if turns.steps:
        lines.append(f"  步法（{len(turns.steps)} 步）：{' '.join(notation for notation, _ in turns.steps)}")
    if turns.has_lost:
        lines.append("  有轉動遺漏，上面的步法不完整")
    if turns.unreadable:
        lines.append(f"  {turns.unreadable} 包轉動無法解析")
    if _NOTES.get(segment.key):
        lines.append(f"  說明：{_NOTES[segment.key]}")
    return lines


def _turns_by_segment(packets: list[Packet]) -> dict[str | None, Turns]:
    """要從頭依序看過所有封包，才知道每一包新增了哪幾步。"""
    tracker, result = TurnTracker(), {}
    for packet in packets:
        if packet.kind not in (STATUS, TURN) or not packet.hex:
            continue
        turns = result.setdefault(packet.segment, Turns())
        try:
            content = parse_packet(bytes.fromhex(packet.hex))
        except ValueError:
            turns.unreadable += packet.kind == TURN
            continue
        if isinstance(content, StatusPacket):
            tracker.synchronize(content.turn_count)
        elif isinstance(content, TurnPacket):
            if not tracker.is_synchronized:           # 不知道之前轉到第幾步，當作只多了一步
                tracker.synchronize((content.turn_count - 1) % 256)
            new_turns = tracker.accept(content, packet.time)
            # 最後一步就是封包到達的時刻，更早的幾步往前推
            turns.steps += [(shown_notation(notation), packet.time + moment - new_turns[-1][1])
                            for notation, moment in new_turns]
            turns.has_lost |= not tracker.is_synchronized
    return result


# ── 摘要中的陀螺儀：把 171 的內容當成四元數（用 4 個數字表示方塊的方向）──

_NEAR_TURN_SECONDS = 0.5        # 比較每一步前後這麼久的方向
_NEAR_TOLERANCE = 0.2           # 找不到剛好那一刻的封包時，最多可以差多久

Quaternion = tuple[float, ...]


def _describe_gyro(session: Session, turns: dict[str | None, Turns]) -> list[str]:
    packets = [packet for packet in session.packets if packet.kind == GYRO]
    if not packets:
        return ["沒有收到陀螺儀封包（171）。", _why_no_gyro(session)]
    samples = [(packet.time, value) for packet in packets
               if (value := _quaternion(packet)) and _is_length_near_1(value)]
    lines = ["171 的內容（依第三方格式，未在這顆方塊驗證）："]
    for segment in session.segments:
        lines.append(f"({segment.key}) {segment.name}")
        steps = turns.get(segment.key, Turns()).steps
        lines += [f"  {line}" for line in _describe_directions(_within(packets, segment.key), steps, samples)]
    return [*lines, "",
            "怎麼看：如果格式正確，只轉一面時，每一步的夾角應該很小；兩層一起轉時應該接近 90 度。",
            "轉得太慢或太快時都會偏離 90 度，請比較 (c) 和 (d)，不要只看是不是 90。",
            "手晃動也會算進夾角；位元組從 0 編號，0 是種類。"]


def _why_no_gyro(session: Session) -> str:
    if session.gyro_enabled:
        return "這次已經送過開啟指令，仍然沒有收到。這不代表方塊一定沒有陀螺儀，也可能是指令不適用。"
    if session.gyro_enabled is False:
        return "這次送出開啟指令時失敗，所以無法判斷方塊有沒有陀螺儀。"
    return f"這不代表方塊沒有陀螺儀，可能要先送開啟指令。要試的話執行：\n  {_ENABLE_COMMAND}"


def _describe_directions(packets: list[Packet], steps: list[tuple[str, float]],
                         samples: list[tuple[float, Quaternion]]) -> list[str]:
    if len(packets) < 2:
        return ["171 少於 2 包，無法比較"]
    lines = ["會變動的位元組：" + ("、".join(map(str, _changing_bytes(packets))) or "無")]
    values = [value for packet in packets if (value := _quaternion(packet))]
    if len(values) < 2:
        return [*lines, "內容太短，和第三方格式不同"]
    lengths = [math.hypot(*value) for value in values]
    lines.append(f"四元數長度 {min(lengths):.2f}～{max(lengths):.2f}（應接近 1）")
    if not all(map(_is_length_near_1, values)):
        return [*lines, "長度不接近 1，格式可能不同，所以不計算夾角"]
    lines.append(f"開始到結束的夾角 {_angle(values[0], values[-1]):.0f} 度")
    if steps:
        angles = [f"{notation} {_angle_around(moment, samples)}" for notation, moment in steps]
        lines.append(f"每一步前後 {_NEAR_TURN_SECONDS} 秒的夾角：{'、'.join(angles)}")
    return lines


def _changing_bytes(packets: list[Packet]) -> list[int]:
    contents = [bytes.fromhex(packet.hex) for packet in packets]
    longest = max(map(len, contents))
    return [i for i in range(longest) if len({content[i] for content in contents if len(content) > i}) > 1]


def _quaternion(packet: Packet) -> Quaternion | None:
    """第 1、5、9、13 位元組各開始一個有號 32 位元小端整數，除以 2^30 得到 w、x、y、z。"""
    content = bytes.fromhex(packet.hex)
    if len(content) < 17:
        return None
    return tuple(int.from_bytes(content[i:i + 4], "little", signed=True) / 2**30 for i in (1, 5, 9, 13))


def _is_length_near_1(value: Quaternion) -> bool:
    return 0.9 < math.hypot(*value) < 1.1


def _angle(first: Quaternion, second: Quaternion) -> float:
    """兩個方向相差幾度（0～180）。取絕對值是因為 q 與 -q 代表同一個方向。"""
    cosine = abs(math.sumprod(first, second)) / (math.hypot(*first) * math.hypot(*second))
    return math.degrees(2 * math.acos(min(1.0, cosine)))


def _angle_around(moment: float, samples: list[tuple[float, Quaternion]]) -> str:
    found = []
    for target in (moment - _NEAR_TURN_SECONDS, moment + _NEAR_TURN_SECONDS):
        seconds, value = min(samples, key=lambda sample: abs(sample[0] - target))
        if abs(seconds - target) > _NEAR_TOLERANCE:
            return "無法比較"
        found.append(value)
    return f"{_angle(*found):.0f} 度"


# ── 存檔 ──

def output_folder() -> Path:
    """放在個人紀錄旁邊：git 已忽略，打包時也不會包含。"""
    return user_history_path().parent / "gyro"


_RETRY_SECONDS = 0.2
_RETRIES = 5


def save(session: Session, path: Path) -> None:
    """先寫到暫存檔再取代，寫到一半被中斷時，原本的檔案仍然完整。"""
    temporary = path.with_suffix(".tmp")
    copied = Session(session.segments, list(session.packets), session.gyro_enabled)      # 藍牙可能還在新增封包
    temporary.write_text(json.dumps(asdict(copied), ensure_ascii=False, indent=1), encoding="utf-8")
    for _ in range(_RETRIES):
        try:
            temporary.replace(path)
            return
        except OSError as error:                  # 防毒軟體或 OneDrive 可能剛好開著檔案，等一下再試
            reason = error
            time.sleep(_RETRY_SECONDS)
    raise OSError(f"無法更新 {path.name}（{reason}）。完整資料在 {temporary}")


def _check_writable(folder: Path) -> None:
    """不能寫入時丟出 OSError。"""
    folder.mkdir(parents=True, exist_ok=True)
    test_file = folder / "test.tmp"
    test_file.write_text("", encoding="utf-8")
    test_file.unlink()


# ── 主控台引導 ──

_INTRO = """陀螺儀測試：確認方塊會不會送出可用的陀螺儀資料。大約 3 分鐘。

開始前：
1. 關閉 CubeApp、手機 App 與其他連著方塊的程式，方塊一次只能連一個。
2. 打開電腦的藍牙，轉一下方塊讓它醒來。
3. 拿法：黃色朝上、綠色朝前，放桌上時也一樣。全程不要換拿法；右邊兩層與整顆的動作會讓顏色換位置，不用轉回來。

每一段都是：看說明 → 按 Enter 開始 → 拿穩停 1 秒 → 做動作（每次間隔約 1 秒）→ 停 1 秒 → 按 Enter 結束。
隨時可以按 Ctrl+C 中斷，已收集的資料會存下來。"""
_ENABLE_WARNING = """
這次加了 --enable-gyro：連上後會送出一次開啟陀螺儀的指令。
指令取自公開專案，還沒有在這顆方塊上驗證過。
不知道斷線後會不會自動關閉，也可能比較耗電。不想送的話，現在按 Ctrl+C 離開。"""

Ask = Callable[[str], str]      # 顯示文字，等使用者按 Enter，回傳輸入的內容
Say = Callable[[str], None]


def run(cube: ProbeCube, ask: Ask, say: Say, folder: Path) -> int:
    """全部做完並存檔成功回傳 0，否則回傳 1。"""
    try:
        _check_writable(folder)
    except OSError as error:
        say(f"資料夾無法存檔，所以沒有開始：{error}")
        return 1
    path = folder / f"gyro-{datetime.now():%Y%m%d-%H%M%S}.json"
    collector, is_complete, is_saved = Collector(say), False, False
    try:
        say(_INTRO + (_ENABLE_WARNING if cube.enable_gyro else ""))
        ask("\n準備好後按 Enter 開始找方塊：")
        say("正在找方塊，最多約 30 秒……")
        cube.start(collector)
        if _wait_until_connected(collector):
            say("已連上方塊。")
            cube.request_state()                    # 先知道目前轉到第幾步，第一包轉動遺失時才看得出來
            is_complete = _guide(collector, ask, say, path)
        else:
            say("沒有連上方塊。請確認上面的事項後再執行一次。\n"
                "如果一直顯示「沒有回應」：可能是方塊正連著其他裝置，或推算出的金鑰不對。")
    except (KeyboardInterrupt, EOFError):           # 等待按鍵時按 Ctrl+C，有時會變成 EOFError
        say("\n已中斷。")
    finally:
        collector.end(completed=False)
        if collector.is_connected.is_set():
            is_saved = _try_to_save(collector, path, say)       # 先存檔再斷線，斷線較慢也不怕資料不見
        cube.stop()
    if not collector.is_connected.is_set():
        say("這次沒有資料，所以沒有存檔。")
        return 1
    say("\n" + summarize(collector.session))
    if is_saved:
        say(f"原始資料已存到：{path}")
    return 0 if is_complete and is_saved else 1


def _wait_until_connected(collector: Collector) -> bool:
    while not collector.is_connected.wait(0.1):     # 分成很多次短的等待，Windows 才能按 Ctrl+C 中斷
        if collector.has_given_up.is_set():
            return False
    return True


def _guide(collector: Collector, ask: Ask, say: Say, path: Path) -> bool:
    """依序帶使用者做完每一段。中途斷線或使用者不想繼續時回傳 False。"""
    for step in STEPS:
        say(f"\n({step.key}) {step.name}\n  {step.how}")
        ask("  按 Enter 開始：")
        if collector.is_lost.is_set():
            return False
        collector.begin(step)
        ask("  記錄中，做完按 Enter：")
        collector.end(completed=True)
        if collector.is_lost.is_set():
            return False
        say(f"  這一段收到轉動 {collector.count(TURN, step.key)} 包、171 共 {collector.count(GYRO, step.key)} 包。")
        _try_to_save(collector, path, say)
        if step.key == "b" and not collector.count(GYRO) and not _wants_to_continue(collector, ask, say):
            return False
    return True


def _wants_to_continue(collector: Collector, ask: Ask, say: Say) -> bool:
    say(f"\n到目前為止沒有收到陀螺儀封包（171）。{_why_no_gyro(collector.session)}")
    return not ask("要繼續嗎？直接按 Enter 繼續，輸入任何字再按 Enter 結束：").strip()


def _try_to_save(collector: Collector, path: Path, say: Say) -> bool:
    try:
        save(collector.session, path)
        return True
    except OSError as error:
        say(f"存檔失敗：{error}")
        return False


_SETTLE_SECONDS = 0.3


def ask_on_console(text: str) -> str:
    """先稍等並清掉已經按下的鍵，不小心連按兩次 Enter 才不會跳過下一段。"""
    time.sleep(_SETTLE_SECONDS)
    while msvcrt.kbhit():
        msvcrt.getwch()
    return input(text)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="測試方塊會不會送出陀螺儀資料。")
    parser.add_argument("--enable-gyro", action="store_true",
                        help="連上後送出一次開啟陀螺儀的指令（取自公開專案，未在這顆方塊驗證）")
    options = parser.parse_args(arguments)
    logging.getLogger("bleak").setLevel(logging.ERROR)       # 較低等級的記錄可能顯示方塊的位址
    return run(ProbeCube(options.enable_gyro), ask_on_console, print, output_folder())


if __name__ == "__main__":
    sys.exit(main())
