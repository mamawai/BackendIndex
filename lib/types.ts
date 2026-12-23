export type CategoryId = "code" | "systems" | "security";

export type BoardView = CategoryId | "overall";

export interface CategoryMeta {
  zh: string;
  en: string;
  weight: number;
}

/** counted = 计分；其余都不计分，值就是原因 */
type TestStatus ="counted" | "stale" | "claims_only" | "too_few" | "no_data";

export interface Benchmark {
  id: string;
  name: string;
  short: string;
  category: CategoryId;
  /** 同一套题的不同跑法共用一个 task_set，合起来算一份证据 */
  task_set: string;
  runner: string;
  url: string;
  zh: string;
  en: string;
  /** false = 题目不公开，没法核对题目本身 */
  public_tasks: boolean;
  status: TestStatus;
  newest_model: string | null;
  /** 计分的测试才有：多少个模型参与了计分 */
  n_models?: number;
}

export interface TestResult {
  display: string;
  value: number;
  /** 离这项测试目前最好成绩的比例，1 = 保持纪录 */
  of_record: number;
}

export interface LedgerRow {
  benchmark: string;
  display: string;
  counted: boolean;
  /** true = 模型厂商自己报的数 */
  claim: boolean;
  source: string;
  url: string;
  harness: string | null;
  effort: string | null;
  date: string | null;
  cost_usd: number | null;
  cost_unit: "per_task" | "per_run" | null;
}

export interface ModelEntry {
  id: string;
  name: string;
  lab: string;
  released: string;
  open_weights: boolean;
  context: number | null;
  /** 每百万 token 的 3:1 输入输出混合价 */
  price: number | null;
  /** null = 有维度还没考过，暂不排名 */
  rank: number | null;
  score: number;
  category_scores: Record<CategoryId, number | null>;
  results: Record<string, TestResult>;
  ledger: LedgerRow[];
}

interface PendingModel {
  name: string;
  lab: string;
  released: string;
}

export interface Snapshot {
  generated_at: string;
  rules: {
    max_model_age_days: number;
    max_test_age_days: number;
  };
  validation: {
    hidden_test_accuracy: number;
    /** 换成三等分、或让某个维度占一半，前 20 名里最多挪几位 */
    weight_shift: number;
  };
  categories: Record<CategoryId, CategoryMeta>;
  /** 固定权重的依据：开发者的时间实际花在哪 */
  weight_sources: { name: string; url: string; zh: string; en: string; shares: Record<CategoryId, number> }[];
  benchmarks: Record<string, Benchmark>;
  summary: { models: number; tests: number; results: number };
  /** 有名次的按名次排，没考全的跟在后面 */
  models: ModelEntry[];
  pending: PendingModel[];
  /** 看过但没收的测试和原因 */
  left_out: { name: string; url: string; zh: string; en: string }[];
}
