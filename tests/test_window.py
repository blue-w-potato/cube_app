"""開啟真正的視窗，檢查 3D 畫面與 Python 模型一致，以及每個控制項都有作用。

會有一個視窗短暫出現，請不要在測試期間操作它。
"""
import ctypes
import json
import math
import time
import winreg

import pytest
import webview

from core.analysis import points_of, trend_of
from core.cube import SOLVED_FACELETS, Cube, parse_turn
from core.cube_source import Connection
from core.history import SolveHistory
from core.listener_group import ListenerGroup
from core.live_cube import LiveCube
from core.session import SolveSession
from core.solve import Solve, TimedMove
from core.stages import split_stages
from core.statistics import summarize
from tests.orientations import held
from tests.simulated_solves import crossing_solve, simulated_solves, solve_by
from tests.test_app import play_one_solve
from tests.test_analysis import KINDS, TOPIC_ROWS, TOPICS
from tests.test_live_cube import FakeSource
from tests.test_scramble import quarter_turns
from tests.test_session import Player
from ui.analysis_api import AnalysisApi
from ui.app_api import AppApi
from ui.appearance_api import AppearanceApi
from ui.live_api import LiveApi
from ui.payloads import shown_notation
from ui.records_api import RecordsApi
from ui.replay_api import ReplayApi
from ui.solve_api import SolveApi
from ui.window import create_window
from ui.window_theme import BACKGROUNDS


def _build_api(solves, source, theme=""):
    """和 main.py 相同的組裝，但資料由測試決定，不寫檔，解完也不修正正面。"""
    history, cube = SolveHistory(solves), LiveCube()
    session = SolveSession(history.add)
    return AppApi(
        ReplayApi(history, ["第 2 行：測試用訊息"]),
        LiveApi(cube, source, ListenerGroup(cube, session)),
        SolveApi(session, history),
        RecordsApi(history, lambda solve: None),
        AnalysisApi(history),
        AppearanceApi(theme, lambda chosen: None))


@pytest.fixture(scope="module")
def observed():
    """pywebview 一個程序適合只啟動一次，所以一次收集完，再分開檢查。"""
    solves = simulated_solves(60)
    source = FakeSource()
    unfinished = Solve(None, solves[0].scramble, solves[0].moves[:-1])
    # 一開始就選和電腦相反的主題，才分得出是照選擇還是照電腦
    opposite = "light" if _device_is_dark() else "dark"
    api = _build_api([*solves, unfinished], source, opposite)
    window = create_window(api)
    result = {"solves": solves, "before_loading": _watch_first_page(window)}

    def collect():
        try:
            result.update(_collect(window, solves, source, api))
        except Exception as error:
            result["error"] = error
        finally:
            window.destroy()

    webview.start(collect)
    if "error" in result:
        raise result["error"]
    return result


def _wait(window, expression, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if window.evaluate_js(expression):
            return
        time.sleep(0.05)
    raise TimeoutError(f"{expression}；頁面狀態：{window.evaluate_js('document.readyState')}")


def _collect(window, solves, source, api):
    js = window.evaluate_js
    _wait(window, "Boolean(window.app && window.app.replay.player.stepCount)")
    data = {"bounds": window_bounds(window), "rows": js(_ROWS), "statistics": js(_STATISTICS),
            "problems": js("document.querySelector('#problems').textContent")}

    # 分批在網頁裡跑完再一次取回，省下逐筆跨語言等待的時間
    data["facelets"] = []
    counts = [len(solve.steps) for solve in solves]
    for first in range(0, len(solves), 50):
        ids = list(range(first, min(first + 50, len(solves))))
        js(f"window.checked = null; (async () => {{ const batch = [];"
           f" for (const id of {ids}) {{ await app.replay.selectSolve(id);"
           f" const all = app.replay.player.stepCount, half = Math.floor(all / 2);"
           f" batch.push([0, half, all, half].map(count => {{ app.replay.player.seekToStep(count);"
           f" return app.view.readStickers(); }})); }} window.checked = batch; }})(); null")
        _wait(window, "window.checked !== null", timeout=20)
        data["facelets"] += js("window.checked")
    assert js("app.replay.player.stepCount") == counts[-1]

    click = lambda selector: js(f"document.querySelector('{selector}').click()")
    position = lambda: js("app.replay.player.position")
    steps = lambda: js("app.replay.player.stepsDone")

    click("#restart")
    data["after_restart"] = (position(), js("app.replay.player.isPlaying"))
    time.sleep(1)
    click("#play")                                   # 從頭之後是播放中，按一下變暫停
    paused_at = position()
    time.sleep(0.3)
    data["paused"] = (paused_at, position())

    js("app.replay.player.seekToStep(5)")
    click("#next")
    data["next"] = steps()
    click("#previous")
    data["previous"] = steps()
    data["steps"] = _collect_steps(js)

    data["speeds"] = {}
    for speed in ("0.5", "4"):
        js(f"app.replay.player.seekToStep(0); const s = document.querySelector('#speed');"
           f" s.value = '{speed}'; s.dispatchEvent(new Event('change')); null")
        # 時鐘用網頁自己的，避免跨語言呼叫的延遲影響量測
        js("window.t0 = performance.now(); window.p0 = app.replay.player.position; app.replay.player.play(); null")
        time.sleep(1)
        data["speeds"][speed] = js(
            "(app.replay.player.position - p0) / ((performance.now() - t0) / 1000)")
        js("app.replay.player.pause()")

    js("{ const t = document.querySelector('#timeline'); t.value = t.max;"
       " t.dispatchEvent(new Event('input')); } null")
    data["timeline_end"] = js("app.replay.player.stepsDone === app.replay.player.stepCount")

    data["orientations"] = [js(_ORIENTATION)]
    data["stages"] = _collect_stages(js, window, solves)
    data["half_turn"] = _collect_half_turn(js, window)
    data["step_list"] = _collect_step_list(js, window, solves)
    data["pose"] = _collect_pose(js, window, solves)
    data["analysis"] = _collect_analysis(js, window)
    data["live"] = _collect_live(js, window, solves[0], source)
    data["solve"] = _collect_solve(js, window, source, api)
    data["alignment"] = _collect_alignment(js, window, source)
    data["scroll"] = _collect_scroll(js, window, source, api)
    data["delete"] = _collect_delete(js, window)
    data["background"] = _collect_background(js, window, source, api)
    data["appearance"] = _collect_appearance(js, window)
    data["requests"] = js("performance.getEntriesByType('resource').map(e => e.name)")
    return data


def window_bounds(window):
    """視窗與螢幕可用範圍的（左, 上, 寬, 高），以及縮放比例。"""
    from System import Action
    from System.Windows.Forms import Screen
    found = []

    def read():
        form = window.native
        for box in (form.Bounds, Screen.FromControl(form).WorkingArea):
            found.append((box.X, box.Y, box.Width, box.Height))
        found.append(form._scale)
    window.native.Invoke(Action(read))
    return found


def _collect_steps(js):
    """讓第 5、6、7 步的時間相同，用按鈕走到底再走回來。"""
    return js("""(() => { const { player } = app.replay, original = player.stepTimes, walked = [];
        player.load(original.map((time, index) => (index === 5 || index === 6 ? original[4] : time)));
        for (const name of ['next', 'previous']) {
          for (let count = 0; count < player.stepCount; count += 1) {
            document.querySelector(`#${name}`).click(); walked.push(player.stepsDone);
          }
        }
        player.seekToStep(5); player.play(); player.pause();
        const { count, stepCount } = { count: player.stepsDone, stepCount: player.stepCount };
        player.load(original);
        return { walked, count, stepCount }; })()""")


def _collect_scroll(js, window, source, api):
    """清單捲到中間時多了一筆，看得到的第一筆與它的位置都不該改變。"""
    visible = """(() => { const list = document.querySelector('#solve-list'), top = list.getBoundingClientRect().top;
        const row = [...list.children].find(item => item.getBoundingClientRect().bottom > top);
        return [row.dataset.id, Math.round(row.getBoundingClientRect().top - top)]; })()"""
    js("document.querySelector('#solve-list').scrollTop = 1500; null")
    time.sleep(0.1)
    scrolled, before = js("document.querySelector('#solve-list').scrollTop"), js(visible)
    rows = js(_ROWS)
    play_one_solve(api, source)
    _wait(window, f"{_ROWS} === {rows + 1}")
    time.sleep(0.1)
    return scrolled, before, js(visible)


def _collect_background(js, window, source, api):
    """停在別的分頁時解題：原本沒有紀錄、正在看重播、正在看分析。"""
    rows = "document.querySelectorAll('#solve-list button').length"
    shown = """[document.querySelector('#solve-count').textContent, app.replay.selectedId, app.replay.player.stepsDone,
        document.querySelector('#solve-list [aria-pressed=true]').dataset.id, document.querySelector('#solve-list').scrollTop,
        document.activeElement.dataset.id ?? '']"""
    js("document.querySelector('[data-open=replay]').click()")
    _wait(window, "app.replay.isActive")
    play_one_solve(api, source)
    _wait(window, f"{rows} === 1 && app.replay.player.stepCount && !document.body.hasAttribute('data-empty')", timeout=1.5)
    first = api.solve.get_progress()["lastSolveId"]
    _wait(window, f"app.replay.selectedId === {first} && Boolean(app.replay.replay)")
    result = {"first": (first, js("app.replay.selectedId"))}

    js("app.replay.player.seekToStep(7); document.querySelector('#solve-list button').focus(); null")
    before = js(shown)
    play_one_solve(api, source)
    _wait(window, f"{rows} === 2 && document.querySelector('#mean').textContent !== '—'", timeout=1.5)
    result["watching"] = (before, js(shown))

    js("app.replay.player.seekToStep(3); app.replay.player.play(); null")
    play_one_solve(api, source)
    _wait(window, f"{rows} === 3", timeout=1.5)
    result["still_playing"] = js("[app.replay.player.isPlaying, app.replay.selectedId]")

    js("document.querySelector('[data-open=analysis]').click(); null")
    _wait(window, "app.analysis.isActive && document.querySelector('#chart-summary').textContent.includes('筆數 3')")
    choice = "[app.analysis.chosen.kind.key, app.analysis.chosen.topic.key, app.analysis.range]"
    before, mean = js(choice), js("document.querySelector('#mean').textContent")
    play_one_solve(api, source)
    _wait(window, "document.querySelector('#chart-summary').textContent.includes('筆數 4')", timeout=1.5)
    _wait(window, f"Math.abs(Number(document.querySelector('#mean').textContent)"
                  f" - {api.records.get_statistics()['mean']}) < 0.006")
    result["analysis"] = (before, js(choice))
    result["statistics"] = (js(_STATISTICS)[1], api.records.get_statistics()["mean"], mean)

    js("document.querySelector('[data-open=replay]').click(); null")
    _wait(window, f"{rows} === 4 && app.replay.selectedId === {api.solve.get_progress()['lastSolveId']}")

    # 處理新紀錄途中失敗一次，下一輪要補上
    js("""{ const api = app.solvePanel.replayApi, original = api.get_replay; window.lost = false;
        api.get_replay = () => { api.get_replay = original; window.lost = true; throw new Error('測試用'); }; } null""")
    play_one_solve(api, source)
    _wait(window, f"window.lost && {rows} === 5 && app.solvePanel.solveId === {api.solve.get_progress()['lastSolveId']}")

    # 詢問失敗一次之後，即時畫面仍要繼續更新
    js("""{ const api = app.solvePanel.solveApi, original = api.get_progress; window.failed = false;
        api.get_progress = () => { api.get_progress = original; window.failed = true; throw new Error('測試用'); }; } null""")
    _wait(window, "window.failed")
    js("document.querySelector('[data-open=live]').click(); null")
    turns = len(api.live._cube.state.turns)
    source.listener.on_turn("R", 1)
    _wait(window, f"app.live.turns.length === {turns + 1}")
    result["recovered"] = True
    return result


def _collect_stages(js, window, solves):
    """挑一筆七段都有的紀錄，逐一點擊每個階段；再選沒解完的那筆。"""
    chosen = next(i for i, s in enumerate(solves) if all(x.end_step > x.start_step for x in split_stages(s)))
    select = "window.ready = false; app.replay.selectSolve(%d).then(() => { window.ready = true; }); null"
    js(select % chosen)
    _wait(window, "window.ready")
    cards = "[...document.querySelectorAll('#stage-list button')]"
    result = {"chosen": chosen, "seconds": js(cards + ".map(c => c.querySelector('strong').textContent)")}
    result["clicked"] = js(cards + """.map(card => { card.click(); return [
        app.replay.player.stepsDone,
        document.querySelector('#stage-list [aria-current="step"] span').textContent]; })""")
    result["marks"] = js("document.querySelectorAll('#stage-bar .pause').length")

    js(select % len(solves))
    _wait(window, "window.ready")
    result["unfinished"] = js("[document.querySelector('#stage-message').hidden,"
                              " document.querySelectorAll('#stage-list button').length, app.replay.player.stepCount]")
    return result


def _collect_half_turn(js, window):
    """打開跨越階段的半轉那一筆：逐步走、停在半轉中間、點擊階段。資料直接給網頁，不加進清單。"""
    api = ReplayApi(SolveHistory([crossing_solve(), solve_by(["U", "D", "U"], [0, 0.05, 0.1])]), [])
    crossing, no_steps = json.dumps(api.get_replay(0)), json.dumps(api.get_replay(1))
    js("""window.half = null; (async () => {
        const { replay, view } = app, { player } = replay, { api, selectedId } = replay;
        const show = async (data) => {
          replay.api = { get_replay: async () => data };
          await replay.selectSolve(-1);
          replay.api = api;
        };
        await show(%s);
        const click = (name) => document.querySelector(name).click();
        const label = () => document.querySelector('#turn').textContent;
        const current = () => document.querySelector('#stage-list [aria-current=step] span')?.textContent;
        const result = { drawn: [view.readStickers()], labels: [label()] };
        for (let count = 0; count < player.stepCount; count += 1) {
          click('#next'); result.drawn.push(view.readStickers()); result.labels.push(label());
        }
        click('#previous'); result.back = player.stepsDone;
        player.seek(1.25);
        result.between = [player.stepsDone, label(), current()];
        // 轉到一半時，轉動的那一層繞軸轉了幾度（方塊自己的座標）
        const moving = view.pieces.find(({ object, settled }) => !object.matrix.equals(settled));
        const turned = moving.object.matrix.clone().multiply(moving.settled.clone().invert()).elements;
        result.angle = [player.nextStepProgress, Math.atan2(turned[6], turned[5]) * 180 / Math.PI];
        [...document.querySelectorAll('#stage-list button')][5].click();
        result.stage = [player.stepsDone, player.position, current()];
        result.titles = [...document.querySelectorAll('#stage-list button')].map((card) => card.title);
        player.seek(player.start);
        document.querySelectorAll('#stage-bar .segment')[2].dispatchEvent(new MouseEvent('click'));
        result.segment = [player.stepsDone, current()];

        await show(%s);                       // U、D、U：PLL 有秒數，但 0 步
        const pll = [...document.querySelectorAll('#stage-list button')][6];
        result.noSteps = [pll.disabled, pll.querySelector('strong').textContent, pll.title.includes('0 步'),
          document.querySelectorAll('#stage-bar .segment').length,
          [...document.querySelectorAll('#step-list small')].map((title) => title.textContent)];
        await replay.selectSolve(selectedId);
        window.half = result; })().catch((error) => { window.half = { error: String(error) }; }); null"""
       % (crossing, no_steps))
    _wait(window, "window.half !== null")
    return js("window.half")


def _collect_step_list(js, window, solves):
    """打開紀錄，用各種方式移動，再換成很長的、沒解完的，最後切換分頁。"""
    long = solve_by(["R2", "U2", "B2", "D2"] * 75)                      # 半轉的字最寬，粗體時最容易換行
    api = ReplayApi(SolveHistory([crossing_solve(), long]), [])
    crossing, long = json.dumps(api.get_replay(0)), json.dumps(api.get_replay(1))
    js("""window.listed = null; (async () => {
        const { replay } = app, { player } = replay, { api } = replay;
        const show = async (data) => {
          replay.api = { get_replay: async () => data };
          await replay.selectSolve(-1);
          replay.api = api;
        };
        const find = (name) => document.querySelector(name), click = (name) => find(name).click();
        const list = find('#step-list'), toggle = find('#toggle-steps');
        const buttons = () => [...list.querySelectorAll('button')];
        const groups = () => [...list.children].map((group) => [
          group.querySelector('small')?.textContent ?? '', [...group.querySelectorAll('button')].map((b) => b.textContent)]);
        const marked = () => buttons().flatMap((b, index) => (b.hasAttribute('aria-current') ? [index + 1] : []));
        const box = (name) => { const { top, bottom } = find(name).getBoundingClientRect(); return [top, bottom]; };
        const isShown = () => getComputedStyle(list).display !== 'none';
        const isInside = () => { const item = list.querySelector('[aria-current]').getBoundingClientRect();
          const area = list.getBoundingClientRect(); return item.top >= area.top && item.bottom <= area.bottom; };
        const result = { before: [isShown(), toggle.textContent, toggle.nextElementSibling.id], controls: [box('#controls')] };

        await show(%s);
        click('#toggle-steps');
        result.after = [isShown(), toggle.textContent];
        result.groups = groups();
        list.style.width = '150px';                                    // 變窄，逼出換行
        result.titlesStayWithSteps = [...list.querySelectorAll('small')].every((title) => {
          const [a, b] = [title, title.nextElementSibling].map((item) => item.getBoundingClientRect());
          return a.top < b.bottom && b.top < a.bottom; });
        list.style.width = '';
        const moves = { start: () => player.seek(player.start), next: () => click('#next'),
          drag: () => { const line = find('#timeline'); line.value = 1250; line.dispatchEvent(new Event('input')); },
          stage: () => document.querySelectorAll('#stage-list button')[5].click(), previous: () => click('#previous'),
          end: () => player.seek(player.end) };
        result.marked = Object.entries(moves).map(([name, move]) => { move(); return [name, player.stepsDone, marked()]; });
        player.seek(player.start); player.play();
        buttons()[6].click();
        result.clicked = [player.stepsDone, player.isPlaying, marked(), find('#turn').textContent];
        player.seek(1.9); player.play();
        const wasMarked = marked().join();
        await new Promise((resolve) => setTimeout(resolve, 600));
        player.pause();
        result.played = [wasMarked, marked(), player.stepsDone];

        await show(%s);
        await new Promise((resolve) => setTimeout(resolve, 100));      // 等方塊依新的高度重畫
        result.stillShown = isShown();
        result.boxes = [box('#step-list'), box('#cube'), box('#cube canvas'), box('#controls')];
        result.overflow = list.scrollHeight > list.clientHeight;
        result.visible = [300, 150, 1].map((count) => { player.seekToStep(count); return isInside(); });
        click('#toggle-steps'); player.seekToStep(300); click('#toggle-steps');
        result.visible.push(isInside());                               // 關著時移動，打開也要看得到
        const frames = () => new Promise((resolve) => setTimeout(resolve, 100));
        player.seekToStep(110);
        list.style.width = '300px'; await frames();                    // 換行位置變了，仍要看得到
        result.visible.push(isInside());
        list.style.width = '';
        const heights = () => [box('#cube')[1] - box('#cube')[0], list.clientHeight,
          box('main')[1] - box('#controls')[1]];                       // 最後一個是控制列下方剩多少，負的就是被切掉
        const resize = (width, height) => {                            // 主畫面是視窗扣掉左側 290 與頂端 42
          Object.assign(find('main').style, { width, height }); return frames(); };
        await resize('510px', '518px');           // 程式允許的最小視窗
        result.short = heights(); result.visible.push(isInside());
        await resize('621px', '422px');           // 1366×768、縮放 1.5 倍
        result.tiny = [heights()]; result.visible.push(isInside());
        click('#toggle-steps'); await frames(); result.tiny.push(heights()); click('#toggle-steps');
        await resize('', '');
        player.seek(player.start);
        result.backToTop = [list.scrollTop];
        player.seekToStep(300);
        await show(%s);
        result.backToTop.push(list.scrollTop);
        // 標示走過每一步，換行位置都不變
        const lines = () => buttons().map((item) => [item.offsetTop, item.offsetLeft]).join();
        const wrapped = new Set([lines()]);
        for (let count = 1; count <= player.stepCount; count += 1) { player.seekToStep(count); wrapped.add(lines()); }
        result.wraps = wrapped.size;
        const [plain, chosen] = [buttons()[0], list.querySelector('[aria-current]')].map((item) => getComputedStyle(item).borderColor);
        result.isMarkVisible = plain !== chosen;
        result.pageScroll = [document.scrollingElement.scrollTop, find('main').scrollTop];

        await replay.selectSolve(%d);                                  // 沒解完的那筆
        result.unfinished = groups();
        click('[data-open=analysis]');       // 不切到即時解題，免得開始連線
        result.inAnalysis = isShown();
        click('[data-open=replay]');
        result.backAgain = isShown();
        document.body.toggleAttribute('data-empty', true);
        result.whenEmpty = isShown();
        document.body.toggleAttribute('data-empty', false);
        click('#toggle-steps');
        result.closed = [isShown(), toggle.textContent];
        result.controls.push(box('#controls'));
        window.listed = result; })().catch((error) => { window.listed = { error: String(error.stack) }; }); null"""
       % (crossing, long, long, len(solves)))
    _wait(window, "window.listed !== null")
    return js("window.listed")


def _collect_pose(js, window, solves):
    """重播一筆有方向資料的紀錄。每 0.5 秒整顆水平轉 90 度，其中一筆用正負相反的四元數。"""
    solve = solve_by(["R", "U", "F", "L"], [0, 0.5, 1.0, 1.5])
    data = ReplayApi(SolveHistory([solve]), []).get_replay(0)
    turned = [_screen_rotation(90 * index) for index in range(5)]
    turned[2] = [-value for value in turned[2]]
    data["rotations"] = [[-0.5 + index * 0.5, *values] for index, values in enumerate(turned)]
    js("""window.posed = null; (async () => {
        const { replay, view } = app, { player } = replay, { api, selectedId } = replay;
        const toggle = document.querySelector('#follow-hands');
        const pose = () => view.cube.quaternion.toArray();
        const state = () => [toggle.disabled, toggle.getAttribute('aria-pressed'), toggle.title];
        const camera = () => view.camera.position.toArray();
        const cameras = { plain: camera() }, aimed = [];
        const checkAim = () => {                 // 鏡頭有沒有對準方塊的中心
          const from = view.camera.position.clone();
          aimed.push(view.camera.getWorldDirection(from.clone()).dot(from.normalize()) < -0.9999);
        };
        const result = { plain: [pose(), ...state()] };
        replay.api = { get_replay: async () => (%s) };
        await replay.selectSolve(-1);
        result.start = [pose(), ...state()];
        cameras.following = camera();
        result.sought = [-0.3, 0, 0.25, 0.75, 1.5].map((seconds) => { player.seek(seconds); return pose(); });
        result.steps = [2, 4, 1].map((count) => { player.seekToStep(count); return pose(); });
        const { rotations } = replay, first = rotations.times[0];
        result.edges = [first - 1, rotations.times.at(-1) + 1].map((seconds) => rotations.at(seconds).toArray());
        player.seek(0.25);
        toggle.click(); result.off = [pose(), ...state()]; cameras.off = camera(); checkAim();
        player.seek(0.75); result.stillOff = pose();
        toggle.click(); result.on = [pose(), ...state()]; cameras.on = camera(); checkAim();
        view.camera.position.set(6, 1, 8); view.controls.update();      // 拖曳過的視角，兩種各自記得
        player.seek(1); cameras.dragged = camera();
        toggle.click(); cameras.offAgain = camera();
        toggle.click(); cameras.onAgain = camera();
        view.camera.position.set(...cameras.following); view.controls.update();
        player.seek(player.start); player.play();
        await new Promise((resolve) => setTimeout(resolve, 400));
        result.played = [player.isPlaying, player.position, pose()];
        toggle.click(); toggle.click(); result.playedOn = player.isPlaying;
        player.pause();
        replay.api = api;
        await replay.selectSolve(selectedId);
        result.after = pose(); cameras.after = camera(); result.cameras = cameras; result.aimed = aimed;
        window.posed = result; })().catch((error) => { window.posed = { error: String(error) }; }); null"""
       % json.dumps(data))
    _wait(window, "window.posed !== null")
    return js("window.posed")


def _screen_rotation(degrees):
    """固定角度再繞畫面的上下軸轉幾度，x、y、z、w。"""
    half = math.radians(degrees) / 2
    return [math.sin(half), 0.0, math.cos(half), 0.0]


def _collect_alignment(js, window, source):
    """在即時畫面走完對齊提示的每一種情形。"""
    listener, now = source.listener, [500.0]
    prompt = """(() => { const box = document.querySelector('#alignment-prompt');
        return [getComputedStyle(box).display === 'none', box.querySelector('strong').textContent, document.querySelector('#skip-alignment').hidden]; })()"""
    pose = "app.view.cube.quaternion.toArray()"
    toggle = "(() => { const b = document.querySelector('#follow-hands'); return [b.disabled, b.title]; })()"
    is_open = "!document.querySelector('#alignment-prompt').hidden"

    def hold(front, *turns, seconds=0.6):
        for _ in range(round(seconds / 0.05)):
            now[0] += 0.05
            listener.on_orientation(held(front, *turns, seconds=now[0]))

    js("document.querySelector('[data-open=live]').click(); null")
    listener.on_connection(Connection.CONNECTED, "")
    _wait(window, "app.live.isActive && app.live.connection === 'connected'")
    time.sleep(0.1)
    result = {"without_gyro": (js(prompt), js("document.querySelector('#align').disabled"), js(toggle))}

    hold(70, ("x", 90), seconds=0.05)
    _wait(window, is_open)
    result["asking"] = (js(prompt), js("document.querySelector('#align').disabled"), js(pose), js(toggle))
    hold(70)
    _wait(window, "document.querySelector('#alignment-title').textContent === '已對齊'")
    result["done"] = (js(prompt), js(toggle))
    _wait(window, "document.querySelector('#alignment-prompt').hidden", timeout=2)
    result["aligned_pose"] = js(pose)

    # 突然轉 90 度：中途看得到動畫，而且很快追上
    js("""window.follow = []; { const show = app.live.rotationFollower.show;
        app.live.rotationFollower.show = (rotation) => {
          window.follow.push([performance.now(), rotation.toArray()]); show(rotation); }; } null""")
    hold(70, ("z", 90), seconds=0.05)
    time.sleep(0.6)
    result["follow"] = js("window.follow")
    result["stopped"] = not js("app.live.rotationFollower.isRunning")
    result["turned_pose"] = js(pose)

    js("document.querySelector('#align').click()")
    _wait(window, is_open)
    result["asked_again"] = js(prompt)
    # 最小視窗又顯示上一次結果時，方塊的區域最矮
    boxes = """['#cube', '#alignment-prompt', '#skip-alignment', '#follow-hands'].map((name) => {
        const { left, top, right, bottom } = document.querySelector(name).getBoundingClientRect();
        return [left, top, right, bottom]; })"""
    result["boxes"] = [js(boxes)]
    window.resize(800, 560)
    time.sleep(0.5)
    result["boxes"].append(js(boxes))
    result["has_result"] = not js("document.querySelector('#result').hidden")
    window.resize(1100, 760)
    time.sleep(0.3)
    js("document.querySelector('[data-open=replay]').click(); null")
    _wait(window, "app.replay.isActive")
    result["asking_in_replay"] = js(prompt)
    hold(70, ("z", 180), seconds=0.05)                      # 離開時又轉了 90 度，回來時要直接到位
    js("window.follow = []; document.querySelector('[data-open=live]').click(); null")
    _wait(window, "app.live.isActive && window.follow.length >= 2")
    time.sleep(0.3)
    result["returned"] = js("window.follow")
    hold(70, ("z", 90), seconds=0.05)
    time.sleep(0.5)
    js("document.querySelector('#skip-alignment').click()")
    _wait(window, "document.querySelector('#alignment-prompt').hidden")
    result["skipped"] = js(prompt)
    result["skipped_pose"] = js(pose)

    listener.on_connection(Connection.DISCONNECTED, "")
    _wait(window, "document.querySelector('#align').disabled")
    result["disconnected_pose"] = js(pose)
    js("document.querySelector('[data-open=replay]').click(); null")
    _wait(window, "app.replay.isActive")
    result["in_replay"] = (js(pose), js("getComputedStyle(document.querySelector('#alignment-prompt')).display"))
    js("document.querySelector('[data-open=live]').click(); null")
    _wait(window, "app.live.isActive")
    result["back_pose"] = js(pose)
    listener.on_connection(Connection.CONNECTED, "")
    js("document.querySelector('[data-open=replay]').click(); null")
    _wait(window, "app.replay.isActive")
    return result


def _collect_analysis(js, window):
    """展開兩個選單，逐一選每種組合，再切換範圍。"""
    js("document.querySelector('[data-open=analysis]').click()")
    _wait(window, "document.querySelector('#chart svg')")
    start = js("[...document.querySelectorAll('#choices [data-menu]')].map(item => item.textContent.trim())")
    result = {"cube_hidden": js("getComputedStyle(document.querySelector('#cube')).display === 'none'"), "start": start}
    js("""window.hover = (item, type) => item.dispatchEvent(new MouseEvent(type));
        window.trigger = name => document.querySelector(`#choices [data-menu=${name}]`);
        window.optionsOf = name => [...document.querySelectorAll(`#options-${name} button`)];
        window.openMenus = () => [...document.querySelectorAll('#choices .options')].filter(item => !item.hidden)
          .map(item => item.id); null""")
    result["rows"] = {}
    for name in ("kind", "topic"):
        js(f"hover(trigger('{name}'), 'mouseenter')")
        _wait(window, f"openMenus().join() === 'options-{name}'")
        rows = {}
        for title, top, left in js(f"""optionsOf('{name}').map(item => {{ const box = item.getBoundingClientRect();
                return [item.textContent, Math.round(box.top), Math.round(box.left)]; }})"""):
            rows.setdefault(top, []).append((left, title))
        result["rows"][name] = [[title for _, title in sorted(rows[top])] for top in sorted(rows)]
    result["below"] = js("""document.querySelector('#options-topic').getBoundingClientRect().top
        >= trigger('topic').getBoundingClientRect().bottom""")
    js("hover(document.querySelector('#choices'), 'mouseleave')")
    result["after_leaving"] = js("openMenus()")
    js("trigger('kind').click()")
    result["after_click"] = js("openMenus()")
    js("trigger('kind').dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))")
    result["after_escape"] = js("openMenus()")
    result["touching"] = js("""['kind', 'topic'].map(name => Math.abs(trigger(name).getBoundingClientRect().top
        - document.querySelector('.chart-tabs').getBoundingClientRect().bottom))""")

    result["shown"] = []
    for kind in range(len(KINDS)):
        for topic in range(len(TOPICS)):
            js(f"optionsOf('kind')[{kind}].click(); optionsOf('topic')[{topic}].click(); null")
            _wait(window, f"""document.querySelector('#chart').dataset.kind === optionsOf('kind')[{kind}].dataset.key
                && document.querySelector('#chart').dataset.topic === optionsOf('topic')[{topic}].dataset.key""")
            result["shown"].append(js("""[trigger('kind').textContent.trim(), trigger('topic').textContent.trim(),
                openMenus().length, document.querySelectorAll('#chart .point').length,
                document.querySelectorAll('#chart .bar').length, document.querySelectorAll('#chart .trend').length,
                document.querySelectorAll('#chart .best').length, document.querySelector('#chart-message').textContent,
                document.querySelector('#chart-summary').textContent, !document.querySelector('#trend').hidden]"""))
    result["trend"] = _collect_trend(js, window)
    js("optionsOf('topic')[0].click(); document.querySelector('[data-range=\"12\"]').click()")
    _wait(window, "document.querySelector('#chart').dataset.range === '12'")
    result["recent_bars"] = js("[...document.querySelectorAll('#chart .count')].map(item => Number(item.textContent))")
    result["scale"] = js("""(() => { const box = item => item.getBoundingClientRect();
        const lines = [...document.querySelectorAll('#chart .grid')].map(item => Math.round(box(item).top));
        const bars = [...document.querySelectorAll('#chart .bar')];
        return { ticks: [...document.querySelectorAll('#chart .tick')].map(item => Number(item.textContent)), lines,
          floor: Math.round(box(bars[0]).bottom), top: Math.round(Math.min(...bars.map(item => box(item).top))) }; })()""")
    result["outside"] = js("""(() => { const area = document.querySelector('#chart svg').getBoundingClientRect();
        return [...document.querySelectorAll('#chart text, #chart .bar')].filter(item => {
          const box = item.getBoundingClientRect();
          return box.left < area.left - 1 || box.right > area.right + 1 || box.top < area.top - 1
            || box.bottom > area.bottom + 1; }).length; })()""")
    js("document.querySelector('[data-open=replay]').click()")
    return result


def _collect_trend(js, window):
    """量回歸線與範圍的位置，換算回數值。"""
    js("optionsOf('kind')[0].click(); optionsOf('topic')[1].click(); null")
    _wait(window, "document.querySelector('#chart').dataset.topic === 'single' && document.querySelector('#chart .trend')")
    result = js("""(() => { const all = name => [...document.querySelectorAll(`#chart ${name}`)];
        const ticks = all('.tick'), grid = all('.grid'), height = item => Number(item.getAttribute('y1'));
        const [low, high] = [0, ticks.length - 1].map(at => [Number(ticks[at].textContent), height(grid[at])]);
        const value = y => low[0] + (y - low[1]) / (high[1] - low[1]) * (high[0] - low[0]);
        const [line] = all('.trend'), [band] = all('.trend-band'), dots = all('.point');
        const at = (item, name) => Number(item.getAttribute(name));
        const corners = band.getAttribute('points').split(' ').map(pair => pair.split(',').map(Number));
        return { line: [value(at(line, 'y1')), value(at(line, 'y2'))], ends: [at(line, 'x1'), at(line, 'x2')],
          dots: [at(dots[0], 'cx'), at(dots.at(-1), 'cx')], band: corners.map(([, y]) => value(y)),
          inside: corners.every(([, y]) => y >= high[1] - 0.5 && y <= low[1] + 0.5),
          dashed: getComputedStyle(line).strokeDasharray !== 'none',
          texts: ['improvement', 'stability'].map(name => document.querySelector(`#${name}`).textContent) }; })()""")
    js("optionsOf('kind')[1].click()")                # 接下來要檢查長條圖
    return result


def _collect_live(js, window, solve, source):
    """切到即時連線，用假方塊送出真實紀錄裡的步驟。"""
    text = lambda name: js(f"document.querySelector('#{name}').textContent")
    waiting = "document.querySelector('#cube').classList.contains('waiting')"
    caught_up = "app.live.follower.turnsDone === {0} && app.live.turns.length === {0}"
    result = {"not_started": source.listener is None}
    js("document.querySelector('[data-open=live]').click()")
    _wait(window, "app.live.isActive")
    deadline = time.monotonic() + 3
    while source.listener is None and time.monotonic() < deadline:
        time.sleep(0.01)
    listener = source.listener

    listener.on_connection(Connection.DISCONNECTED, "找不到方塊")
    _wait(window, "document.querySelector('#connection-message').textContent === '找不到方塊'")
    result["waiting_before"] = js(waiting)

    listener.on_state(solve.scramble)
    listener.on_battery(77)
    listener.on_connection(Connection.CONNECTED, "")
    _wait(window, f"!{waiting}")
    result["start"] = js("app.view.readStickers()")

    # 每秒 20 步，比人手還快
    started = time.monotonic()
    for index, move in enumerate(solve.moves):
        time.sleep(max(0, started + index * 0.05 - time.monotonic()))
        listener.on_turn(move.notation, move.seconds)
    sent = time.monotonic()
    _wait(window, caught_up.format(len(solve.moves)))
    result["lag"] = time.monotonic() - sent
    result["end"] = js("app.view.readStickers()")
    result["texts"] = [text("connection"), text("battery"), text("last-turn"), text("connection-message")]

    js("document.querySelector('#resynchronize').click()")
    js("document.querySelector('#mark-solved').click()")
    _wait(window, caught_up.format(0))
    result["marked"] = js("app.view.readStickers()")
    result["state_requests"] = source.state_requests

    # 切回重播，即時方塊在背景轉了一步，再切回來
    js("document.querySelector('[data-open=replay]').click()")
    result["replay_again"] = js("(app.replay.player.seekToStep(0), app.view.readStickers())")
    result["replay_again_end"] = js("(app.replay.player.seekToStep(Infinity), app.view.readStickers())")
    listener.on_turn("R", 1)
    js("document.querySelector('[data-open=live]').click()")
    _wait(window, caught_up.format(1))
    result["live_again"] = js("app.view.readStickers()")

    # 中斷之後，切換頁籤不會自動連線，要按按鈕
    toggle = "document.querySelector('#toggle-connection')"
    result["toggle"] = [text("toggle-connection")]
    js(f"{toggle}.click()")
    _wait(window, f"{toggle}.textContent === '連線' && !{toggle}.disabled")
    result["toggle"] += [text("connection"), js(waiting)]
    js("document.querySelector('[data-open=replay]').click()")
    js("document.querySelector('[data-open=live]').click()")
    time.sleep(0.2)
    result["stays_stopped"] = source.listener is None
    listener.on_connection(Connection.IDLE, "已停止連線")
    _wait(window, "document.querySelector('#connection-message').textContent === '已停止連線'")
    js(f"{toggle}.click()")
    deadline = time.monotonic() + 3
    while source.listener is None and time.monotonic() < deadline:
        time.sleep(0.01)
    result["started_again"] = source.listener is listener
    listener.on_connection(Connection.SEARCHING, "")
    _wait(window, f"{toggle}.textContent === '取消連線'")
    result["message_after_restart"] = text("connection-message")

    listener.on_connection(Connection.DISCONNECTED, "連線中斷")
    _wait(window, waiting)
    js("document.querySelector('[data-open=replay]').click()")
    result["waiting_in_replay"] = js(waiting)
    return result


def _collect_solve(js, window, source, api):
    """用假方塊在畫面上走完一次：轉錯、修正、打亂、計時、結果、打開重播。"""
    text = lambda name: js(f"document.querySelector('#{name}').textContent")
    phase = "document.querySelector('#solve-panel').dataset.phase === '{}'"
    steps = "document.querySelector('#scramble-steps').dataset.steps"
    player, result = Player(), {}
    player.session = source.listener
    player.connect()
    source.listener.on_connection(Connection.CONNECTED, "")
    time.sleep(0.1)                                # 讓前一段測試的最後一次更新先結束
    js(f"{steps} = ''")                            # 清掉舊的打亂，才不會把它當成新的
    js("document.querySelector('[data-open=live]').click()")
    _wait(window, f"{steps} !== '' && " + phase.format("scrambling"))
    orientations = [js(_ORIENTATION)]
    result["steps"] = js("document.querySelectorAll('#scramble-steps li').length")

    first = text("next-turn")
    wrong = "F" if first[0] not in "FB" else "R"
    player.turn(shown_notation(wrong))             # 照畫面的拿法轉，方塊回報的是另一個名字
    _wait(window, f"document.querySelector('#next-turn').textContent === \"{wrong}'\"")
    result["correction"] = text("headline")
    player.turn(shown_notation(wrong + "'"))
    _wait(window, f"document.querySelector('#next-turn').textContent === \"{first}\"")

    for step in js("[...document.querySelectorAll('#scramble-steps li')].map(item => item.textContent)"):
        for turn in quarter_turns(shown_notation(step)):
            player.turn(turn)
    _wait(window, phase.format("ready"))
    orientations.append(js(_ORIENTATION))
    result["orientations"] = orientations
    result["button"] = text("restart-solve")
    player.time = time.perf_counter()              # 畫面上的計時和真實時鐘相比
    player.undo_all(keep=len(player.turned) - 1)
    _wait(window, phase.format("solving"))
    time.sleep(0.3)
    result["timer"] = (float(text("timer")), time.perf_counter() - player.time)
    for _ in range(4):                             # 很快的四次，是兩步半轉；轉完等於沒轉
        player.turn("U", gap=0.1)
    player.undo_all()
    _wait(window, "!document.querySelector('#result').hidden && " + phase.format("scrambling"))
    result["summary"] = text("result-summary")
    result["listed"] = api.replay.get_history()["solves"][0]
    result["new_best"] = not js("document.querySelector('#new-best').hidden")
    result["best"] = text("best")

    # 選最後一個沒跳過的階段，確認真的跳到中間而不是開頭
    pick = "[...document.querySelectorAll('#result-stages button')].filter(card => !card.disabled).at(-1)"
    js(f"window.picked = {pick}.querySelector('span').textContent; {pick}.click(); null")
    _wait(window, "app.replay.isActive && app.replay.player.stepsDone > 0"
                  " && document.querySelector('#stage-list [aria-current=step]')")
    result["replay"] = js("[window.picked, document.querySelector('#stage-list [aria-current=step] span').textContent,"
                          " document.querySelectorAll('#solve-list button').length,"
                          " document.querySelector('#solve-list button').getAttribute('aria-pressed')]")
    result["row"] = js("document.querySelector('#solve-list button').textContent")

    # 總秒數是 0 的紀錄沒有 TPS；資料直接給面板，看完再換回來
    instant = Solve(None, SOLVED_FACELETS, (TimedMove("R", 0.0),))
    js("""window.instant = null; (async () => {
        const panel = app.solvePanel, { replayApi } = panel;
        panel.replayApi = { get_replay: async () => (%s) };
        panel.solveId = -1; await panel.refresh();
        const shown = document.querySelector('#result-summary').textContent;
        panel.replayApi = replayApi;
        panel.solveId = -1; await panel.refresh();
        window.instant = shown; })().catch((error) => { window.instant = String(error); }); null"""
       % json.dumps(ReplayApi(SolveHistory([instant]), []).get_replay(0)))
    _wait(window, "window.instant !== null")
    result["instant"] = js("window.instant")
    return result


# 黃、綠、橘三個中心在畫面上的位置：上、前、右
_ORIENTATION = """(() => { app.view.cube.updateMatrixWorld(); const m = app.view.cube.matrixWorld.elements;
    return ['D', 'F', 'L'].map(face => { const [x, y, z] = app.view.readStickers().find(
        s => s.color === face && s.position.filter(Boolean).length === 1).position;
      return [0, 1, 2].map(row => Math.round(m[row] * x + m[4 + row] * y + m[8 + row] * z) + 0); }); })()"""
_ROWS = "document.querySelectorAll('#solve-list button').length"
_STATISTICS = """[...document.querySelectorAll('#best, #mean, #tps, #averages td')].map(item => item.textContent)"""


def _collect_delete(js, window):
    """點歷史最快、取消刪除、刪除，最後刪到一筆都不剩。"""
    text = lambda name: js(f"document.querySelector('#{name}').textContent")
    click = lambda name: js(f"document.querySelector('#{name}').click()")
    selected = "document.querySelector('#solve-list [aria-pressed=true] strong').textContent"
    result = {}
    best = text("best")
    click("best")
    _wait(window, f"{selected} === '{best} 秒'")
    result["best_is_selected"] = True

    click("delete-solve")
    result["question"] = (best, text("delete-question"))
    click("cancel-delete")
    result["after_cancel"] = js(_ROWS)
    click("delete-solve")
    click("confirm-delete")
    _wait(window, f"{_ROWS} === {result['after_cancel'] - 1} && {selected} !== '{best} 秒'")
    _wait(window, f"document.querySelector('#best').textContent !== '{best}'")
    result["closed"] = not js("document.querySelector('#delete-dialog').open")

    # 同一瞬間連點兩筆，後點的那筆還在載入時就按刪除
    js("""{ const rows = document.querySelectorAll('#solve-list button');
          window.wanted = rows[3].querySelector('strong').textContent;
          rows[2].click(); rows[3].click();
          document.querySelector('#delete-solve').click(); } null""")
    result["while_loading"] = (js("window.wanted"), text("delete-question"))
    click("cancel-delete")

    js("""window.emptied = false; (async () => {
        while (document.querySelectorAll('#solve-list button').length) {
          const rows = document.querySelectorAll('#solve-list button').length;
          document.querySelector('#delete-solve').click();
          document.querySelector('#confirm-delete').click();
          while (document.querySelectorAll('#solve-list button').length === rows
                 || document.querySelector('#delete-dialog').open) await new Promise(r => setTimeout(r, 5));
          await new Promise(r => setTimeout(r, 20));
        }
        window.emptied = true; })(); null""")
    _wait(window, "window.emptied && document.querySelector('#best').disabled", timeout=20)
    shown = "['#empty', '#cube', '#controls'].map(name => getComputedStyle(document.querySelector(name)).display !== 'none')"
    result["empty"] = (js(shown), js(_STATISTICS))
    js("document.querySelector('[data-open=analysis]').click()")
    _wait(window, "document.querySelector('#chart-message').textContent !== ''")
    result["empty_chart"] = js("""[document.querySelector('#chart').childElementCount,
        document.querySelector('#chart-progress').hidden, document.querySelector('#chart-summary').textContent]""")
    js("document.querySelector('[data-open=replay]').click()")
    click("start-solving")
    _wait(window, "app.live.isActive")
    result["live_after_empty"] = js(shown)
    result["old_result_hidden"] = js("document.querySelector('#result').hidden")
    return result


def _device_is_dark():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except FileNotFoundError:
        return False


def _title_bar_is_dark(window):
    value = ctypes.c_int(-1)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(window.native.Handle.ToInt32(), 20, ctypes.byref(value), 4)
    return value.value == 1


def _watch_first_page(window):
    """記下網頁開始載入那一刻的狀態，確認不會先閃過另一種主題。"""
    seen = {}

    def on_navigation(sender, args):
        if not seen:
            blank = sender.DefaultBackgroundColor
            seen.update(theme=args.Uri.split("#")[1],
                        blank=f"#{blank.R:02x}{blank.G:02x}{blank.B:02x}", title_bar=_title_bar_is_dark(window))

    def before_show():
        window.native.browser.webview.NavigationStarting += on_navigation
    window.events.before_show += before_show
    return seen


def _collect_appearance(js, window):
    """量頂端列的位置、操作外觀選單，再逐一切換主題。"""
    js("""document.querySelector('[data-open=replay]').click();
        window.toggle = document.querySelector('#appearance-toggle');
        window.menu = document.querySelector('#appearance-menu');
        window.themes = () => [...menu.querySelectorAll('button')]; null""")
    _wait(window, "app.replay.isActive && themes().length === 3")
    layout = """(() => { const box = item => { const { left, right, top, bottom } = item.getBoundingClientRect();
            return { left, right, top, bottom }; };
        return { names: [toggle, ...document.querySelectorAll('.tabs button')].map(item => item.textContent.trim()),
          boxes: [toggle, ...document.querySelectorAll('.tabs button')].map(box), width: innerWidth, height: innerHeight,
          bar: box(document.querySelector('.top-bar')), side: box(document.querySelector('aside')),
          covering: getComputedStyle(document.querySelector('.tabs [aria-pressed=false]')).backgroundColor,
          main: box(document.querySelector('main')), scroll: document.documentElement.scrollWidth }; })()"""
    result = {"layout": js(layout)}
    window.resize(800, 560)
    _wait(window, "innerWidth < 850")
    result["small_layout"] = js(layout)
    window.resize(1100, 760)

    is_open = "[!menu.hidden, toggle.getAttribute('aria-expanded')]"
    checked = "themes().filter(item => item.getAttribute('aria-pressed') === 'true').map(item => item.textContent)"
    result["at_start"] = (js(is_open), js(checked), js(_IS_DARK), _title_bar_is_dark(window))
    js("toggle.click()")
    result["opened"] = (js(is_open), js("menu.getBoundingClientRect().top >= toggle.getBoundingClientRect().bottom"))
    result["closed_by"] = []
    for action in ("toggle.click()", "document.querySelector('main').click()",
                   "themes()[0].dispatchEvent(new FocusEvent('focusout', { relatedTarget: document.body, bubbles: true }))",
                   "themes()[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))"):
        js("if (menu.hidden) toggle.click(); themes()[0].focus(); null")
        js(action + "; null")
        result["closed_by"].append(js(is_open)[0])
    result["focus_after_escape"] = js("document.activeElement === toggle")

    result["chosen"] = []
    for index, dark in enumerate((_device_is_dark(), True, False)):
        js(f"toggle.click(); themes()[{index}].click(); null")
        _wait(window, f"menu.hidden && themes()[{index}].getAttribute('aria-pressed') === 'true' && {_IS_DARK} === {str(dark).lower()}")
        result["chosen"].append((js(checked), js(_IS_DARK), _title_bar_is_dark(window), js("getComputedStyle(document.body).backgroundColor")))
    return result


_IS_DARK = "(getComputedStyle(document.body).backgroundColor === 'rgb(22, 25, 31)')"


def _as_set(drawn):
    return {(tuple(s["position"]), tuple(s["normal"]), s["color"]) for s in drawn}


def test_live_cube_follows_every_turn(observed):
    live, solve = observed["live"], observed["solves"][0]
    turned = Cube()
    turned.turn(parse_turn("R"))
    assert _as_set(live["start"]) == set(Cube(solve.scramble).stickers())
    assert _as_set(live["end"]) == set(Cube().stickers())
    assert _as_set(live["marked"]) == set(Cube().stickers())
    assert _as_set(live["live_again"]) == set(turned.stickers())
    assert live["lag"] < 0.5


def test_live_status_and_buttons(observed):
    live, solve = observed["live"], observed["solves"][0]
    assert live["not_started"]                     # 沒切過去就不碰藍牙
    assert live["waiting_before"] and not live["waiting_in_replay"]
    assert live["texts"] == ["已連線", "77%", shown_notation(solve.moves[-1].notation), ""]
    assert live["state_requests"] == 1


def test_replay_still_works_after_live(observed):
    unfinished = observed["solves"][0]             # 最後選的是沒解完的那筆，打亂狀態相同
    cube = Cube(unfinished.scramble)
    assert _as_set(observed["live"]["replay_again"]) == set(cube.stickers())
    for move in unfinished.moves[:-1]:
        cube.turn(parse_turn(move.notation))
    assert _as_set(observed["live"]["replay_again_end"]) == set(cube.stickers())


def test_every_solve_is_drawn_like_the_python_model(observed):
    assert any(len(solve.steps) < len(solve.moves) for solve in observed["solves"])       # 有半轉
    for solve, (start, middle, end, back) in zip(observed["solves"], observed["facelets"], strict=True):
        cube, expected = Cube(solve.scramble), {0: solve.scramble}
        for count, step in enumerate(solve.steps, 1):
            for turn in step.turns:
                cube.turn(parse_turn(turn.notation))
            expected[count] = cube.facelets()
        half = len(solve.steps) // 2
        for count, drawn in ((0, start), (half, middle), (len(solve.steps), end), (half, back)):
            stickers = {(tuple(s["position"]), tuple(s["normal"]), s["color"]) for s in drawn}
            assert stickers == set(Cube(expected[count]).stickers())


def test_history_and_problems_are_shown(observed):
    assert observed["rows"] == 61          # 含一筆沒解完的
    assert "第 2 行" in observed["problems"]


def test_play_and_pause(observed):
    position, playing = observed["after_restart"]
    assert playing and position < 0.5
    before, after = observed["paused"]
    assert before > 0.3 and before == after


def test_step_buttons(observed):
    assert (observed["next"], observed["previous"]) == (6, 5)


def test_speed_changes_playback_rate(observed):
    assert observed["speeds"]["0.5"] == pytest.approx(0.5, rel=0.15)
    assert observed["speeds"]["4"] == pytest.approx(4, rel=0.15)


def test_timeline(observed):
    assert observed["timeline_end"]


def test_yellow_is_always_on_top_and_green_in_front(observed):
    shown = observed["orientations"] + observed["solve"]["orientations"]
    assert shown == [[[0, 1, 0], [0, 0, 1], [1, 0, 0]]] * 3


def test_nothing_is_loaded_from_the_internet(observed):
    assert observed["requests"]
    assert all(url.startswith("http://127.0.0.1:") for url in observed["requests"])


def test_stage_panel_matches_the_analysis(observed):
    shown = observed["stages"]
    solve = observed["solves"][shown["chosen"]]
    stages = split_stages(solve)
    assert shown["seconds"] == [f"{stage.seconds:.2f}" for stage in stages]
    assert shown["clicked"] == [[stage.start_step, stage.name] for stage in stages]
    assert shown["marks"] == len(solve.pauses)


def test_half_turn_is_replayed_as_one_step(observed):
    shown, solve = observed["half_turn"], crossing_solve()
    assert "error" not in shown, shown
    cube = Cube(solve.scramble)
    assert _as_set(shown["drawn"][0]) == set(cube.stickers())
    for step, drawn in zip(solve.steps, shown["drawn"][1:], strict=True):
        for turn in step.turns:
            cube.turn(parse_turn(turn.notation))
        assert _as_set(drawn) == set(cube.stickers())
    assert shown["labels"][0] == "第 0 / 10 步　打亂狀態"
    assert shown["labels"][4] == "第 4 / 10 步　L2" and shown["back"] == 9

    # 兩次 R' 之間：還沒算完成，正在連續轉 180 度，方向和 R' 相同
    assert shown["between"] == [3, "第 3 / 10 步　D", "F2L 4"]
    progress, angle = shown["angle"]
    assert progress == pytest.approx(2 / 3) and angle == pytest.approx(120, abs=0.1)


def test_clicking_a_stage_that_starts_inside_a_half_turn(observed):
    shown = observed["half_turn"]
    assert shown["stage"] == [4, 1.3, "OLL"]
    assert "3 步" in shown["titles"][4] and "6 步" in shown["titles"][5]
    assert shown["segment"] == [4, "OLL"]


def test_stage_with_time_but_no_steps_is_not_shown_as_skipped(observed):
    assert observed["half_turn"]["noSteps"] == [False, "0.05", True, 2, ["十字"]]


def test_step_list_shows_every_step_by_stage(observed):
    shown = observed["step_list"]
    assert "error" not in shown, shown["error"]
    assert shown["before"] == [False, "顯示紀錄", "restart"]
    assert shown["after"] == [True, "隱藏紀錄"] and shown["closed"] == [False, "顯示紀錄"]
    assert shown["groups"] == [["十字", ["U"]], ["F2L 4", ["L", "D", "L2"]], ["OLL", ["D'", "L", "D'", "L'", "D2", "L"]]]
    assert shown["titlesStayWithSteps"]
    first = observed["solves"][0]
    steps = Solve(None, first.scramble, first.moves[:-1]).steps
    assert shown["unfinished"] == [["", [shown_notation(step.notation) for step in steps]]]


def test_step_list_marks_the_latest_step(observed):
    shown = observed["step_list"]
    assert shown["marked"] == [["start", 0, []], ["next", 1, [1]], ["drag", 3, [3]], ["stage", 4, [4]],
                               ["previous", 3, [3]], ["end", 10, [10]]]
    assert shown["clicked"] == [7, False, [7], "第 7 / 10 步　D'"]
    before, marked, done = shown["played"]
    assert before == "5" and marked == [done] and done > 5


def test_step_list_keeps_everything_else_in_place(observed):
    shown = observed["step_list"]
    steps, cube, canvas, controls = shown["boxes"]
    assert steps[1] <= cube[0] <= canvas[0] and cube[1] <= controls[0]
    assert canvas[1] - canvas[0] > 200                               # 方塊仍然看得清楚
    height, list_height, below = shown["short"]
    assert height >= 119 and list_height >= 40 and below >= -0.5
    (_, list_height, below), (_, _, below_closed) = shown["tiny"]
    assert list_height >= 40 and below >= -0.5 and below_closed >= -0.5             # 再矮也不能切掉按鈕
    assert shown["backToTop"] == [0, 0] and shown["wraps"] == 1 and shown["isMarkVisible"]
    assert shown["overflow"] and all(shown["visible"]) and shown["pageScroll"] == [0, 0]
    assert shown["controls"][0] == shown["controls"][1]
    assert shown["stillShown"] and shown["backAgain"] and not shown["inAnalysis"] and not shown["whenEmpty"]


FIXED = [0, 0, 1, 0]


def same_rotation(actual, expected):
    """正負相反的四元數是同一個方向。"""
    return abs(sum(a * b for a, b in zip(actual, expected))) == pytest.approx(1, abs=0.0002)


def test_replay_follows_how_the_cube_was_held(observed):
    pose = observed["pose"]
    assert "error" not in pose, pose
    assert same_rotation(pose["start"][0], _screen_rotation(36))               # 開頭是 -0.3 秒
    for actual, degrees in zip(pose["sought"], [36, 90, 135, 225, 360], strict=True):
        assert same_rotation(actual, _screen_rotation(degrees)), degrees
    for actual, degrees in zip(pose["steps"], [180, 360, 90], strict=True):
        assert same_rotation(actual, _screen_rotation(degrees)), degrees
    assert same_rotation(pose["edges"][0], _screen_rotation(0)) and same_rotation(pose["edges"][1], _screen_rotation(360))
    is_playing, position, actual = pose["played"]
    assert is_playing and same_rotation(actual, _screen_rotation(90 + position * 180))


def test_following_can_be_turned_off(observed):
    pose = observed["pose"]
    assert pose["start"][1:3] == [False, "true"]
    assert pose["off"][:3] == [FIXED, False, "false"] and pose["stillOff"] == FIXED
    assert same_rotation(pose["on"][0], _screen_rotation(225)) and pose["on"][2] == "true"
    assert pose["playedOn"]                                                    # 切換不影響播放


def test_following_is_seen_from_where_the_user_sits(observed):
    """跟著手轉時從正前方略高處看，和低頭看手上的方塊一樣；其他時候從右上方看，看得到三個面。"""
    cameras = observed["pose"]["cameras"]
    corner, front = pytest.approx([5, 5, 7.5]), pytest.approx([0, 5.2, 8.9])
    assert cameras["plain"] == cameras["off"] == cameras["after"] == corner
    assert cameras["following"] == cameras["on"] == front
    assert observed["pose"]["aimed"] == [True, True]
    assert cameras["dragged"] == cameras["onAgain"] == pytest.approx([6, 1, 8]) and cameras["offAgain"] == corner


def test_solve_without_orientations_uses_the_fixed_view(observed):
    assert observed["pose"]["plain"] == [FIXED, True, "true", "這筆沒有方向資料"]
    assert observed["pose"]["after"] == FIXED


def test_alignment_prompt(observed):
    alignment = observed["alignment"]
    question = "把方塊平放在桌上，黃色朝上、綠色朝自己"
    not_aligned = [True, "請先按「對齊正面」"]
    assert alignment["without_gyro"] == ([True, question, False], True, not_aligned)
    assert alignment["asking"] == ([False, question, False], False, FIXED, not_aligned)
    assert alignment["done"][0] == [False, "已對齊", True] and alignment["done"][1][0] is False
    assert same_rotation(alignment["aligned_pose"], FIXED)
    assert alignment["asked_again"] == [False, question, False]
    assert alignment["asking_in_replay"][0]                                    # 開著時切到重播，看不到
    assert alignment["skipped"] == [True, question, False]                     # 沒有說「已對齊」
    assert same_rotation(alignment["skipped_pose"], alignment["turned_pose"])


def test_alignment_prompt_fits_even_in_the_smallest_window(observed):
    assert observed["alignment"]["has_result"]
    normal, smallest = observed["alignment"]["boxes"]
    assert smallest[0][3] - smallest[0][1] < 130 < normal[0][3] - normal[0][1]
    for cube, *inside in (normal, smallest):
        for left, top, right, bottom in inside:
            assert cube[0] <= left and cube[1] <= top and right <= cube[2] and bottom <= cube[3]
        prompt, _, toggle = inside
        assert prompt[2] <= toggle[0] or toggle[3] <= prompt[1]                # 沒有蓋住開關


def test_live_cube_turns_smoothly_to_the_latest_orientation(observed):
    alignment, wanted = observed["alignment"], _screen_rotation(90)
    assert same_rotation(alignment["turned_pose"], wanted) and alignment["stopped"]
    left = [(at, _degrees_between(shown, wanted)) for at, shown in alignment["follow"]]
    assert len([degrees for _, degrees in left if 1 < degrees < 89]) >= 3      # 有動畫，不是一下子跳過去
    assert all(after <= before + 0.01 for (_, before), (_, after) in zip(left, left[1:]))
    assert next(degrees for at, degrees in left if at >= left[0][0] + 200) < 90 * 0.05


def _degrees_between(a, b):
    return math.degrees(2 * math.acos(min(1, abs(sum(x * y for x, y in zip(a, b))))))


def test_live_cube_is_in_place_at_once_after_coming_back(observed):
    left_at, *after = [shown for _, shown in observed["alignment"]["returned"]]
    assert same_rotation(left_at, _screen_rotation(90))                        # 先畫出離開前的方向
    assert after and all(same_rotation(shown, _screen_rotation(180)) for shown in after)


def test_live_pose_stays_while_disconnected_and_returns_after_replay(observed):
    alignment, wanted = observed["alignment"], _screen_rotation(90)
    assert same_rotation(alignment["disconnected_pose"], wanted)
    assert alignment["in_replay"] == (FIXED, "none")
    assert same_rotation(alignment["back_pose"], wanted)


def test_unfinished_solve_shows_a_message_and_still_replays(observed):
    message_hidden, cards, step_count = observed["stages"]["unfinished"]
    assert not message_hidden and cards == 0
    first = observed["solves"][0]
    assert step_count == len(Solve(None, first.scramble, first.moves[:-1]).steps)


def test_solving_on_screen(observed):
    shown = observed["solve"]
    assert shown["steps"] == 20
    assert "轉錯" in shown["correction"]
    assert shown["button"] == "取消本次"
    on_screen, actual = shown["timer"]
    assert on_screen == pytest.approx(actual, abs=0.6)
    listed = shown["listed"]
    assert shown["summary"] == (f"上一次 {listed['seconds']:.2f} 秒　{listed['stepCount']} 步　"
                                f"{listed['tps']:.2f} TPS　停頓 {listed['pauseCount']} 次")
    assert shown["row"] == (f"{listed['seconds']:.2f} 秒{listed['tps']:.2f} TPS{listed['solvedAt']}　"
                            f"{listed['stepCount']} 步　停頓 {listed['pauseCount']} 次")
    assert shown["instant"] == "上一次 0.00 秒　1 步　— TPS　停頓 0 次"


def test_clicking_a_result_stage_opens_that_replay(observed):
    picked, current, rows, newest_is_selected = observed["solve"]["replay"]
    assert picked == current
    assert rows == 62 and newest_is_selected == "true"


def test_statistics_match_python(observed):
    solves = observed["solves"]
    unfinished = Solve(None, solves[0].scramble, solves[0].moves[:-1])
    expected = summarize([*solves, unfinished])
    numbers = [expected.best.seconds, expected.mean, expected.tps]
    numbers += [value for item in expected.averages for value in (item.current, item.best)]
    assert observed["statistics"] == ["—" if value is None else f"{value:.2f}" for value in numbers]
    assert observed["statistics"][-2:] == ["—", "—"]          # 61 筆還沒有 AO100


def test_statistics_update_after_a_solve(observed):
    shown = observed["solve"]
    fastest_before = min(solve.seconds for solve in observed["solves"])
    seconds = float(shown["summary"].split()[1])
    assert "TPS" in shown["summary"]
    assert shown["new_best"] == (seconds < fastest_before)
    assert float(shown["best"]) == pytest.approx(min(seconds, fastest_before), abs=0.01)


def test_deleting_asks_first_and_updates_everything(observed):
    shown = observed["delete"]
    best, question = shown["question"]
    assert best in question
    wanted, asked = shown["while_loading"]
    assert wanted in asked
    assert shown["after_cancel"] == 63 and shown["closed"] and shown["best_is_selected"]


def test_empty_screen_guides_the_user(observed):
    shown = observed["delete"]
    visible, statistics = shown["empty"]
    assert visible == [True, False, False]
    assert set(statistics) == {"—"}
    assert shown["live_after_empty"] == [False, True, False]
    assert shown["old_result_hidden"]


def test_connection_can_be_stopped_and_started(observed):
    live = observed["live"]
    assert live["toggle"] == ["中斷連線", "未連線", True]
    assert live["stays_stopped"] and live["started_again"] and live["message_after_restart"] == ""


def test_menus_open_downwards_with_the_requested_rows(observed):
    analysis = observed["analysis"]
    assert analysis["cube_hidden"] and analysis["below"] and analysis["start"] == ["成績趨勢", "單次成績"]
    assert analysis["rows"] == {"kind": [KINDS], "topic": TOPIC_ROWS}
    assert analysis["after_leaving"] == [] and analysis["after_escape"] == []
    assert analysis["after_click"] == ["options-kind"]


def test_menu_names_touch_the_line_above(observed):
    assert all(gap <= 1 for gap in observed["analysis"]["touching"])


def test_each_choice_shows_one_chart(observed):
    shown = observed["analysis"]["shown"]
    assert [(kind, topic) for kind, topic, *_ in shown] == [(kind, topic) for kind in KINDS for topic in TOPICS]
    lines, bars = shown[:len(TOPICS)], shown[len(TOPICS):]
    assert [row[3] for row in lines] == [61, 61, 57, 50, 12, 61, 61, 60, 60, 60, 60]
    assert [row[5] for row in lines] == [1, 1, 0, 0, 0, 1, 1, 1, 1, 1, 1]          # AO 沒有回歸線
    assert [row[9] for row in lines] == [row[5] == 1 for row in lines]              # 有線才有卡片
    assert not any(row[9] for row in bars)
    assert all(row[4] == 0 and row[6] == 1 for row in lines)
    assert all(row[3] == 0 and row[4] >= 1 and row[5] == row[6] == 0 for row in bars)
    assert all(row[2] == 0 and row[7] == "" and "最佳" in row[8] for row in shown)
    first = observed["solves"][0]
    unfinished = Solve(None, first.scramble, first.moves[:-1])
    fewest = min(len(solve.steps) for solve in [*observed["solves"], unfinished])
    assert f"最佳 {fewest} 步" in lines[0][8] and "." not in lines[0][8].split("平均")[0]     # 步數是整數
    assert ["平均" in row[8] for row in lines] == [row[5] == 1 for row in lines]


def test_bars_have_a_whole_number_scale_from_zero(observed):
    scale, counts = observed["analysis"]["scale"], observed["analysis"]["recent_bars"]
    ticks, lines = scale["ticks"], scale["lines"]
    assert ticks[0] == 0 and ticks[-1] >= max(counts) and len(ticks) == len(lines) >= 2
    assert all(tick == int(tick) for tick in ticks) and ticks == sorted(set(ticks))
    assert abs(lines[0] - scale["floor"]) <= 1
    expected = lines[0] - (lines[0] - lines[-1]) * max(counts) / ticks[-1]
    assert abs(scale["top"] - expected) <= 2                        # 長條的高度對得上刻度


def test_range_and_layout_of_the_chart(observed):
    assert sum(observed["analysis"]["recent_bars"]) == 12
    assert observed["analysis"]["outside"] == 0
    assert observed["delete"]["empty_chart"] == [0, False, ""]


@pytest.mark.parametrize("size", ["layout", "small_layout"])
def test_top_bar_spans_the_window(observed, size):
    layout = observed["appearance"][size]
    boxes = layout["boxes"]
    assert layout["names"] == ["外觀", "歷史重播", "即時解題", "分析"]
    assert layout["bar"]["left"] == layout["bar"]["top"] == 0 and abs(layout["bar"]["right"] - layout["width"]) <= 1
    assert boxes[0]["left"] == 0 and abs(boxes[-1]["right"] - layout["width"]) <= 1
    assert all(0 <= after["left"] - before["right"] <= 2 for before, after in zip(boxes, boxes[1:]))
    widths = [box["right"] - box["left"] for box in boxes]
    assert widths[0] < 110 and max(widths[1:]) - min(widths[1:]) <= 1                # 三個頁籤一樣寬
    assert abs(layout["bar"]["bottom"] - 42) <= 1
    assert layout["covering"] == "rgba(0, 0, 0, 0)"                                  # 頁籤不蓋住頂端列的底線
    assert abs(layout["side"]["top"] - 42) <= 1 and abs(layout["main"]["top"] - 42) <= 1
    assert abs(layout["main"]["bottom"] - layout["height"]) <= 1 and layout["scroll"] <= layout["width"]


def test_appearance_menu_opens_and_closes(observed):
    appearance = observed["appearance"]
    assert appearance["opened"] == ([True, "true"], True)
    assert appearance["closed_by"] == [False] * 4 and appearance["focus_after_escape"]


def test_saved_theme_is_ready_before_the_page_loads(observed):
    dark = not _device_is_dark()
    title = "深色主題" if dark else "淺色主題"
    assert observed["before_loading"] == {
        "theme": "dark" if dark else "light", "blank": BACKGROUNDS[dark], "title_bar": dark}
    assert observed["appearance"]["at_start"] == ([False, "false"], [title], dark, dark)


def test_each_theme_changes_the_page_and_the_title_bar(observed):
    device = _device_is_dark()
    color = {True: "rgb(22, 25, 31)", False: "rgb(236, 238, 241)"}
    assert observed["appearance"]["chosen"] == [
        ([title], dark, dark, color[dark])
        for title, dark in [("使用裝置主題", device), ("深色主題", True), ("淺色主題", False)]]


def test_trend_line_and_band_are_drawn_where_they_belong(observed):
    """圖上有 60 筆加上一筆沒解完的，和視窗裡的紀錄相同。"""
    drawn, solves = observed["analysis"]["trend"], observed["solves"]
    seconds = [solve.seconds for solve in solves] + [solves[0].moves[-2].seconds]
    expected = trend_of(points_of(seconds))
    start, end, spread = expected.start.value, expected.end.value, expected.spread
    assert drawn["line"] == pytest.approx([start, end], abs=0.01)
    assert drawn["ends"] == pytest.approx(drawn["dots"], abs=0.1)
    assert drawn["band"] == pytest.approx([start + spread, end + spread, end - spread, start - spread], abs=0.01)
    assert drawn["inside"] and drawn["dashed"] == (not expected.is_clear)
    assert drawn["texts"][1] == f"通常差 ±{spread:.2f} 秒"


def test_window_keeps_its_size_and_is_centered(observed):
    (left, top, width, height), (area_left, area_top, area_width, area_height), scale = observed["bounds"]
    assert width == min(int(1100 * scale), area_width) and height == min(int(760 * scale), area_height)
    assert abs((left - area_left) - (area_left + area_width - left - width)) <= 1
    assert abs((top - area_top) - (area_top + area_height - top - height)) <= 1


def test_steps_with_the_same_time_can_be_walked_one_by_one(observed):
    walked, total = observed["steps"]["walked"], observed["steps"]["stepCount"]
    assert walked == [*range(1, total + 1), *range(total - 1, -1, -1)]
    assert observed["steps"]["count"] == 5


def test_solving_while_another_tab_is_open(observed):
    shown = observed["background"]
    first, selected = shown["first"]
    assert first == selected                                       # 原本沒有紀錄：直接打開
    before, after = shown["watching"]
    assert before[0] == "1 筆" and after[0] == "2 筆"
    assert after[1:] == before[1:] == [first, 7, str(first), 0, str(first)]
    assert shown["still_playing"] == [True, first]
    before, after = shown["analysis"]
    assert before == after
    on_screen, mean, _ = shown["statistics"]
    assert float(on_screen) == pytest.approx(mean, abs=0.006)       # 剛好在中間時，兩種語言進位不同


def test_list_does_not_jump_when_a_solve_is_added(observed):
    scrolled, before, after = observed["scroll"]
    assert scrolled > 0 and before == after


def test_one_failed_update_does_not_stop_the_live_screen(observed):
    assert observed["background"]["recovered"]
