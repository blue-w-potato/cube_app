// 歷史重播畫面：把清單、播放控制、階段面板、步驟清單與 3D 方塊接在一起，也負責刪除紀錄。

import { Player } from "./player.js";
import { RotationTrack } from "./rotation_track.js";
import { StagePanel } from "./stage_panel.js";
import { StepList } from "./step_list.js";

const element = (id) => document.getElementById(id);

export class ReplayScreen {
  /** onDeleted()：少了一筆紀錄。 */
  constructor(view, pose, { replayApi, recordsApi }, onDeleted) {
    this.view = view;
    this.pose = pose;
    this.api = replayApi;
    this.recordsApi = recordsApi;
    this.onDeleted = onDeleted;
    this.solves = [];
    this.selectedId = null;
    this.isActive = false;
    this.replay = null;
    this.isListOutdated = true;
    this.player = new Player(() => this.#refresh());
    this.stagePanel = new StagePanel(
      { bar: element("stage-bar"), list: element("stage-list"), message: element("stage-message") },
      (stepCount) => this.player.seekToStep(stepCount),
    );
    this.stepList = new StepList({ list: element("step-list"), toggle: element("toggle-steps") }, (stepCount) => {
      this.player.pause();
      this.player.seekToStep(stepCount);
    });
    this.#connectControls();
  }

  /** 多了一筆紀錄。沒有開著就等下次打開；開著時只加進清單，不打斷正在看的重播。 */
  async noticeNewSolve() {
    this.isListOutdated = true;
    if (!this.isActive) return;
    const wasEmpty = this.solves.length === 0;
    await this.#loadHistory();
    if (wasEmpty && this.solves.length) await this.selectSolve(this.solves[0].id);
  }

  async #loadHistory() {
    this.isListOutdated = false;
    const history = await this.api.get_history();
    element("problems").textContent = history.problems.join("\n");
    element("solve-count").textContent = `${history.solves.length} 筆`;
    this.solves = history.solves;
    this.#updateList();
    const isEmpty = this.solves.length === 0;
    element("controls").disabled = isEmpty;
    document.body.toggleAttribute("data-empty", isEmpty);     // 樣式表依此改成顯示說明
    if (isEmpty) this.replay = null;
  }

  /** 只增減不同的部分，捲動位置與鍵盤焦點才不會跑掉。 */
  #updateList() {
    const list = element("solve-list");
    const wanted = new Set(this.solves.map((solve) => String(solve.id)));
    for (const button of [...list.children]) if (!wanted.has(button.dataset.id)) button.remove();
    this.solves.forEach((solve, index) => {
      const current = list.children[index];
      if (current?.dataset.id !== String(solve.id)) list.insertBefore(this.#createSolveButton(solve), current ?? null);
    });
  }

  async selectSolve(id) {
    this.selectedId = id;                    // 先記住，載入期間按刪除才會對到這一筆
    const replay = await this.api.get_replay(id);
    if (this.selectedId !== id) return;      // 等待時又選了別筆
    this.replay = replay;
    this.rotations = new RotationTrack(replay.rotations);
    const { steps, stages, pauses } = this.replay;
    const end = steps.at(-1).seconds;
    // 時間軸用整數毫秒：瀏覽器會截短小數，拖到底時最後一步會轉不完
    element("timeline").min = Math.floor(this.player.start * 1000);
    element("timeline").max = Math.ceil(end * 1000);
    this.stepList.load(steps, stages);
    this.stagePanel.load(stages, pauses, { start: this.player.start, end });
    if (this.isActive) this.view.load(this.replay.stickers, steps);
    this.player.load(steps.map((step) => step.seconds));
    for (const button of element("solve-list").children) {
      button.setAttribute("aria-pressed", String(button.dataset.id === String(id)));
    }
  }

  /** solveId：要打開哪一筆；沒有指定時維持原本的選擇，有新紀錄就選最新的。 */
  async activate(solveId = null) {
    this.isActive = true;
    if (this.isListOutdated) {
      await this.#loadHistory();
      solveId ??= this.solves[0]?.id ?? null;
    }
    if (solveId !== null) {
      await this.selectSolve(solveId);
    } else if (this.replay) {
      this.view.load(this.replay.stickers, this.replay.steps);  // 方塊可能被另一個畫面用過
      this.#refresh();
    }
  }

  deactivate() {
    this.player.pause();
    this.isActive = false;
  }

  #askToDelete() {
    this.player.pause();
    const { seconds, solvedAt } = this.solves.find((solve) => solve.id === this.selectedId);
    element("delete-question").textContent = `刪除 ${seconds.toFixed(2)} 秒（${solvedAt}）？`;
    element("delete-error").textContent = "";
    element("delete-dialog").showModal();
  }

  async #deleteSelected() {
    const error = await this.recordsApi.delete(this.selectedId);
    element("delete-error").textContent = error;
    if (error) return;                                        // 留在對話框，讓使用者看到原因
    element("delete-dialog").close();

    const index = this.solves.findIndex((solve) => solve.id === this.selectedId);
    const neighbor = this.solves[index + 1] ?? this.solves[index - 1];
    this.onDeleted();
    await this.#loadHistory();
    if (neighbor) await this.selectSolve(neighbor.id);
  }

  #refresh() {
    if (!this.isActive || !this.replay) return;
    const { player } = this;
    const done = player.stepsDone;
    this.pose.show(this.rotations.at(player.position), "這筆沒有方向資料");
    this.view.show(done, player.nextStepProgress);
    this.stagePanel.highlight(done);
    this.stepList.highlight(done);
    element("timeline").value = Math.round(player.position * 1000);
    element("time").textContent =
      `${Math.max(player.position, 0).toFixed(2)} / ${player.end.toFixed(2)} 秒`;
    element("turn").textContent =
      `第 ${done} / ${player.stepCount} 步　${done ? this.replay.steps[done - 1].notation : "打亂狀態"}`;
    element("play").textContent = player.isPlaying ? "暫停" : "播放";
  }

  #createSolveButton(solve) {
    const button = document.createElement("button");
    button.dataset.id = solve.id;
    button.setAttribute("aria-pressed", String(solve.id === this.selectedId));
    const headline = document.createElement("span");
    headline.className = "headline";
    const result = document.createElement("strong");
    result.textContent = `${solve.seconds.toFixed(2)} 秒`;
    const tps = document.createElement("small");
    tps.textContent = `${solve.tps?.toFixed(2) ?? "—"} TPS`;
    headline.append(result, tps);
    const details = document.createElement("small");
    details.textContent = `${solve.solvedAt}　${solve.stepCount} 步　停頓 ${solve.pauseCount} 次`;
    button.append(headline, details);
    button.addEventListener("click", () => this.selectSolve(solve.id));
    return button;
  }

  #connectControls() {
    const { player } = this;
    const stepBy = (count) => {
      player.pause();
      player.seekToStep(player.stepsDone + count);
    };
    element("play").addEventListener("click", () => (player.isPlaying ? player.pause() : player.play()));
    element("restart").addEventListener("click", () => { player.seek(player.start); player.play(); });
    element("previous").addEventListener("click", () => stepBy(-1));
    element("next").addEventListener("click", () => stepBy(1));
    element("delete-solve").addEventListener("click", () => this.#askToDelete());
    element("cancel-delete").addEventListener("click", () => element("delete-dialog").close());
    element("confirm-delete").addEventListener("click", () => this.#deleteSelected());
    element("speed").addEventListener("change", (event) => { player.speed = Number(event.target.value); });
    element("timeline").addEventListener("input", (event) => {
      const seconds = Number(event.target.value) / 1000;   // 先讀值：pause() 會刷新畫面，把滑桿寫回原位
      player.pause();
      player.seek(seconds);
    });
  }
}
