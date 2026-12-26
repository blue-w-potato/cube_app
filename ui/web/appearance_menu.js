// 外觀選單：按一下往下展開，選了就請 Python 套用。畫面的顏色由樣式表依 data-theme 決定。

export class AppearanceMenu {
  constructor(appearanceApi) {
    this.api = appearanceApi;
    this.box = document.getElementById("appearance");
    this.toggle = document.getElementById("appearance-toggle");
    this.menu = document.getElementById("appearance-menu");
    this.choices = document.getElementById("appearance-choices");
    this.error = document.getElementById("appearance-error");

    this.toggle.addEventListener("click", () => this.#open(this.menu.hidden));
    document.addEventListener("click", ({ target }) => { if (!this.box.contains(target)) this.#open(false); });
    this.box.addEventListener("focusout", ({ relatedTarget }) => {
      if (relatedTarget && !this.box.contains(relatedTarget)) this.#open(false);
    });
    this.box.addEventListener("keydown", ({ key }) => { if (key === "Escape") this.#closeAndFocus(); });
  }

  async load() {
    const { choices, current } = await this.api.get_themes();
    this.choices.replaceChildren(...choices.map(({ key, title }) => {
      const button = document.createElement("button");
      button.textContent = title;
      button.dataset.key = key;
      button.addEventListener("click", () => this.#choose(key));
      return button;
    }));
    this.#show(current);
  }

  async #choose(key) {
    this.#show(key);
    this.error.textContent = await this.api.choose(key);
    if (!this.error.textContent) this.#closeAndFocus();      // 沒存成功時留著選單，才看得到原因
  }

  #show(current) {
    document.documentElement.dataset.theme = current;
    for (const button of this.choices.children) {
      button.setAttribute("aria-pressed", String(button.dataset.key === current));
    }
  }

  #open(isOpen) {
    this.menu.hidden = !isOpen;
    this.toggle.setAttribute("aria-expanded", String(isOpen));
  }

  #closeAndFocus() {
    this.toggle.focus();
    this.#open(false);
  }
}
