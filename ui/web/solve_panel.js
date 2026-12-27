// 解題面板：畫出打亂引導、計時與這次的結果。流程本身由 Python 決定，這裡只負責顯示。

import { StagePanel } from "./stage_panel.js";

const HEADLINES = {
  waiting: "連上方塊後，這裡會出現打亂步驟",
  scrambling: "照著轉",
  ready: "準備好了，轉第一步就開始計時",
  solving: "計時中",
};

const element = (id) => document.getElementById(id);

export class SolvePanel {
  /**
   * onFinished(id)：多了一筆紀錄；回傳它是不是打破了之前的最快紀錄。
   * onOpenReplay(id, turnCount)：使用者想看這次的重播，從轉完第幾步開始。
   */
  constructor({ solveApi, replayApi }, { onFinished, onOpenReplay }) {
    this.solveApi = solveApi;
    this.replayApi = replayApi;
    this.onFinished = onFinished;
    this.phase = null;
    this.solveId = null;
    this.stagePanel = new StagePanel(
      { bar: element("result-bar"), list: element("result-stages"), message: element("result-message") },
      (turnCount) => onOpenReplay(this.solveId, turnCount),
    );
    element("restart-solve").addEventListener("click", () => this.solveApi.restart());
    element("open-replay").addEventListener("click", () => onOpenReplay(this.solveId, 0));
  }

  async refresh() {
    const progress = await this.solveApi.get_progress();
    if (progress.phase !== this.phase) {
      this.phase = progress.phase;
      element("solve-panel").dataset.phase = this.phase;      // 樣式表依此顯示步驟或計時
    }
    this.#showProgress(progress);

    const { lastSolveId } = progress;
    if (lastSolveId === this.solveId) return;
    if (lastSolveId !== null) {                 // 是 null 時，代表上一次的紀錄被刪除了
      const replay = await this.replayApi.get_replay(lastSolveId);    // 先取得，通知之後使用者就可能刪除它
      element("new-best").hidden = !(await this.onFinished(lastSolveId));
      this.#showResult(replay);
    }
    element("result").hidden = lastSolveId === null;
    this.solveId = lastSolveId;                 // 全部成功才記住，中途失敗時下一輪會再試
  }

  #showProgress({ phase, steps, done, next, isCorrection, elapsedSeconds, notice }) {
    const isScrambling = phase === "scrambling";
    element("headline").textContent = isCorrection ? "轉錯了，先轉回來" : HEADLINES[phase];
    element("headline").classList.toggle("warning", isCorrection);
    element("next-turn").textContent = next ?? "";
    element("timer").textContent = elapsedSeconds.toFixed(2);
    element("solve-notice").textContent = notice;
    element("restart-solve").textContent = isScrambling ? "換一組打亂" : "取消本次";
    element("restart-solve").disabled = phase === "waiting";
    this.#showSteps(steps, done, isCorrection);
  }

  #showSteps(steps, done, isCorrection) {
    const list = element("scramble-steps");
    if (list.dataset.steps !== steps.join(" ")) {              // 換了一組才重建，平常只更新標示
      list.dataset.steps = steps.join(" ");
      list.replaceChildren(...steps.map((step) => {
        const item = document.createElement("li");
        item.textContent = step;
        return item;
      }));
    }
    const current = isCorrection ? -1 : done.indexOf(false);
    [...list.children].forEach((item, index) => {
      item.classList.toggle("done", done[index]);
      item.toggleAttribute("aria-current", index === current);
    });
  }

  #showResult({ stages, pauses, turns }) {
    const seconds = turns.at(-1).seconds;
    element("result-summary").textContent =
      `上一次 ${seconds.toFixed(2)} 秒　${turns.length} 步　${(turns.length / seconds).toFixed(2)} TPS　停頓 ${pauses.length} 次`;
    this.stagePanel.load(stages, pauses, { start: 0, end: seconds });
  }
}
