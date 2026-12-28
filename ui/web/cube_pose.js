// 整顆方塊的朝向：有「跟著手轉」就照手上的方向，沒有就用固定角度。重播與即時共用同一個開關。

export class CubePose {
  constructor(view, toggle) {
    this.view = view;
    this.toggle = toggle;
    this.isFollowing = true;
    this.rotation = null;
    toggle.addEventListener("click", () => {
      this.isFollowing = !this.isFollowing;
      this.#refresh();
    });
    this.#refresh();
  }

  /** rotation 是 null 時用固定角度，開關也不能按；reason 說明為什麼。 */
  show(rotation, reason = "") {
    this.rotation = rotation;
    this.toggle.disabled = rotation === null;
    this.toggle.title = rotation ? "關掉後固定黃上綠前，從右上方看" : reason;
    this.#refresh();
  }

  #refresh() {
    this.toggle.setAttribute("aria-pressed", String(this.isFollowing));
    this.view.turnTo(this.isFollowing ? this.rotation : null);
  }
}
