// 分析畫面：記住選了什麼，把 Python 算好的資料交給摘要與圖表。

import { drawBars, drawLine } from "./chart.js";
import { ChoiceBar } from "./choice_bar.js";

const element = (id) => document.getElementById(id);

export class AnalysisScreen {
  constructor(api) {
    this.api = api;
    this.isActive = false;
    this.chosen = null;              // { kind, topic }，各是 { key, title }
    this.range = "";                 // 最近幾次；空字串表示全部
    this.data = null;
    this.bar = new ChoiceBar(element("choices"), (name, choice) => {
      this.chosen = { ...this.chosen, [name]: choice };
      this.#refresh();
    });
    this.ranges = [...document.querySelectorAll("[data-range]")];
    this.ranges.forEach((button) => button.addEventListener("click", () => {
      this.range = button.dataset.range;
      this.#refresh();
    }));
    new ResizeObserver(() => this.#draw()).observe(element("chart"));
  }

  async activate() {
    this.isActive = true;
    if (!this.chosen) {
      this.bar.fill(await this.api.get_menus());
      this.chosen = await this.api.get_start();
    }
    await this.#refresh();           // 離開期間可能多了或少了紀錄
  }

  deactivate() {
    this.isActive = false;
    this.bar.close();
  }

  /** 多了一筆紀錄。沒有開著時不必做事，打開時本來就會重算。 */
  async noticeNewSolve() {
    if (this.isActive && this.chosen) await this.#refresh();
  }

  async #refresh() {
    const { chosen, range } = this;
    this.bar.show("kind", chosen.kind);
    this.bar.show("topic", chosen.topic);
    this.ranges.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.range === range)));

    const data = await this.api.get_chart(chosen.kind.key, chosen.topic.key, range ? Number(range) : null);
    if (chosen !== this.chosen || range !== this.range) return;      // 等待時又選了別的
    this.data = data;
    this.#showTrend();
    this.#showSummary();
    this.#showMessage();
    this.#draw();
    Object.assign(element("chart").dataset, { kind: chosen.kind.key, topic: chosen.topic.key, range });
  }

  #showTrend() {
    const { trend } = this.data;
    element("trend").hidden = !trend;
    if (!trend) return;
    for (const name of ["improvement", "stability"]) {
      element(name).textContent = trend[name].text;
      element(`${name}-note`).textContent = trend[name].note;
    }
  }

  #showSummary() {
    const { summary, points } = this.data;
    const items = summary ? summaryItems(this.data) : [];
    element("chart-summary").replaceChildren(...items.map(([name, text, mark]) => {
      const item = document.createElement("span");
      if (mark && points.length) {               // 折線圖上有這個記號，順便當圖例
        const sample = document.createElement("i");
        sample.className = mark;
        item.append(sample);
      }
      const value = document.createElement("strong");
      value.textContent = text;
      item.append(`${name} `, value);
      return item;
    }));
  }

  #showMessage() {
    const { message, progress } = this.data;
    element("chart-message").textContent = message;
    element("chart-empty").hidden = !message;
    element("chart").hidden = Boolean(message);  // 沒有圖時讓出位置，說明才會在正中間
    element("chart-progress").hidden = !progress;
    if (progress) Object.assign(element("chart-progress"), { max: progress.needed, value: progress.have });
  }

  #draw() {
    const chart = element("chart");
    if (!this.data) return;
    const { points, bars, unit, decimals, barWidth, summary, trend, message } = this.data;
    if (message) chart.replaceChildren();
    if (!chart.clientWidth || !chart.clientHeight) return;      // 畫面沒有顯示，之後大小改變時會再畫
    chart.setAttribute("aria-label", describe(this.chosen, this.data));
    if (points.length) drawLine(chart, points, unit, decimals, summary.best, trend && trend.line);
    else drawBars(chart, bars, unit, barWidth);
  }
}

/** 每一項是 [名稱, 數值, 圖上的記號]。 */
function summaryItems({ summary: { count, latest, best, average }, unit, decimals }) {
  const shown = (value, digits = decimals) => `${value.toFixed(digits)} ${unit}`;
  const items = [["筆數", String(count)], ["最近", shown(latest)], ["最佳", shown(best.value), "best"]];
  if (average !== null) items.push(["平均", shown(average, 2)]);
  return items;
}

/** 給螢幕報讀軟體的說明。 */
function describe({ kind, topic }, data) {
  const title = `${topic.title}的${kind.title}`;
  if (data.bars.length) return `${title}：${data.bars.map(({ start, count }) => `${start} 有 ${count} 次`).join("、")}`;
  const items = summaryItems(data);
  if (data.trend) items.push(["進步幅度", data.trend.improvement.text], ["穩定度", data.trend.stability.text]);
  return `${title}：${items.map(([name, text]) => `${name} ${text}`).join("、")}`;
}
