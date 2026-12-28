// 組裝：建立 3D 方塊與各個畫面，並負責切換。

import { AnalysisScreen } from "./analysis_screen.js";
import { AppearanceMenu } from "./appearance_menu.js";
import { CubePose } from "./cube_pose.js";
import { CubeView } from "./cube_view.js";
import { LiveScreen } from "./live_screen.js";
import { ReplayScreen } from "./replay_screen.js";
import { SolvePanel } from "./solve_panel.js";
import { StatisticsPanel } from "./statistics_panel.js";

async function start() {
  const { api } = window.pywebview;
  const view = new CubeView(document.getElementById("cube"));
  const pose = new CubePose(view, document.getElementById("follow-hands"));

  const statistics = new StatisticsPanel(api.records, (id) => open("replay", id));
  const replay = new ReplayScreen(
    view, pose, { replayApi: api.replay, recordsApi: api.records }, () => statistics.refresh());
  const analysis = new AnalysisScreen(api.analysis);
  const solvePanel = new SolvePanel({ solveApi: api.solve, replayApi: api.replay }, {
    onFinished: async (id) => {
      await Promise.all([statistics.refresh(), replay.noticeNewSolve(), analysis.noticeNewSolve()]);
      return statistics.bestId === id && statistics.count > 1;
    },
    onOpenReplay: async (id, stepCount) => {
      await open("replay", id);
      replay.player.seekToStep(stepCount);
    },
  });
  const screens = {
    replay,
    live: new LiveScreen(view, pose, api.live, solvePanel),
    analysis,
  };
  const tabs = [...document.querySelectorAll("[data-open]")];

  function open(name, ...options) {
    Object.values(screens).forEach((screen) => { if (screen.isActive) screen.deactivate(); });
    document.body.dataset.screen = name;           // 樣式表依此顯示對應的區塊
    tabs.forEach((tab) => tab.setAttribute("aria-pressed", String(tab.dataset.open === name)));
    return screens[name].activate(...options);
  }
  tabs.forEach((tab) => tab.addEventListener("click", () => open(tab.dataset.open)));

  document.getElementById("start-solving").addEventListener("click", () => open("live"));

  await Promise.all([open("replay"), statistics.refresh(), new AppearanceMenu(api.appearance).load()]);
  window.app = { view, pose, solvePanel, ...screens };   // 給自動測試使用
}

// pywebview 的 API 可能比這個檔案早或晚準備好
if (window.pywebview?.api?.replay) start();
else window.addEventListener("pywebviewready", start, { once: true });
