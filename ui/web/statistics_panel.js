// 統計面板：畫出最快、平均與 TPS。數字由 Python 計算，這裡只負責顯示。

const element = (id) => document.getElementById(id);
const format = (value) => (value === null ? "—" : value.toFixed(2));

export class StatisticsPanel {
  /** onOpenBest(id)：使用者想看歷史最快那一次。 */
  constructor(api, onOpenBest) {
    this.api = api;
    this.bestId = null;
    element("best").addEventListener("click", () => onOpenBest(this.bestId));
  }

  async refresh() {
    const { count, best, mean, tps, averages } = await this.api.get_statistics();
    this.count = count;
    this.bestId = best?.id ?? null;
    element("best").textContent = format(best?.seconds ?? null);
    element("best").disabled = best === null;
    element("mean").textContent = format(mean);
    element("tps").textContent = format(tps);
    element("averages").replaceChildren(...averages.map(({ size, current, best: fastest }) => {
      const row = document.createElement("tr");
      const name = document.createElement("th");
      name.scope = "row";
      name.textContent = `AO${size}`;
      row.append(name, ...[current, fastest].map((value) => {
        const cell = document.createElement("td");
        cell.textContent = format(value);
        return cell;
      }));
      return row;
    }));
  }
}
