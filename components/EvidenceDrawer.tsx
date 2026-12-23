"use client";

import { useEffect, useMemo, useRef, type CSSProperties } from "react";
import { Check, ChevronLeft, ChevronRight, Plus, X } from "lucide-react";
import { barLabel, categoryIds, countedTaskSets, testBars, weightColumns } from "@/lib/board";
import { formatContext, formatCost, formatDay, formatPrice, percent } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import { MAX_COMPARE } from "@/lib/route";
import type { ModelEntry, Snapshot } from "@/lib/types";
import { LabLogo } from "./LabLogo";
import { PartialReason } from "./PartialScore";
import { TestName } from "./TestNote";

const vars = (v: Record<string, string | number>) => v as CSSProperties;

/** 点开一个模型：分数怎么拼出来的，一层层往下看 */
export function EvidenceDrawer({
  model,
  previous,
  next,
  snapshot,
  picked,
  onPick,
  onStep,
  onClose,
}: {
  model: ModelEntry;
  previous?: ModelEntry;
  next?: ModelEntry;
  snapshot: Snapshot;
  picked: string[];
  onPick: (id: string) => void;
  onStep: (id: string) => void;
  onClose: () => void;
}) {
  const { lang, viewLabel, tx } = useLang();
  const ref = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const sets = useMemo(() => countedTaskSets(snapshot), [snapshot]);

  useEffect(() => {
    // 用浏览器的后退关掉时，焦点也要回到刚才点的那一行
    const from = document.activeElement as HTMLElement;
    ref.current!.showModal();
    title.current!.focus();
    return () => from.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    ref.current!.scrollTop = 0;
  }, [model]);

  const inTray = picked.includes(model.id);
  const bars = testBars(model, sets).filter((b) => b !== null);
  const facts: [string, string, string?][] = [
    model.rank
      ? [tx("名次", "Rank"), String(model.rank)]
      : [tx("名次", "Rank"), "–", tx("还没考全", "not fully tested")],
    [tx("得分", "Score"), model.score.toFixed(1)],
    [
      tx("价格", "Price"),
      formatPrice(model.price),
      tx("每百万 token，输入输出 3:1 混合", "per million tokens, input and output blended 3:1"),
    ],
    [tx("上下文", "Context"), formatContext(model.context)],
  ];

  return (
    <dialog
      ref={ref}
      className="sheet"
      aria-labelledby="sheet-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
      onKeyDown={(e) => {
        const to = e.key === "ArrowLeft" ? previous : e.key === "ArrowRight" ? next : undefined;
        // Alt（苹果是 ⌘）加方向键是浏览器的后退、前进
        if (to && !e.altKey && !e.metaKey) onStep(to.id);
      }}
    >
      {/* 撑满整个面板，点到空白处才不会当成点了外面 */}
      <div className="min-h-full px-5 pt-6 pb-16 sm:px-9">
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3 sm:gap-4">
            <span className="text-[34px] leading-none sm:text-[42px]">
              <LabLogo lab={model.lab} />
            </span>
            <div className="min-w-0">
              <h2 ref={title} id="sheet-title" className="h-section outline-none" tabIndex={-1}>
                {model.name}
              </h2>
              <p className="mt-1 text-[15px] text-ink-3">
                {model.lab}, <span className="whitespace-nowrap">{formatDay(model.released, lang, true)}</span>
              </p>
            </div>
          </div>
          <div className="flex shrink-0">
            {([
              [previous, ChevronLeft, tx("上一个", "Previous")],
              [next, ChevronRight, tx("下一个", "Next")],
            ] as const).map(([to, Icon, label]) => (
              <button
                key={label}
                type="button"
                className="tool"
                aria-disabled={!to}
                title={to?.name}
                aria-label={label}
                onClick={() => to && onStep(to.id)}
              >
                <Icon size={22} />
              </button>
            ))}
            <button type="button" className="tool" onClick={() => ref.current!.close()} aria-label={tx("关闭", "Close")}>
              <X size={22} />
            </button>
          </div>
        </div>

        <dl className="facts mt-6">
          {facts.map(([label, value, note]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                {value}
                {note && <small>{note}</small>}
              </dd>
            </div>
          ))}
        </dl>

        <div className="flame mt-8">
          <div className="cell whole">
            {viewLabel("overall")}
            <b>{model.score.toFixed(1)}</b>
          </div>
          <div className="flame-areas" style={{ gridTemplateColumns: weightColumns(snapshot) }}>
            {categoryIds(snapshot).map((c) => {
              const s = model.category_scores[c];
              return (
                <div key={c} style={vars({ "--hue-fill": `var(--${c}-fill)` })}>
                  <div className={`cell ${s === null ? "empty" : ""}`}>
                    {viewLabel(c)} {percent(snapshot.categories[c].weight)}
                    <b>{s === null ? tx("没考过", "Not tested") : s.toFixed(1)}</b>
                  </div>
                  {bars
                    .filter((b) => b.set.category === c)
                    .map((b) => (
                      <a
                        key={b.set.id}
                        className="cell leaf"
                        style={vars({ "--h": b.height })}
                        href={b.runs[0].benchmark.url}
                        target="_blank"
                        rel="noreferrer"
                        title={b.set.name}
                      >
                        <span>
                          <TestName name={b.set.short} />
                        </span>
                        <b>{barLabel(b)}</b>
                      </a>
                    ))}
                </div>
              );
            })}
          </div>
        </div>

        {model.rank === null && (
          <div className="mt-5 max-w-[56ch]">
            <PartialReason model={model} snapshot={snapshot} />
          </div>
        )}

        <button
          type="button"
          className="toggle mt-8 flex items-center gap-2"
          aria-pressed={inTray}
          disabled={!inTray && picked.length >= MAX_COMPARE}
          onClick={() => onPick(model.id)}
        >
          {inTray ? <Check size={16} aria-hidden="true" /> : <Plus size={16} aria-hidden="true" />}
          {inTray ? tx("已加入对比", "Added") : tx("加入对比", "Compare")}
        </button>

        <details className="more mt-8">
          <summary>{tx(`全部 ${model.ledger.length} 条成绩和来源`, `All ${model.ledger.length} results and sources`)}</summary>
          <div className="mt-4 overflow-x-auto">
            <table className="list">
              <tbody>
                {model.ledger.map((r, i) => (
                  <tr key={i} className={r.counted ? undefined : "text-ink-3"}>
                    <td>{snapshot.benchmarks[r.benchmark].name}</td>
                    <td className="font-bold whitespace-nowrap">{r.display}</td>
                    <td>
                      <a className="link" href={r.url} target="_blank" rel="noreferrer">
                        {r.source}
                      </a>
                      <span className="block text-[13px] text-ink-3">
                        {[r.harness, r.effort, formatCost(r, lang), r.date, r.claim && tx("自家测的，不算", "own lab, not counted")]
                          .filter(Boolean)
                          .join(tx("，", ", "))}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </dialog>
  );
}
