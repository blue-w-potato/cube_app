// 即時畫面：定時詢問 Python 有沒有新消息，讓 3D 方塊跟著實體轉，並更新解題面板。
// 離開畫面後放慢，只留意有沒有新的紀錄。

import { AlignmentPrompt } from "./alignment_prompt.js";
import { RotationFollower } from "./rotation_follower.js";
import { TurnFollower } from "./turn_follower.js";

const POLL_MILLISECONDS = 30;
const HIDDEN_POLL_MILLISECONDS = 200;
const CONNECTION_TEXT = {
  idle: "未連線",
  searching: "正在尋找方塊",
  connecting: "正在連線",
  connected: "已連線",
  disconnected: "等待重試",
};
const TOGGLE_TEXT = { idle: "連線", connected: "中斷連線" };      // 其他狀態都是「取消連線」

const NOT_ALIGNED = "請先按「對齊正面」";

const element = (id) => document.getElementById(id);

export class LiveScreen {
  constructor(view, pose, api, solvePanel) {
    this.view = view;
    this.pose = pose;
    this.api = api;
    this.solvePanel = solvePanel;
    this.isActive = false;
    this.wakeUp = () => {};
    this.hasStarted = false;     // 第一次打開時自動連線，並開始詢問；之後不再停止
    this.connection = "idle";
    this.version = 0;            // 0 表示還沒收過方塊的樣子
    this.stickers = null;
    this.turns = [];
    this.follower = new TurnFollower((done, progress) => {
      if (this.isActive) this.view.show(done, progress);
    });
    this.rotationFollower = new RotationFollower((rotation) => {
      if (this.isActive) this.pose.show(rotation);
    });
    this.alignmentPrompt = new AlignmentPrompt({
      box: element("alignment-prompt"),
      title: element("alignment-title"),
      hint: element("alignment-hint"),
      skip: element("skip-alignment"),
    }, () => this.api.skip_alignment());
    element("align").addEventListener("click", () => this.api.align());
    element("toggle-connection").addEventListener("click", () => this.#toggleConnection());
    element("resynchronize").addEventListener("click", () => this.api.resynchronize());
    element("mark-solved").addEventListener("click", () => this.api.mark_solved());
  }

  activate() {
    this.isActive = true;
    this.#setFollowing(false);           // 確認連線之前，畫面上的方塊不代表實體
    if (this.stickers) this.#showLatest();
    if (this.rotationFollower.target) this.rotationFollower.resume();
    else this.pose.show(null, NOT_ALIGNED);
    if (this.hasStarted) {
      this.wakeUp();                     // 不必等完放慢時的間隔
      return;
    }
    this.hasStarted = true;
    this.api.connect();
    this.#poll();
  }

  deactivate() {
    this.isActive = false;
    this.rotationFollower.pause();
    element("cube").classList.remove("waiting");
  }

  async #toggleConnection() {
    const toggle = element("toggle-connection");
    toggle.disabled = true;              // 中斷需要一點時間，避免重複按
    await (this.connection === "idle" ? this.api.connect() : this.api.disconnect());
    toggle.disabled = false;
  }

  async #poll() {
    while (true) {
      try {
        await this.#update();
      } catch (error) {
        console.error(error);              // 一次失敗不該讓畫面永遠停住，下一輪再試
      }
      await new Promise((resolve) => {
        this.wakeUp = resolve;
        setTimeout(resolve, this.isActive ? POLL_MILLISECONDS : HIDDEN_POLL_MILLISECONDS);
      });
    }
  }

  async #update() {
    if (this.isActive) {
      const update = await this.api.get_update(this.version, this.turns.length);
      if (this.isActive) this.#apply(update);
    }
    await this.solvePanel.refresh();
  }

  #apply({ connection, message, battery, version, start, turns, rotation, alignment }) {
    if (start) {
      this.version = version;
      this.stickers = start;
      this.turns = [];
      this.#showLatest();
    }
    this.turns.push(...turns);
    this.follower.follow(this.turns.length);
    if (rotation) this.rotationFollower.follow(rotation);      // 斷線時停在最後的方向
    this.alignmentPrompt.update(alignment);

    const isConnected = connection === "connected";
    this.#setFollowing(isConnected && this.stickers !== null);
    element("connection").textContent = CONNECTION_TEXT[connection];
    element("connection").dataset.state = connection;
    // 重試時保留上次的說明；停止、重新開始或連上時才換掉
    if (message || isConnected || connection === "idle" || this.connection === "idle") {
      element("connection-message").textContent = message;
    }
    this.connection = connection;
    element("toggle-connection").textContent = TOGGLE_TEXT[connection] ?? "取消連線";
    element("battery").textContent = isConnected && battery !== null ? `${battery}%` : "—";
    element("last-turn").textContent = this.turns.at(-1)?.notation ?? "—";
    element("resynchronize").disabled = !isConnected;
    element("mark-solved").disabled = !isConnected;
    element("align").disabled = !alignment.canAsk;
  }

  /** 直接顯示最新的樣子，不補播動畫。 */
  #showLatest() {
    this.view.load(this.stickers, this.turns);      // 之後加進 turns 的轉動，view 也看得到
    this.follower.reset();
    this.follower.turnsDone = this.turns.length;
    this.follower.turnCount = this.turns.length;
    this.view.show(this.turns.length, 0);
  }

  #setFollowing(isFollowing) {
    element("cube").classList.toggle("waiting", !isFollowing);
  }
}
