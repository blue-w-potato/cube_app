// 對齊提示：請使用者把方塊放平，對齊後短暫顯示「已對齊」再消失。要不要問由 Python 決定。

const DONE_MILLISECONDS = 1000;

export class AlignmentPrompt {
  constructor({ box, title, hint, skip }, onSkip) {
    this.box = box;
    this.title = title;
    this.hint = hint;
    this.skip = skip;
    this.question = title.textContent;
    this.isAsking = false;
    this.count = 0;
    this.timer = null;
    skip.addEventListener("click", onSkip);
  }

  /** count：到目前為止放平對齊過幾次，變多就是剛剛對齊了。 */
  update({ isAsking, count }) {
    if (isAsking && !this.isAsking) this.#ask();
    if (!isAsking && this.isAsking) {
      if (count > this.count) this.#showDone();
      else this.box.hidden = true;                 // 略過、斷線，或由剛解完的那次修正
    }
    this.isAsking = isAsking;
    this.count = count;
  }

  #ask() {
    clearTimeout(this.timer);
    this.#fill(this.question, false);
  }

  #showDone() {
    this.#fill("已對齊", true);
    this.timer = setTimeout(() => { this.box.hidden = true; }, DONE_MILLISECONDS);
  }

  #fill(text, isDone) {
    this.title.textContent = text;
    this.hint.hidden = this.skip.hidden = isDone;
    this.box.hidden = false;
  }
}
