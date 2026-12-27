"""透過藍牙連接真方塊。實作 CubeSource。

藍牙在自己的執行緒執行，流程是：掃描 → 連線 → 確認金鑰 → 接收，斷線就從頭再來。
太久沒連上，或有人要求停止時，執行緒就結束。
"""
from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from contextlib import suppress

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

from core.cube_source import Connection, CubeListener
from core.orientation import Orientation
from sources.moyu_protocol import (
    BATTERY, INFO, NOTIFY_UUID, STATUS, WRITE_UUID,
    BatteryPacket, MoyuCipher, OrientationPacket, StatusPacket, TurnPacket, mac_from_name, parse_packet, request,
)
from sources.turn_tracker import TurnTracker

_NAME_PREFIX = "WCU_MY32"
_SCAN_SECONDS = 10.0


class BluetoothCube:
    def __init__(self, retry_seconds: float = 2.0, reply_seconds: float = 1.5, give_up_seconds: float = 30.0):
        self._retry_seconds = retry_seconds
        self._reply_seconds = reply_seconds
        self._give_up_seconds = give_up_seconds
        self._thread: threading.Thread | None = None
        self._tracker = TurnTracker()              # 重連後繼續用同一個，解題途中斷線時間才不會錯

    # ── CubeSource：由其他執行緒呼叫 ──

    def start(self, listener: CubeListener) -> None:
        if self._thread:
            return
        self._listener = listener
        self._is_ready = threading.Event()
        self._thread = threading.Thread(target=self._work, name="bluetooth", daemon=True)
        self._thread.start()
        self._is_ready.wait()

    def stop(self) -> None:
        thread = self._thread
        if thread:
            self._call(self._main_task.cancel)
            thread.join(timeout=5)

    def request_state(self) -> None:
        if self._thread:
            self._call(self._state_wanted.set)

    def _call(self, function: Callable[[], object]) -> None:
        """請藍牙執行緒執行 function。"""
        with suppress(RuntimeError):               # 剛好自己結束了，沒有事情要做
            self._loop.call_soon_threadsafe(function)

    # ── 以下都在藍牙執行緒 ──

    def _work(self) -> None:
        message = asyncio.run(self._run())
        self._thread = None                        # 先清掉再通知，收到通知的人才能立刻重新開始
        self._listener.on_connection(Connection.IDLE, message)

    async def _run(self) -> str:
        """一直重試到有人要求停止，或太久沒連上。回傳停止的原因，給使用者看。"""
        self._loop = asyncio.get_running_loop()
        self._main_task = asyncio.current_task()
        self._state_wanted = asyncio.Event()       # 需要方塊回報狀態時設定
        self._state_received = asyncio.Event()
        message = ""
        try:
            async with asyncio.timeout(self._give_up_seconds) as self._patience:
                self._is_ready.set()
                while True:
                    message = await self._run_once()
                    self._listener.on_connection(Connection.DISCONNECTED, message)
                    await asyncio.sleep(self._retry_seconds)
        except TimeoutError:
            return f"{self._give_up_seconds:g} 秒內沒有連上方塊，已停止。{message}"
        except asyncio.CancelledError:
            return ""                              # stop() 要求結束

    async def _run_once(self) -> str:
        """掃描並連線一次，直到斷線為止。回傳結束的原因，給使用者看。"""
        try:
            self._listener.on_connection(Connection.SEARCHING, "")
            device, advertisement = await _find_cube()
            if device is None:
                return "找不到方塊：請轉一下喚醒它，並確認手機 App 沒有連著"
            self._listener.on_connection(Connection.CONNECTING, "")
            return await self._communicate(device, candidate_macs(device, advertisement))
        except Exception as error:                 # 藍牙的錯誤種類很多；回報後重試，不讓執行緒中止
            if asyncio.current_task().cancelling():    # 要求停止或時間到的當下又出錯，仍然要停
                raise asyncio.CancelledError from error
            return f"藍牙發生問題：{error or type(error).__name__}"

    async def _communicate(self, device, macs: list[str]) -> str:
        disconnected = asyncio.Event()
        async with BleakClient(device, disconnected_callback=lambda _: disconnected.set()) as client:
            if not await self._find_working_key(client, macs):
                return "方塊沒有回應：請確認它沒有連著其他裝置"
            self._patience.reschedule(None)        # 連上之後不限時間
            try:
                self._listener.on_connection(Connection.CONNECTED, "")
                while not disconnected.is_set():
                    await _wait_for_any(disconnected, self._state_wanted)
                    if self._state_wanted.is_set() and not disconnected.is_set():
                        self._state_wanted.clear()
                        await self._send(client, STATUS)
            finally:                               # 斷線時送指令會丟出例外，也要重新開始計時
                self._patience.reschedule(self._loop.time() + self._give_up_seconds)
        return "連線中斷，正在重新連線"

    async def _find_working_key(self, client, macs: list[str]) -> bool:
        """不確定哪個 MAC 才對，所以逐一嘗試；金鑰正確時方塊才會回報狀態。"""
        if not macs:
            return False
        self._use_mac(macs[0])                     # 訂閱後隨時可能收到封包，要先有金鑰
        await client.start_notify(NOTIFY_UUID, self._on_notification)
        for mac in macs:
            self._use_mac(mac)
            for kind in (INFO, STATUS, BATTERY):
                await self._send(client, kind)
            if await self._is_state_received():
                return True
            await self._send(client, STATUS)       # 可能只是漏了一包，再問一次
            if await self._is_state_received():
                return True
        return False

    def _use_mac(self, mac: str) -> None:
        self._cipher = MoyuCipher(mac)
        self._tracker.forget()
        self._state_received.clear()
        self._state_wanted.clear()

    async def _is_state_received(self) -> bool:
        try:
            await asyncio.wait_for(self._state_received.wait(), self._reply_seconds)
            return True
        except TimeoutError:
            return False

    async def _send(self, client, kind: int) -> None:
        command = request(self._cipher, kind)
        try:
            await client.write_gatt_char(WRITE_UUID, command, response=True)
        except BleakError:                         # 有些方塊不支援「需回應」的寫入
            await client.write_gatt_char(WRITE_UUID, command, response=False)

    def _on_notification(self, _characteristic, data: bytearray) -> None:
        arrived_at = time.perf_counter()           # 第一件事就是記時間，不受後續處理影響
        try:
            packet = parse_packet(self._cipher.decrypt(bytes(data)))
        except ValueError:
            return                                 # 雜訊，或目前試的金鑰不對

        if isinstance(packet, StatusPacket):
            self._tracker.synchronize(packet.turn_count)
            self._listener.on_state(packet.facelets)
            self._state_received.set()
        elif isinstance(packet, BatteryPacket):
            self._listener.on_battery(packet.percent)
        elif isinstance(packet, TurnPacket):
            for notation, seconds in self._tracker.accept(packet, arrived_at):
                self._listener.on_turn(notation, seconds)
            if not self._tracker.is_synchronized:
                self._state_wanted.set()           # 遺失太多步，直接問方塊現在的樣子
        elif isinstance(packet, OrientationPacket) and self._state_received.is_set():      # 還不確定金鑰時不能信
            seconds = self._tracker.to_turn_time(arrived_at)
            self._listener.on_orientation(Orientation(seconds, packet.w, packet.x, packet.y, packet.z))


def candidate_macs(device, advertisement) -> list[str]:
    """可能的 MAC，最可靠的在前：廣播資料、系統位址、由名稱推導。"""
    candidates = [
        ":".join(f"{byte:02X}" for byte in reversed(data[-6:]))
        for data in advertisement.manufacturer_data.values() if len(data) >= 6
    ]
    if device.address.count(":") == 5:             # 有些系統給的是 UUID，不是 MAC
        candidates.append(device.address.upper())
    if by_name := mac_from_name(device.name):
        candidates.append(by_name)
    return list(dict.fromkeys(candidates))         # 去重複並保持順序


async def _find_cube():
    found = [None, None]

    def is_cube(device, advertisement) -> bool:
        if not (device.name or "").startswith(_NAME_PREFIX):
            return False
        found[1] = advertisement
        return True

    found[0] = await BleakScanner.find_device_by_filter(is_cube, timeout=_SCAN_SECONDS)
    return found


async def _wait_for_any(*events: asyncio.Event) -> None:
    waiting = [asyncio.ensure_future(event.wait()) for event in events]
    try:
        await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in waiting:
            task.cancel()
