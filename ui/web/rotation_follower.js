// 即時畫面的朝向：方塊每秒約回報 20 次，這裡補上中間的動畫，平順地追上最新的方向。

import * as THREE from "three";

const CATCH_UP_SECONDS = 0.05;       // 每過這麼久，剩下的差距縮成約三分之一
const CLOSE_ENOUGH = 0.002;          // 弧度，小到看不出來就停止重畫

export class RotationFollower {
  /** show(rotation) 會在每次該重畫時被呼叫。 */
  constructor(show) {
    this.show = show;
    this.target = null;              // null 表示還沒有收過方向
    this.current = null;
    this.isRunning = false;
  }

  follow(rotation) {
    this.target = new THREE.Quaternion(...rotation).normalize();    // 傳來時四捨五入過，長度不剛好是 1，角度會算錯
    if (!this.current) this.#jump();
    if (this.isRunning || this.current.angleTo(this.target) < CLOSE_ENOUGH) return;
    this.isRunning = true;
    this.lastFrame = performance.now();
    requestAnimationFrame(() => this.#tick());
  }

  /** 暫時不看了。 */
  pause() { this.current = null; }

  /** 先畫出最後知道的方向；離開期間可能轉過，所以下次收到時直接到位，不從舊的轉過去。 */
  resume() { this.show(this.target); }

  #jump() {
    this.current = this.target.clone();
    this.show(this.current);
  }

  #tick() {
    this.isRunning = false;
    if (!this.current) return;
    const now = performance.now();
    this.current.slerp(this.target, 1 - Math.exp(-(now - this.lastFrame) / 1000 / CATCH_UP_SECONDS));
    this.lastFrame = now;
    if (this.current.angleTo(this.target) < CLOSE_ENOUGH) {
      this.#jump();
      return;
    }
    this.show(this.current);
    this.isRunning = true;
    requestAnimationFrame(() => this.#tick());
  }
}
