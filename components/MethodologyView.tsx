"use client";

import type { CSSProperties } from "react";
import { categoryIds, countedTaskSets, weightColumns } from "@/lib/board";
import { formatDay, percent } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import type { Benchmark, Snapshot } from "@/lib/types";

const vars = (v: Record<string, string | number>) => v as CSSProperties;

export function MethodologyView({ snapshot }: { snapshot: Snapshot }) {
  const { lang, viewLabel, tx } = useLang();
  const { rules, validation: v, summary } = snapshot;
  const cats = categoryIds(snapshot);
  const sets = countedTaskSets(snapshot);
  const months = Math.round(rules.max_model_age_days / 30.4);

  const reason = (b: Benchmark) =>
    b.status === "stale"
      ? tx(`停更了，最新只测到 ${b.newest_model}`, `Gone quiet, last tested ${b.newest_model}`)
      : b.status === "claims_only"
        ? tx("只有厂商自己报的成绩", "Only the makers' own claims")
        : b.status === "too_few"
          ? tx("测过的现役模型太少", "Too few current models tested")
          : tx("没有现役模型的成绩", "No results for current models");
  const leftOut = [
    ...Object.values(snapshot.benchmarks)
      .filter((b) => b.status !== "counted")
      .map((b) => ({ name: b.name, url: b.url, why: reason(b) })),
    ...snapshot.left_out.map((t) => ({ name: t.name, url: t.url, why: t[lang] })),
  ];

  return (
    <>
      <section className="sky night">
        <h1 className="h-page shell">{tx("怎么算的", "How it works")}</h1>
        <div className="shell mt-10 grid gap-x-14 gap-y-9 md:grid-cols-3">
          {[
            [
              summary.results.toLocaleString("en-US"),
              tx("条独立实测成绩。厂商自己报的，一条都不算。", "independent results. What makers claim themselves never counts."),
            ],
            [
              percent(v.hidden_test_accuracy),
              tx(
                "的情况下，拿一项没算进排名的测试来核对，它和排名都说同一个模型更强。抛硬币只有 50%。",
                "of the time, a test we left out agrees with our ranking on which of two models is better. A coin toss would agree 50% of the time."
              ),
            ],
            [
              tx(`${months} 个月`, `${months} months`),
              tx("发布超过这么久的模型就下榜，被厂商停用的也下榜。", "is the oldest a model can be. Retired models leave the board too."),
            ],
          ].map(([big, text]) => (
            <div key={text}>
              <div className="h-page">{big}</div>
              <p className="mt-2 max-w-[32ch] text-[17px] text-ink-2">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="shell mt-14">
        <h2 className="h-section">{tx("权重固定", "The weights are fixed")}</h2>
        <div className="shares mt-5" style={vars({ "--cols": weightColumns(snapshot) })}>
          {cats.map((c) => (
            <div key={c} style={{ background: `var(--${c}-fill)` }}>
              <h3 className="text-[19px]">{viewLabel(c)}</h3>
              <div className="h-page">{percent(snapshot.categories[c].weight)}</div>
            </div>
          ))}
        </div>
        <details className="more mt-5">
          <summary>{tx("为什么是这个比例？", "Why these numbers?")}</summary>
          <p className="prose mt-3 text-ink-2">
            {tx(
              "按开发者的时间花在哪来定：两份公开调查取平均，凑成整数。它们都不是专门调查后端的，也没有把数据库单列出来，所以只能算大致的依据。",
              "They follow where developers spend their time: the average of two public surveys, rounded. Neither is about backend only or lists database work separately, so take them as a rough guide."
            )}
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="list max-w-[760px]">
              <thead>
                <tr>
                  <th />
                  {cats.map((c) => (
                    <th key={c}>{viewLabel(c)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {snapshot.weight_sources.map((s) => (
                  <tr key={s.name}>
                    <td>
                      <a className="link font-bold" href={s.url} target="_blank" rel="noreferrer">
                        {s.name}
                      </a>
                      <span className="block text-[13px] text-ink-3">{s[lang]}</span>
                    </td>
                    {cats.map((c) => (
                      <td key={c}>{percent(s.shares[c])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="prose mt-4 text-ink-2">
            {tx(
              `换成三等分，或者让任何一项占一半，前 20 名里最多也只挪 ${v.weight_shift} 位。`,
              `With equal thirds, or any one area at half, no model in the top 20 moves more than ${v.weight_shift} places.`
            )}
          </p>
        </details>
        <details className="more">
          <summary>{tx("分数具体怎么来的？", "How is a score worked out?")}</summary>
          <ol className="prose mt-3 list-decimal space-y-2 pl-5 text-ink-2">
            <li>
              {tx(
                `只收最近 ${rules.max_test_age_days} 天还在测新模型的测试；同一套题被几家重跑，只算一次。`,
                `Only tests that tried a new model in the last ${rules.max_test_age_days} days count, and a set of questions counts once, however many labs reran it.`
              )}
            </li>
            <li>
              {tx(
                "每项测试有多难、有多准，从所有成绩里一起算出来。总和别人对不上的测试，影响自动变小。",
                "How hard and how reliable each test is comes from all the results together. A test that keeps disagreeing with the rest counts for less."
              )}
            </li>
            <li>
              {tx(
                "分数是 0 到 100：假如把榜上所有测试都考一遍，平均能通过百分之多少。",
                "A score runs from 0 to 100: the share of tasks a model would pass on average if it sat every test here."
              )}
            </li>
            <li>
              {tx(
                "三个维度都考过，才有名次。缺一个的，得分只算另外两个，比例不变。",
                "A model gets a rank once it has been tested in all three areas. If one is missing, its score is the average of the other two, in the same proportion."
              )}
            </li>
          </ol>
        </details>
      </section>

      <section className="shell mt-16">
        <h2 className="h-section">{tx(`${sets.length} 项测试`, `${sets.length} tests`)}</h2>
        {cats.map((c) => (
          <div key={c} className="mt-7">
            <h3 className="text-[19px]">
              <span className="swatch" style={vars({ "--hue": `var(--${c})` })} />
              {viewLabel(c)}
            </h3>
            <table className="list mt-2">
              <tbody>
                {sets
                  .filter((s) => s.category === c)
                  .map((s) => (
                    <tr key={s.id}>
                      <td className="w-[26%] min-w-[130px]">
                        <a className="link font-bold" href={snapshot.benchmarks[s.id].url} target="_blank" rel="noreferrer">
                          {s.name}
                        </a>
                      </td>
                      <td className="text-ink-2">
                        {snapshot.benchmarks[s.id][lang]}
                        {!snapshot.benchmarks[s.id].public_tasks && (
                          <span className="tag">{tx("题目不公开", "private questions")}</span>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        ))}

        <details className="more mt-8">
          <summary>{tx(`看过但没收的 ${leftOut.length} 项测试`, `${leftOut.length} tests we left out, and why`)}</summary>
          <table className="list mt-3">
            <tbody>
              {leftOut.map((t) => (
                <tr key={t.name}>
                  <td className="w-[26%] min-w-[130px]">
                    <a className="link font-bold" href={t.url} target="_blank" rel="noreferrer">
                      {t.name}
                    </a>
                  </td>
                  <td className="text-ink-2">{t.why}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
        {snapshot.pending.length > 0 && (
          <details className="more">
            <summary>
              {tx(`还在等成绩的 ${snapshot.pending.length} 个新模型`, `${snapshot.pending.length} new models waiting for results`)}
            </summary>
            <table className="list mt-3">
              <tbody>
                {snapshot.pending.map((p) => (
                  <tr key={p.name}>
                    <td className="w-[26%] min-w-[130px] font-bold">{p.name}</td>
                    <td className="text-ink-2">
                      {p.lab}, {formatDay(p.released, lang)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
      </section>
    </>
  );
}
