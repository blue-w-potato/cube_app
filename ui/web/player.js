// 播放器：只管時間。它知道「現在幾秒、轉完幾步、下一步轉到一半了沒」，不知道畫面長怎樣。

const LEAD_IN_SECONDS = 0.3;       // 從第一步之前開始，第一步才看得到動畫
const STEP_SECONDS = 0.15;         // 一步的動畫最長多久

export class Player {
  /** onChange 會在播放狀態或位置改變時被呼叫。 */
  constructor(onChange) {
    this.onChange = onChange;
    this.speed = 1;
    this.stepTimes = [];
    this.reachedStep = null;     // 指定跳到第幾步時記住它；兩步時間相同時，只看時間分不出來
    this.position = this.start;
    this.isPlaying = false;
  }

  /** stepTimes：每一步「轉完」的時刻（秒），由小到大。 */
  load(stepTimes) {
    this.stepTimes = stepTimes;
    this.isPlaying = false;
    this.#moveTo(this.start);
  }

  get start() { return -LEAD_IN_SECONDS; }
  get end() { return this.stepTimes.at(-1); }
  get stepCount() { return this.stepTimes.length; }

  get stepsDone() {
    if (this.reachedStep !== null) return this.reachedStep;
    const next = this.stepTimes.findIndex((time) => time > this.position);
    return next === -1 ? this.stepCount : next;
  }

  /** 下一步轉了多少，0 是還沒開始，接近 1 是快轉完。 */
  get nextStepProgress() {
    const next = this.stepsDone;
    if (this.reachedStep !== null || next === this.stepCount) return 0;
    const finish = this.stepTimes[next];
    const previous = next === 0 ? this.start : this.stepTimes[next - 1];
    const duration = Math.min(STEP_SECONDS, finish - previous);   // 不和前一步重疊
    return Math.max(0, 1 - (finish - this.position) / duration);
  }

  play() {
    if (this.isPlaying) return;
    if (this.position >= this.end) {
      this.position = this.start;
      this.reachedStep = null;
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
  seekToStep(count) {
    const target = Math.min(Math.max(count, 0), this.stepCount);
    this.#moveTo(target === 0 ? this.start : this.stepTimes[target - 1], target);
  }

  #moveTo(position, reachedStep = null) {
    this.position = position;
    this.reachedStep = reachedStep;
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
