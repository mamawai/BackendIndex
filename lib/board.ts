import type { Benchmark, BoardView, CategoryId, ModelEntry, Snapshot, TestResult } from "./types";

/** 界面上的一项测试；同一套题可能有几家各跑了一遍 */
export interface TaskSet {
  id: string;
  short: string;
  name: string;
  category: CategoryId;
  benchmarks: Benchmark[];
}

interface TestBar {
  set: TaskSet;
  /** 离纪录有多近，几家都跑过就取平均 */
  height: number;
  runs: { benchmark: Benchmark; result: TestResult }[];
}

export interface Row {
  model: ModelEntry;
  rank: number | null;
  score: number;
}

export function categoryIds(snapshot: Snapshot): CategoryId[] {
  return Object.keys(snapshot.categories) as CategoryId[];
}

/** 三个维度的列宽，按权重来分：50fr 35fr 15fr；--least 是样式里定的最窄宽度 */
export function weightColumns(snapshot: Snapshot): string {
  return categoryIds(snapshot)
    .map((c) => `minmax(var(--least, 0px), ${snapshot.categories[c].weight * 100}fr)`)
    .join(" ");
}

/** 计分的题按维度排好，同一维度里测过的模型多的在前 */
export function countedTaskSets(snapshot: Snapshot): TaskSet[] {
  const order = categoryIds(snapshot);
  const sets = new Map<string, TaskSet>();
  for (const b of Object.values(snapshot.benchmarks)) {
    if (b.status !== "counted") continue;
    const main = snapshot.benchmarks[b.task_set];
    const set = sets.get(b.task_set) ?? {
      id: b.task_set,
      short: main.short,
      name: main.name,
      category: b.category,
      benchmarks: [],
    };
    set.benchmarks.push(b);
    sets.set(b.task_set, set);
  }
  const reach = (s: TaskSet) => Math.max(...s.benchmarks.map((b) => b.n_models ?? 0));
  return [...sets.values()].sort(
    (a, b) => order.indexOf(a.category) - order.indexOf(b.category) || reach(b) - reach(a)
  );
}

/** 每项测试的成绩，没考过的是 null */
export function testBars(model: ModelEntry, sets: TaskSet[]): (TestBar | null)[] {
  return sets.map((set) => {
    const runs = set.benchmarks
      .filter((b) => model.results[b.id])
      .map((benchmark) => ({ benchmark, result: model.results[benchmark.id] }));
    if (!runs.length) return null;
    return {
      set,
      runs,
      height: runs.reduce((sum, r) => sum + r.result.of_record, 0) / runs.length,
    };
  });
}

/** 这项测试的成绩，几家都跑过就取平均 */
export function barValue(bar: TestBar): number {
  return bar.runs.reduce((sum, r) => sum + r.result.value, 0) / bar.runs.length;
}

/** 成绩怎么写：通过率写百分比，加速比这类保留原单位 */
export function barLabel(bar: TestBar): string {
  const shown = bar.runs[0].result.display;
  if (shown.endsWith("×")) return shown;
  const mean = barValue(bar);
  return `${mean.toFixed(mean < 10 ? 1 : 0)}%`;
}

/** 总榜里没考全的也按得分排进来，只是没有名次；单个维度里，考过这个维度的都有名次 */
export function rowsFor(models: ModelEntry[], view: BoardView): Row[] {
  if (view === "overall")
    return models
      .map((model) => ({ model, rank: model.rank, score: model.score }))
      .sort((a, b) => b.score - a.score);
  return models
    .filter((m) => m.category_scores[view] !== null)
    .map((model) => ({ model, score: model.category_scores[view]! }))
    .sort((a, b) => b.score - a.score)
    .map((row, i) => ({ ...row, rank: i + 1 }));
}

/** 花同样的钱买不到更高分的那些模型，按价格从低到高；没有名次的不参与 */
export function valueFrontier(models: ModelEntry[]): ModelEntry[] {
  const priced = models
    .filter((m) => m.price && m.rank !== null)
    .sort((a, b) => a.price! - b.price! || b.score - a.score);
  const best: ModelEntry[] = [];
  for (const m of priced) if (!best.length || m.score > best[best.length - 1].score) best.push(m);
  return best;
}
