// 即時轉動的動畫排程：新的轉動隨時會來，這裡決定現在該畫到第幾步。不知道畫面長怎樣。

const TURN_SECONDS = 0.12;

export class TurnFollower {
  /** show(turnsDone, progress) 會在每次該重畫時被呼叫。 */
  constructor(show) {
    this.show = show;
    this.isRunning = false;
    this.reset();
  }

  /** 起始樣子換新了，之前的轉動都不算。 */
  reset() {
    this.turnsDone = 0;
    this.progress = 0;
    this.turnCount = 0;
  }

  /** 目前總共有幾步要演完。 */
  follow(turnCount) {
    this.turnCount = turnCount;
    if (this.isRunning || this.turnsDone >= turnCount) return;
    this.isRunning = true;
    this.lastFrame = performance.now();
    requestAnimationFrame(() => this.#tick());
  }

  #tick() {
    const now = performance.now();
    const waiting = this.turnCount - this.turnsDone;
    // 積了幾步就快幾倍，手轉得比動畫快時才不會越落越後
    this.progress += ((now - this.lastFrame) / 1000 / TURN_SECONDS) * waiting;
    this.lastFrame = now;

    const finished = Math.min(Math.floor(this.progress), waiting);
    this.turnsDone += finished;
    this.progress = this.turnsDone < this.turnCount ? this.progress - finished : 0;
    this.show(this.turnsDone, this.progress);

    this.isRunning = this.turnsDone < this.turnCount;
    if (this.isRunning) requestAnimationFrame(() => this.#tick());
  }
}
