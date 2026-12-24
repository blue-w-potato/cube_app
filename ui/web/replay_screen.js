// 歷史重播畫面：把清單、播放控制、階段面板與 3D 方塊接在一起。

import { Player } from "./player.js";
import { StagePanel } from "./stage_panel.js";

const element = (id) => document.getElementById(id);

export class ReplayScreen {
  constructor(view, api) {
    this.view = view;
    this.api = api;
    this.isActive = false;
    this.replay = null;
    this.isListOutdated = true;
    this.player = new Player(() => this.#refresh());
    this.stagePanel = new StagePanel(
      { bar: element("stage-bar"), list: element("stage-list"), message: element("stage-message") },
      (turnCount) => this.player.seekToTurn(turnCount),
    );
    this.#connectControls();
  }

  /** 有新的紀錄；下次打開這個畫面時再重新讀取清單。 */
  markOutdated() {
    this.isListOutdated = true;
  }

  async #loadHistory() {
    this.isListOutdated = false;
    const history = await this.api.get_history();
    element("problems").textContent = history.problems.join("\n");
    element("solve-count").textContent = `${history.solves.length} 筆`;
    element("solve-list").replaceChildren(...history.solves.map((solve) => this.#createSolveButton(solve)));
    if (history.solves.length) {
      element("controls").disabled = false;
    }
    return history.solves;
  }

  async selectSolve(id) {
    this.replay = await this.api.get_replay(id);
    const { turns, stages, pauses } = this.replay;
    const end = turns.at(-1).seconds;
    // 時間軸用整數毫秒：瀏覽器會截短小數，拖到底時最後一步會轉不完
    element("timeline").min = Math.floor(this.player.start * 1000);
    element("timeline").max = Math.ceil(end * 1000);
    this.stagePanel.load(stages, pauses, { start: this.player.start, end });
    if (this.isActive) this.view.load(this.replay.stickers, turns);
    this.player.load(turns.map((turn) => turn.seconds));
    for (const button of element("solve-list").children) {
      button.setAttribute("aria-pressed", String(button.dataset.id === String(id)));
    }
  }

  /** solveId：要打開哪一筆；沒有指定時維持原本的選擇，有新紀錄就選最新的。 */
  async activate(solveId = null) {
    this.isActive = true;
    if (this.isListOutdated) {
      const [newest] = await this.#loadHistory();
      solveId ??= newest?.id ?? null;
    }
    if (solveId !== null) {
      await this.selectSolve(solveId);
    } else if (this.replay) {
      this.view.load(this.replay.stickers, this.replay.turns);  // 方塊可能被另一個畫面用過
      this.#refresh();
    }
  }

  deactivate() {
    this.player.pause();
    this.isActive = false;
  }

  #refresh() {
    if (!this.isActive || !this.replay) return;
    const { player } = this;
    const done = player.turnsDone;
    this.view.show(done, player.nextTurnProgress);
    this.stagePanel.highlight(done);
    element("timeline").value = Math.round(player.position * 1000);
    element("time").textContent =
      `${Math.max(player.position, 0).toFixed(2)} / ${player.end.toFixed(2)} 秒`;
    element("turn").textContent =
      `第 ${done} / ${player.turnCount} 步　${done ? this.replay.turns[done - 1].notation : "打亂狀態"}`;
    element("play").textContent = player.isPlaying ? "暫停" : "播放";
  }

  #createSolveButton(solve) {
    const button = document.createElement("button");
    button.dataset.id = solve.id;
    const result = document.createElement("strong");
    result.textContent = `${solve.seconds.toFixed(2)} 秒`;
    const details = document.createElement("span");
    details.textContent = `${solve.solvedAt}　${solve.moveCount} 步　停頓 ${solve.pauseCount} 次`;
    button.append(result, details);
    button.addEventListener("click", () => this.selectSolve(solve.id));
    return button;
  }

  #connectControls() {
    const { player } = this;
    const stepBy = (count) => {
      player.pause();
      player.seekToTurn(player.turnsDone + count);
    };
    element("play").addEventListener("click", () => (player.isPlaying ? player.pause() : player.play()));
    element("restart").addEventListener("click", () => { player.seek(player.start); player.play(); });
    element("previous").addEventListener("click", () => stepBy(-1));
    element("next").addEventListener("click", () => stepBy(1));
    element("speed").addEventListener("change", (event) => { player.speed = Number(event.target.value); });
    element("timeline").addEventListener("input", (event) => {
      const seconds = Number(event.target.value) / 1000;   // 先讀值：pause() 會刷新畫面，把滑桿寫回原位
      player.pause();
      player.seek(seconds);
    });
  }
}
