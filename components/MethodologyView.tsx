"use client";

import { ExternalLink } from "lucide-react";
import { BENCHMARK_DESC_EN, CATEGORY_I18N, useLang } from "@/lib/i18n";
import type { BenchmarkMeta, CategoryId, SnapshotData } from "@/lib/types";
import { ScoringFlow } from "./ScoringFlow";

interface MethodologyViewProps {
  snapshot: SnapshotData;
}

const TIER_BADGE: Record<string, string> = {
  S: "tag o",
  A: "tag",
  B: "tag",
};

export function MethodologyView({ snapshot }: MethodologyViewProps) {
  const { lang, catLabel, tx } = useLang();
  const rules = snapshot.rules;
  const benchmarks = Object.values(snapshot.benchmarks).sort((a, b) => {
    const tierOrder = { S: 0, A: 1, B: 2 };
    if (tierOrder[a.tier] !== tierOrder[b.tier]) return tierOrder[a.tier] - tierOrder[b.tier];
    if (a.scored !== b.scored) return a.scored ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  const categories = Object.keys(snapshot.categories) as CategoryId[];
  const pct = (v: number) => `${Math.round(v * 100)}%`;
  const sw = rules.source_weights;

  const freshnessCell = (b: BenchmarkMeta) => {
    if (!b.scored) {
      return b.last_activity ? (
        <span className="font-mono text-[10.5px] text-[var(--color-muted-foreground)]">{b.last_activity}</span>
      ) : (
        <span className="text-[var(--color-faint)]">—</span>
      );
    }
    const label =
      b.freshness === "current"
        ? tx("现役", "Active")
        : b.freshness === "archived"
          ? tx("已归档", "Archived")
          : b.freshness === "unknown"
            ? tx("无日期", "No date")
            : tx("超 30 天", ">30d");
    const cls = b.freshness === "current" ? "tag g" : "tag w";
    return (
      <div className="flex flex-col items-end gap-0.5">
        <span className={cls}>{label}</span>
        {b.last_activity && (
          <span className="font-mono text-[10px] text-[var(--color-faint)]">
            {b.last_activity}
            {b.age_days !== null ? tx(` · ${b.age_days} 天前`, ` · ${b.age_days}d ago`) : ""}
          </span>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-[var(--color-border)] pb-5">
        <h1 className="text-2xl font-semibold tracking-[-0.025em] text-[var(--color-foreground)] sm:text-[28px]">
          {tx("打分方法与权重体系", "Scoring Methodology & Weights")}
        </h1>
        <p className="mt-1.5 max-w-3xl text-xs text-[var(--color-muted-foreground)] sm:text-sm">
          {tx(
            "BackendIndex 不自己跑私有题库，每条成绩都能溯源到原站，没测过的维度不编分数；在 6 个后端工程维度上分别做 2PL IRT 校准，再汇总成综合分。",
            "BackendIndex runs no private evals, every score links back to its source, and untested dimensions never get a made-up score. Each of the 6 backend dimensions is calibrated separately with 2PL IRT, then combined."
          )}
        </p>
      </div>

      {/* 计分流程总图 + 真实模型示例 */}
      <ScoringFlow snapshot={snapshot} />

      {/* 3 Core Principles */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="blk p-5">
          <div className="font-mono text-xs font-medium text-[var(--color-primary)]">
            01 · {tx("数据驱动 2PL IRT", "Data-Driven 2PL IRT")}
          </div>
          <h3 className="mt-2 text-sm font-semibold text-[var(--color-foreground)]">
            {tx("让数据自己决定基准话语权", "Let Data Weight Benchmarks via Discrimination")}
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-muted-foreground)]">
            {tx(
              "v4 彻底取消人工 S/A/B 档位倍权与日历时间衰减：每个维度单独用边际最大似然拟合两参数 IRT（区分度 a 限制在 0.25–1.45），高信噪比基准自然获得更高的 Fisher 信息量（∝ a²），低区分度噪声基准自动降权，不从其它维度借分。各维度再用全部共同模型按测量精度加权（并补偿单基准后验收缩）对齐到仓库研发刻度，映射为 0–100 分。",
              "v4 removes manual S/A/B tier multipliers and calendar decay: each dimension fits its own 2PL IRT via marginal maximum likelihood (a ∈ [0.25, 1.45]), so clean benchmarks naturally earn higher Fisher information (∝ a²) while noisy benchmarks are automatically down-weighted. Dimensions link onto the Repo scale via precision-weighted alignment on shared models."
            )}
          </p>
        </div>

        <div className="blk p-5">
          <div className="font-mono text-xs font-medium text-[var(--color-gain)]">
            02 · {tx("严格卫生筛选与客观防重复", "Strict Hygiene & Anti-Duplication")}
          </div>
          <h3 className="mt-2 text-sm font-semibold text-[var(--color-foreground)]">
            {tx("宁缺毋滥：直接淘汰毒源与僵尸榜", "Prune Broken & Zombie Feeds, Keep Provenance Clean")}
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-muted-foreground)]">
            {tx(
              `直接清理高拒答失真源（如 Vals Cyber、AA Cyber）、不连通僵尸源与长期停更化石榜；优质民间高鲜度评测（如致知 Debug/Optimization 单题实战）经筛选后仅进对照轨供台账参考、不污染主分。入模仅保留客观防重复与卫生规则：维护方/独立实测 ×${sw.benchmark_run}，厂商自报/转引半权 ×${sw.lab_reported}；同题集拆权、单一来源占比封顶 40%–45%、附带 stderr 观测按方差衰减；剔除定制 SQL Agent、Tinybird 完成率 <50% 及 AA 安全拒答率 >50% 的失真运行。`,
              `Refusal-distorted (e.g. Vals Cyber, AA Cyber), disconnected, and long-dead feeds are pruned outright; curated high-freshness community benchmarks (e.g. Zhizhi Debug/Optimization) enter only as non-IRT references. Scored runs keep only objective safeguards: ×${sw.benchmark_run} independent vs ×${sw.lab_reported} self-reported, shared-question overlap splits, 40–45% family caps, stderr precision attenuation, and filtering of bespoke SQL agents, <50% Tinybird runs, and >50% AA refusal runs.`
            )}
          </p>
        </div>

        <div className="blk p-5">
          <div className="font-mono text-xs font-medium text-[var(--color-warning)]">
            03 · {tx("等权六维与经验贝叶斯", "Equal 6D & Empirical Bayes")}
          </div>
          <h3 className="mt-2 text-sm font-semibold text-[var(--color-foreground)]">
            {tx("零主观默认配比，取消 2 分冒泡补丁", "Zero Subjective Default Ratios, No 2-pt Bubble Guard")}
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-muted-foreground)]">
            {tx(
              `默认总榜采用完全客观的六维等权（各 1/6，原后端侧重配比保留在权重面板预设中），并取消硬编码的 2 分冒泡保护、严格按统计估分排序。合成综合分时，跨维结构标准差 τ₀（当前由数据自动估得 ${rules.reliability_tau ?? 5.5}）不再写死常数，各维按经验贝叶斯信度 r = τ₀² / (τ₀² + SE²) 连续融合实测与跨维基线；已测维度不到权重 ${pct(rules.min_coverage)}（等权下 < 4 维）标为“数据不全”，名次前加 ≈ 并给出区间名次范围。`,
              `The default board uses strictly equal 1/6 weights across all 6 dimensions (backend-focused ratios remain a preset) and removes the hard-coded 2-pt bubble guard in favor of strict statistical ranking. Overall synthesis estimates τ₀ directly from data (currently ${rules.reliability_tau ?? 5.5}) and blends measured scores with cross-dimension baselines via Empirical Bayes reliability r = τ₀² / (τ₀² + SE²). Models covering < ${pct(rules.min_coverage)} (< 4 dims under equal weights) are flagged incomplete with ≈ ranks.`
            )}
          </p>
        </div>
      </div>

      {/* Category Weights */}
      <section>
        <h2 className="mb-3 text-sm font-semibold text-[var(--color-foreground)]">
          {tx("六大后端维度默认权重（等权 1/6）", "Default 6-Dimension Weights (Equal 1/6)")}
        </h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {categories.map((cid) => {
            const cat = snapshot.categories[cid];
            const bmCount = Object.keys(cat.irt_benchmarks || {}).length;
            return (
              <div key={cid} className="blk p-4">
                <div className="flex items-baseline justify-between">
                  <span className="text-[13px] font-semibold text-[var(--color-foreground)]">
                    {catLabel(cid)}
                  </span>
                  <span className="font-mono text-lg font-medium text-[var(--color-primary)]">
                    {(cat.weight * 100).toFixed(1)}%
                  </span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted-foreground)]">
                  {lang === "en" ? CATEGORY_I18N[cid]?.descEn ?? cat.description : cat.description}
                </p>
                <div className="mt-2.5 font-mono text-[10.5px] text-[var(--color-faint)]">
                  {tx(`参与 IRT 校准基准：${bmCount} 项`, `Calibrated benchmarks: ${bmCount}`)}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Benchmark Tier & IRT Registry */}
      <section>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[var(--color-foreground)]">
            {tx(
              `全量追踪基准清单（${benchmarks.length} 项：${snapshot.summary.scored_benchmarks} 项计分 + ${benchmarks.length - snapshot.summary.scored_benchmarks} 项对照）`,
              `Tracked Benchmarks (${benchmarks.length}: ${snapshot.summary.scored_benchmarks} scored + ${benchmarks.length - snapshot.summary.scored_benchmarks} ref)`
            )}
          </h2>
          <span className="text-xs text-[var(--color-muted-foreground)]">
            {tx(
              "注：S/A/B 仅标识题目类型，v4 不附加人工倍权；实际拟合话语权由右侧 IRT 区分度自动决定。",
              "Note: S/A/B labels scope only (no manual multiplier in v4); actual fit weight is driven by IRT discrimination."
            )}
          </span>
        </div>

        <div className="blk p-3">
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead>
                <tr>
                  <th>{tx("定位", "Scope")}</th>
                  <th>{tx("基准名称与说明", "Benchmark & Scope")}</th>
                  <th>{tx("所属维度", "Dimension")}</th>
                  <th className="text-right">{tx("计分模式", "Mode")}</th>
                  <th className="text-right">{tx("活跃度监测", "Activity")}</th>
                  <th className="text-right">{tx("IRT 难度 / 区分度", "IRT Diff / Disc")}</th>
                  <th className="text-right">{tx("IRT 校准模型数", "IRT Models")}</th>
                  <th className="text-right">{tx("原站", "Source")}</th>
                </tr>
              </thead>
              <tbody>
                {benchmarks.map((b) => {
                  const params = snapshot.categories[b.category]?.irt_benchmarks?.[b.id];
                  return (
                    <tr key={b.id}>
                      <td>
                        <span className={TIER_BADGE[b.tier]}>Tier {b.tier}</span>
                      </td>
                      <td>
                        <div className="flex flex-wrap items-center gap-1.5 font-medium text-[var(--color-foreground)]">
                          <span>{b.name}</span>
                          {!b.scored && (
                            <span className="tag w">
                              {b.source_family.includes("Zhizhi")
                                ? tx("民间高鲜度对照", "Community Ref")
                                : tx("仅对照参考", "Ref Only")}
                            </span>
                          )}
                          {b.scored && b.core === false && <span className="tag">{tx("辅助子项", "Auxiliary")}</span>}
                          {b.scored && b.comparable === false && (
                            <span
                              className="tag w"
                              title={tx(
                                "和本维度主榜共同模型不足，没法放在同一把尺子上比，成绩只留在台账里",
                                "Too few shared models with this dimension's main set; kept in the ledger only"
                              )}
                            >
                              {tx("不连通 · 未计分", "Disconnected · not scored")}
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 text-[11.5px] text-[var(--color-muted-foreground)]">
                          {lang === "en" ? BENCHMARK_DESC_EN[b.id] ?? b.description : b.description}
                        </div>
                      </td>
                      <td className="text-xs text-[var(--color-muted-foreground)]">{catLabel(b.category)}</td>
                      <td className="text-right font-mono font-medium tabular-nums text-[var(--color-foreground)]">
                        {b.scored ? tx("IRT 自动定权", "IRT Auto") : "Ref"}
                      </td>
                      <td className="text-right">{freshnessCell(b)}</td>
                      <td className="text-right font-mono text-[11px] tabular-nums text-[var(--color-muted-foreground)]">
                        {params
                          ? `${params.difficulty >= 0 ? "+" : ""}${params.difficulty.toFixed(2)} / ${params.discrimination.toFixed(2)}`
                          : "—"}
                      </td>
                      <td className="text-right font-mono tabular-nums text-[var(--color-muted-foreground)]">
                        {params ? params.n_models : "—"}
                      </td>
                      <td className="text-right">
                        <a
                          href={b.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="ib inline-flex"
                          aria-label={tx(`打开 ${b.name} 原站`, `Open ${b.name} source`)}
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Source Health */}
      <section>
        <h2 className="mb-3 text-sm font-semibold text-[var(--color-foreground)]">
          {tx(`ETL 数据管道健康状态（${snapshot.method}）`, `ETL Pipeline Health (${snapshot.method})`)}
        </h2>
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          {Object.entries(snapshot.source_health).map(([src, info]) => (
            <div key={src} className="blk p-3.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span
                  className="truncate font-mono text-[11px] font-medium text-[var(--color-foreground)]"
                  title={src}
                >
                  {src}
                </span>
                {info.status === "ok" ? (
                  <span className="lamp-dot shrink-0" />
                ) : (
                  <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--color-loss)]" />
                )}
              </div>
              <div className="mt-1 font-mono text-[10.5px] text-[var(--color-muted-foreground)]">
                {info.status !== "ok"
                  ? tx("抓取失败", "fetch failed")
                  : info.observations !== undefined
                    ? `${info.observations} obs`
                    : "ok"}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
