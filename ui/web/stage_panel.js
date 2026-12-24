// 階段面板：畫出各階段的長短與停頓位置，並回報使用者點了哪一段。不知道播放器的存在。

export class StagePanel {
  /** onSelect(turnCount)：使用者想跳到「轉完第幾步」的時刻。 */
  constructor({ bar, list, message }, onSelect) {
    this.bar = bar;
    this.list = list;
    this.message = message;
    this.onSelect = onSelect;
    this.stages = [];
  }

  /** timeline 的 start、end 和時間軸相同，長條才能與時間軸對齊。 */
  load(stages, pauses, timeline) {
    this.stages = stages;
    this.message.hidden = stages.length > 0;
    this.bar.replaceChildren(
      ...stages.filter((stage) => !isSkipped(stage)).map((stage) => this.#createSegment(stage, timeline)),
      ...(stages.length ? pauses.map((pause) => createPauseMark(pause, timeline)) : []),
    );
    const longest = Math.max(...stages.map(secondsOf));
    this.cards = stages.map((stage) => this.#createCard(stage, longest));
    this.list.replaceChildren(...this.cards);
  }

  highlight(turnsDone) {
    this.stages.forEach((stage, index) => {
      const isCurrent = stage.startTurn <= turnsDone && turnsDone < stage.endTurn;
      this.cards[index].setAttribute("aria-current", isCurrent ? "step" : "false");
    });
  }

  #createSegment(stage, timeline) {
    const segment = document.createElement("div");
    segment.className = "segment";
    segment.title = describe(stage);
    placeOnTimeline(segment, stage, timeline);
    segment.addEventListener("click", () => this.onSelect(stage.startTurn));
    return segment;
  }

  #createCard(stage, longest) {
    const card = document.createElement("button");
    card.disabled = isSkipped(stage);
    card.title = describe(stage);
    card.append(
      createText("span", stage.name),
      createText("strong", isSkipped(stage) ? "跳過" : secondsOf(stage).toFixed(2)),
      createSplitBar(stage, longest),
      createText("small", isSkipped(stage) ? "" : `停頓 ${stage.pausedSeconds.toFixed(1)}`),
    );
    card.addEventListener("click", () => this.onSelect(stage.startTurn));
    return card;
  }
}

const secondsOf = (stage) => stage.endSeconds - stage.startSeconds;
const isSkipped = (stage) => stage.startTurn === stage.endTurn;

function describe(stage) {
  if (isSkipped(stage)) return `${stage.name}：完成前一階段時已同時完成`;
  return `${stage.name}：${secondsOf(stage).toFixed(2)} 秒，${stage.endTurn - stage.startTurn} 步\n`
    + `轉動 ${stage.turningSeconds.toFixed(2)} 秒，停頓 ${stage.pausedSeconds.toFixed(2)} 秒`;
}

function createText(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

/** 轉動與停頓的長度，以最長的階段為滿格，方便互相比較。 */
function createSplitBar(stage, longest) {
  const bar = document.createElement("div");
  bar.className = "split";
  for (const [kind, seconds] of [["turning", stage.turningSeconds], ["paused", stage.pausedSeconds]]) {
    if (seconds <= 0) continue;
    const part = document.createElement("i");
    part.className = kind;
    part.style.width = `${(seconds / longest) * 100}%`;
    bar.append(part);
  }
  return bar;
}

function createPauseMark(pause, timeline) {
  const mark = document.createElement("div");
  mark.className = "pause";
  placeOnTimeline(mark, pause, timeline);
  return mark;
}

function placeOnTimeline(node, { startSeconds, endSeconds }, { start, end }) {
  const percent = (seconds) => (seconds / (end - start)) * 100;
  node.style.left = `${percent(startSeconds - start)}%`;
  node.style.width = `${percent(endSeconds - startSeconds)}%`;
}
