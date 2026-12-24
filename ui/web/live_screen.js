// 即時畫面：定時詢問 Python 有沒有新消息，讓 3D 方塊跟著實體轉，並更新解題面板。

import { TurnFollower } from "./turn_follower.js";

const POLL_MILLISECONDS = 30;
const CONNECTION_TEXT = {
  idle: "準備中",
  searching: "正在尋找方塊",
  connecting: "正在連線",
  connected: "已連線",
  disconnected: "未連線",
};

const element = (id) => document.getElementById(id);

export class LiveScreen {
  constructor(view, api, solvePanel) {
    this.view = view;
    this.api = api;
    this.solvePanel = solvePanel;
    this.isActive = false;
    this.isPolling = false;
    this.version = 0;            // 0 表示還沒收過方塊的樣子
    this.stickers = null;
    this.turns = [];
    this.follower = new TurnFollower((done, progress) => {
      if (this.isActive) this.view.show(done, progress);
    });
    element("resynchronize").addEventListener("click", () => this.api.resynchronize());
    element("mark-solved").addEventListener("click", () => this.api.mark_solved());
  }

  activate() {
    this.isActive = true;
    this.#setFollowing(false);           // 確認連線之前，畫面上的方塊不代表實體
    if (this.stickers) this.#showLatest();
    this.api.connect();
    if (!this.isPolling) this.#poll();
  }

  deactivate() {
    this.isActive = false;
    element("cube").classList.remove("waiting");
  }

  async #poll() {
    this.isPolling = true;
    while (this.isActive) {
      const update = await this.api.get_update(this.version, this.turns.length);
      if (this.isActive) this.#apply(update);
      await this.solvePanel.refresh();
      await new Promise((resolve) => setTimeout(resolve, POLL_MILLISECONDS));
    }
    this.isPolling = false;
  }

  #apply({ connection, message, battery, version, start, turns }) {
    if (start) {
      this.version = version;
      this.stickers = start;
      this.turns = [];
      this.#showLatest();
    }
    this.turns.push(...turns);
    this.follower.follow(this.turns.length);

    const isConnected = connection === "connected";
    this.#setFollowing(isConnected && this.stickers !== null);
    element("connection").textContent = CONNECTION_TEXT[connection];
    element("connection").dataset.state = connection;
    if (message || isConnected) element("connection-message").textContent = message;   // 重試時保留上次的說明
    element("battery").textContent = isConnected && battery !== null ? `${battery}%` : "—";
    element("last-turn").textContent = this.turns.at(-1)?.notation ?? "—";
    element("resynchronize").disabled = !isConnected;
    element("mark-solved").disabled = !isConnected;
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
