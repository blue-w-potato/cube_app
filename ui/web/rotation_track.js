// 重播時整顆方塊的朝向：給秒數，算出那一刻的旋轉。

import * as THREE from "three";

export class RotationTrack {
  /** rows：每一筆是 [秒, x, y, z, w]，秒數由小到大。沒有資料時是空的。 */
  constructor(rows) {
    this.times = rows.map(([seconds]) => seconds);
    this.rotations = rows.map(([, ...rotation]) => new THREE.Quaternion(...rotation));
  }

  /** 沒有資料時是 null。頭尾之外用最近的一筆。 */
  at(seconds) {
    const next = this.#firstAfter(seconds);
    if (next === 0) return this.rotations[0] ?? null;
    if (next === this.times.length) return this.rotations[next - 1];
    const [before, after] = [this.times[next - 1], this.times[next]];
    return this.rotations[next - 1].clone()
      .slerp(this.rotations[next], (seconds - before) / (after - before));     // slerp 會走最短的方向
  }

  /** 第一筆比 seconds 晚的是第幾筆。每個畫面都要找，所以用二分搜尋。 */
  #firstAfter(seconds) {
    let [low, high] = [0, this.times.length];
    while (low < high) {
      const middle = (low + high) >> 1;
      if (this.times[middle] > seconds) high = middle;
      else low = middle + 1;
    }
    return low;
  }
}
