// 橫列上的展開選單：滑鼠移上去就往下展開，選了或移開就收起。不知道選項代表什麼。

const SWITCH_DELAY = 150;        // 往下移到選項時會斜著經過隔壁的選單，停留夠久才切換

export class ChoiceBar {
  /** bar 裡每個 [data-menu] 按鈕，對應一個 id 是 options-名稱 的區塊。 */
  constructor(bar, onChoose) {
    this.bar = bar;
    this.onChoose = onChoose;
    this.openName = null;
    this.waiting = 0;
    this.triggers = [...bar.querySelectorAll("[data-menu]")];
    for (const trigger of this.triggers) {
      const name = trigger.dataset.menu;
      trigger.addEventListener("mouseenter", () => {
        this.waiting = setTimeout(() => this.#open(name), this.openName ? SWITCH_DELAY : 0);
      });
      trigger.addEventListener("mouseleave", () => clearTimeout(this.waiting));
      trigger.addEventListener("click", () => this.#open(name));
    }
    bar.addEventListener("mouseleave", () => this.close());
    bar.addEventListener("focusout", ({ relatedTarget }) => {
      if (!bar.contains(relatedTarget) && !bar.matches(":hover")) this.close();
    });
    bar.addEventListener("keydown", ({ key }) => {
      if (key === "Escape" && this.openName) this.#closeAndFocus(this.openName);
    });
  }

  /** menus：{ 名稱: [[{ key, title }]] }，外層是列，內層是同一列的選項。 */
  fill(menus) {
    for (const [name, rows] of Object.entries(menus)) {
      this.#panel(name).replaceChildren(...rows.map((choices) => {
        const row = document.createElement("div");
        row.append(...choices.map((choice) => this.#createOption(name, choice)));
        return row;
      }));
    }
  }

  /** 標出目前的選擇，選單名稱也換成它。 */
  show(name, { key, title }) {
    this.#trigger(name).querySelector("span").textContent = title;
    for (const button of this.#panel(name).querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.key === key));
    }
  }

  close() {
    this.#open(null);
  }

  #createOption(name, choice) {
    const button = document.createElement("button");
    button.textContent = choice.title;
    button.dataset.key = choice.key;
    button.addEventListener("click", () => {
      this.#closeAndFocus(name);
      this.onChoose(name, choice);
    });
    return button;
  }

  #open(name) {
    clearTimeout(this.waiting);
    this.openName = name;
    for (const trigger of this.triggers) {
      const isOpen = trigger.dataset.menu === name;
      trigger.setAttribute("aria-expanded", String(isOpen));
      this.#panel(trigger.dataset.menu).hidden = !isOpen;
    }
  }

  #closeAndFocus(name) {
    this.#trigger(name).focus();
    this.close();
  }

  #trigger(name) {
    return this.triggers.find((trigger) => trigger.dataset.menu === name);
  }

  #panel(name) {
    return document.getElementById(`options-${name}`);
  }
}
