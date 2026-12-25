// 組裝：建立 3D 方塊與兩個畫面，並負責切換。

import { CubeView } from "./cube_view.js";
import { LiveScreen } from "./live_screen.js";
import { ReplayScreen } from "./replay_screen.js";
import { SolvePanel } from "./solve_panel.js";
import { StatisticsPanel } from "./statistics_panel.js";

async function start() {
  const { api } = window.pywebview;
  const view = new CubeView(document.getElementById("cube"));
  const showOnTop = (color) => { if (view.topColor !== color) view.flip(); };
  document.getElementById("flip").addEventListener("click", () => view.flip());

  const statistics = new StatisticsPanel(api.records, (id) => open("replay", id));
  const replay = new ReplayScreen(
    view, { replayApi: api.replay, recordsApi: api.records }, () => statistics.refresh());
  const solvePanel = new SolvePanel({ solveApi: api.solve, replayApi: api.replay }, {
    // 打亂的記號以白色朝上為準；解題時十字在白色面，要黃色朝上才看得到最後一層
    onPhase: (phase) => { if (screens.live.isActive) showOnTop(topColorFor(phase)); },
    onFinished: async (id) => {
      replay.markOutdated();
      await statistics.refresh();
      return statistics.bestId === id && statistics.count > 1;
    },
    onOpenReplay: async (id, turnCount) => {
      await open("replay", id);
      replay.player.seekToTurn(turnCount);
    },
  });
  const screens = { replay, live: new LiveScreen(view, api.live, solvePanel) };
  const tabs = [...document.querySelectorAll("[data-open]")];

  function open(name, ...options) {
    Object.values(screens).forEach((screen) => { if (screen.isActive) screen.deactivate(); });
    document.body.dataset.screen = name;           // 樣式表依此顯示對應的區塊
    tabs.forEach((tab) => tab.setAttribute("aria-pressed", String(tab.dataset.open === name)));
    showOnTop(name === "replay" ? "D" : topColorFor(solvePanel.phase));
    return screens[name].activate(...options);
  }
  tabs.forEach((tab) => tab.addEventListener("click", () => open(tab.dataset.open)));

  document.getElementById("start-solving").addEventListener("click", () => open("live"));

  await Promise.all([open("replay"), statistics.refresh()]);
  window.app = { view, solvePanel, ...screens };   // 給自動測試使用
}

const topColorFor = (phase) => (phase === "scrambling" ? "U" : "D");

// pywebview 的 API 可能比這個檔案早或晚準備好
if (window.pywebview?.api?.replay) start();
else window.addEventListener("pywebviewready", start, { once: true });
