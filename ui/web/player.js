// 播放器：只管時間。它知道「現在幾秒、轉完幾步、下一步轉到一半了沒」，不知道畫面長怎樣。

const LEAD_IN_SECONDS = 0.3;       // 從第一步之前開始，第一步才看得到動畫
const TURN_SECONDS = 0.15;         // 一步的動畫最長多久

export class Player {
  /** onChange 會在播放狀態或位置改變時被呼叫。 */
  constructor(onChange) {
    this.onChange = onChange;
    this.speed = 1;
    this.turnTimes = [];
    this.reachedTurn = null;     // 指定跳到第幾步時記住它；兩步時間相同時，只看時間分不出來
    this.position = this.start;
    this.isPlaying = false;
  }

  /** turnTimes：每一步「轉完」的時刻（秒），由小到大。 */
  load(turnTimes) {
    this.turnTimes = turnTimes;
    this.isPlaying = false;
    this.#moveTo(this.start);
  }

  get start() { return -LEAD_IN_SECONDS; }
  get end() { return this.turnTimes.at(-1); }
  get turnCount() { return this.turnTimes.length; }

  get turnsDone() {
    if (this.reachedTurn !== null) return this.reachedTurn;
    const next = this.turnTimes.findIndex((time) => time > this.position);
    return next === -1 ? this.turnCount : next;
  }

  /** 下一步轉了多少，0 是還沒開始，接近 1 是快轉完。 */
  get nextTurnProgress() {
    const next = this.turnsDone;
    if (this.reachedTurn !== null || next === this.turnCount) return 0;
    const finish = this.turnTimes[next];
    const previous = next === 0 ? this.start : this.turnTimes[next - 1];
    const duration = Math.min(TURN_SECONDS, finish - previous);   // 不和前一步重疊
    return Math.max(0, 1 - (finish - this.position) / duration);
  }

  play() {
    if (this.isPlaying) return;
    if (this.position >= this.end) {
      this.position = this.start;
      this.reachedTurn = null;
    }
    this.isPlaying = true;
    this.lastFrame = performance.now();
    requestAnimationFrame(() => this.#tick());
    this.onChange();
  }

  pause() {
    this.isPlaying = false;
    this.onChange();
  }

  seek(seconds) {
    this.#moveTo(Math.min(Math.max(seconds, this.start), this.end));
  }

  /** 跳到「剛轉完第 count 步」的時刻。 */
  seekToTurn(count) {
    const target = Math.min(Math.max(count, 0), this.turnCount);
    this.#moveTo(target === 0 ? this.start : this.turnTimes[target - 1], target);
  }

  #moveTo(position, reachedTurn = null) {
    this.position = position;
    this.reachedTurn = reachedTurn;
    this.onChange();
  }

  #tick() {
    if (!this.isPlaying) return;
    const now = performance.now();
    const position = Math.min(this.position + ((now - this.lastFrame) / 1000) * this.speed, this.end);
    this.lastFrame = now;
    if (position >= this.end) this.isPlaying = false;
    else requestAnimationFrame(() => this.#tick());
    this.#moveTo(position);
  }
}
