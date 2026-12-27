// 畫折線圖與長條圖（SVG）。只認識點、線和長條，不知道它們代表什麼。

const SVG = "http://www.w3.org/2000/svg";
const MARGIN = { top: 28, right: 24, bottom: 48, left: 56 };
const MOST_DOTS = 60;            // 點太多時會糊成一片，只畫線
const WIDEST_BAR = 90;
const LABEL_SPACE = 34;          // 標籤之間至少隔多遠才不會重疊

/** points：[{ number, value }]，由舊到新。decimals 是數值的小數位數。best 是其中一點。
 *  trend：直線的兩端與上下範圍 { start, end, spread, isClear }，沒有就是 null。 */
export function drawLine(container, points, unit, decimals, best, trend) {
  const area = prepare(container);
  const values = points.map(({ value }) => value);
  if (trend) {                   // 刻度要放得下整條線與範圍
    for (const { value } of [trend.start, trend.end]) values.push(value - trend.spread, value + trend.spread);
  }
  const scaleY = ticksFor(Math.min(...values), Math.max(...values), 5, decimals ? 0.1 : 1);
  const [first, last] = [points[0].number, points.at(-1).number];
  const x = (number) => (first === last ? (area.left + area.right) / 2
    : area.left + (area.right - area.left) * (number - first) / (last - first));
  const y = (value) => area.bottom
    - (area.bottom - area.top) * (value - scaleY[0]) / (scaleY.at(-1) - scaleY[0]);

  drawScale(area, scaleY, y);
  const numbers = first === last ? [first]
    : ticksFor(first, last, 8, 1).filter((number) => number >= first && number <= last);
  for (const number of numbers) {
    area.add("text", { x: x(number), y: area.bottom + 18, "text-anchor": "middle" }, number);
  }
  if (trend) {
    const { start, end, spread } = trend;
    const corners = [[start, spread], [end, spread], [end, -spread], [start, -spread]];
    area.add("polygon", { class: "trend-band",
      points: corners.map(([{ number, value }, distance]) => `${x(number)},${y(value + distance)}`).join(" ") });
  }
  area.add("polyline", { points: points.map((point) => `${x(point.number)},${y(point.value)}`).join(" "), class: "line" });
  for (const point of points) {
    const isShown = points.length <= MOST_DOTS || point === points.at(-1);
    area.add("circle", { cx: x(point.number), cy: y(point.value), r: isShown ? 4 : 0, class: "point" });
  }
  if (trend) {
    const { start, end, isClear } = trend;
    area.add("line", { x1: x(start.number), x2: x(end.number), y1: y(start.value), y2: y(end.value),
      class: isClear ? "trend" : "trend unclear" });
  }
  area.add("circle", { cx: x(best.number), cy: y(best.value), r: 6, class: "best" });
  const latest = points.at(-1);
  area.add("text", { x: x(latest.number), y: y(latest.value) - 10, class: "count",
    "text-anchor": first === last ? "middle" : "end" }, latest.value.toFixed(decimals));
  area.describe(unit, "第幾次解題（左舊右新）");
}

/** bars：[{ start, count }]。有幾條就平均分配寬度。 */
export function drawBars(container, bars, unit, barWidth) {
  const area = prepare(container);
  const slot = (area.right - area.left) / bars.length;
  const thickness = Math.min(slot * 0.7, WIDEST_BAR);
  const most = Math.max(...bars.map(({ count }) => count));
  const scaleY = ticksFor(0, most, 5, 1);
  const y = (count) => area.bottom - (area.bottom - area.top) * count / scaleY.at(-1);
  const labelEvery = Math.ceil(LABEL_SPACE / slot);

  drawScale(area, scaleY, y);
  bars.forEach(({ start, count }, index) => {
    const center = area.left + slot * (index + 0.5);
    const height = area.bottom - y(count);
    area.add("rect", { x: center - thickness / 2, y: y(count), width: thickness, height, class: "bar" });
    area.add("text", { x: center, y: y(count) - 7, "text-anchor": "middle", class: "count" }, count);
    if (index % labelEvery === 0) {
      area.add("text", { x: center, y: area.bottom + 18, "text-anchor": "middle" }, trimmed(start));
    }
  });
  area.add("line", { x1: area.left, x2: area.right, y1: area.bottom, y2: area.bottom, class: "axis" });
  area.describe("次數", `${unit}（每 ${barWidth} 一條，標示的是起點）`);
}

/** 左側的刻度，以及每個刻度的橫線。y 把數值換成高度。 */
function drawScale(area, ticks, y) {
  for (const tick of ticks) {
    area.add("line", { x1: area.left, x2: area.right, y1: y(tick), y2: y(tick), class: "grid" });
    area.add("text", { x: area.left - 8, y: y(tick) + 4, "text-anchor": "end", class: "tick" }, trimmed(tick));
  }
}

/** 清空容器，建立和它一樣大的畫布。 */
function prepare(container) {
  const { clientWidth: width, clientHeight: height } = container;
  const svg = create("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  container.replaceChildren(svg);
  const area = {
    left: MARGIN.left, right: width - MARGIN.right, top: MARGIN.top, bottom: height - MARGIN.bottom,
    add(name, attributes, text = "") {
      const item = create(name, attributes);
      item.textContent = text;
      svg.append(item);
    },
    describe(vertical, horizontal) {
      area.add("text", { x: 8, y: 14 }, vertical);
      area.add("text", { x: (area.left + area.right) / 2, y: height - 8, "text-anchor": "middle" }, horizontal);
    },
  };
  return area;
}

function create(name, attributes) {
  const item = document.createElementNS(SVG, name);
  Object.entries(attributes).forEach(([key, value]) => item.setAttribute(key, value));
  return item;
}

/** 涵蓋 lowest 到 highest 的整齊刻度，間隔是 1、2、5 的倍數。 */
function ticksFor(lowest, highest, wanted, smallest = 0.1) {
  const rough = Math.max((highest - lowest) / wanted, smallest);
  const power = 10 ** Math.floor(Math.log10(rough) + 1e-9);
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((size) => size >= rough - 1e-9);
  const start = Math.floor(lowest / step + 1e-9);
  const end = Math.max(Math.ceil(highest / step - 1e-9), start + 1);
  return Array.from({ length: end - start + 1 }, (_, index) => (start + index) * step);
}

const trimmed = (value) => String(Number(value.toFixed(2)));
