// 步驟清單：依階段列出這次還原的每一步，標示轉到哪裡，並回報使用者點了哪一步。不知道播放器的存在。

const MARGIN = 8;       // 捲動後，標示的步和邊緣留一點距離

export class StepList {
  /** onSelect(stepCount)：使用者想跳到「轉完第幾步」的時刻。 */
  constructor({ list, toggle }, onSelect) {
    this.list = list;
    this.toggle = toggle;
    this.onSelect = onSelect;
    this.buttons = [];
    this.marked = null;
    toggle.addEventListener("click", () => this.#setOpen(list.hidden));
    this.#setOpen(false);
    new ResizeObserver(() => this.#scrollToMarked()).observe(list);     // 寬度改變會重新換行
  }

  load(steps, stages) {
    this.buttons = steps.map((step, index) => this.#createButton(step, index + 1));
    this.marked = null;
    // 沒有解完的紀錄沒有階段，全部放在同一段
    const groups = stages.length ? stages : [{ name: "", startStep: 0, endStep: steps.length }];
    this.list.replaceChildren(...groups
      .filter(({ startStep, endStep }) => startStep < endStep)
      .map(({ name, startStep, endStep }) => createGroup(name, this.buttons.slice(startStep, endStep))));
    this.list.scrollTop = 0;
  }

  /** 標示剛轉完的那一步；0 代表還沒開始，沒有標示。 */
  highlight(stepsDone) {
    const current = this.buttons[stepsDone - 1] ?? null;
    if (current === this.marked) return;                 // 播放時每一格都會呼叫，沒有換步就不必動
    this.marked?.removeAttribute("aria-current");
    current?.setAttribute("aria-current", "step");
    this.marked = current;
    this.#scrollToMarked();
  }

  #setOpen(isOpen) {
    this.list.hidden = !isOpen;
    this.toggle.textContent = isOpen ? "隱藏紀錄" : "顯示紀錄";
    this.#scrollToMarked();
  }

  /** 只捲動清單自己；scrollIntoView 會連外面一起捲。 */
  #scrollToMarked() {
    if (this.list.hidden) return;
    if (!this.marked) {
      this.list.scrollTop = 0;
      return;
    }
    const area = this.list.getBoundingClientRect();
    const item = this.marked.getBoundingClientRect();
    if (item.top < area.top) this.list.scrollTop -= area.top - item.top + MARGIN;
    if (item.bottom > area.bottom) this.list.scrollTop += item.bottom - area.bottom + MARGIN;
  }

  #createButton(step, number) {
    const button = document.createElement("button");
    button.textContent = step.notation;
    button.title = `第 ${number} 步，${step.seconds.toFixed(2)} 秒`;
    button.addEventListener("click", () => this.onSelect(number));
    return button;
  }
}

function createGroup(name, [first, ...others]) {
  const group = document.createElement("div");
  const start = document.createElement("span");      // 名稱和第一步不分開換行
  if (name) {
    const title = document.createElement("small");
    title.textContent = name;
    start.append(title);
  }
  start.append(first);
  group.append(start, ...others);
  return group;
}
