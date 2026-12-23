"use client";

import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { ChevronDown, Plus, X } from "lucide-react";
import { barLabel, categoryIds, countedTaskSets, testBars, valueFrontier } from "@/lib/board";
import { formatContext, formatDay, formatPrice } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import { MAX_COMPARE } from "@/lib/route";
import type { ModelEntry, Snapshot } from "@/lib/types";
import { ModelPicker } from "./Menus";
import { PartialTag } from "./PartialScore";

const vars = (v: Record<string, string | number>) => v as CSSProperties;

/** 每家厂商各取得分最高的一个 */
function bestPerLab(models: ModelEntry[]): ModelEntry[] {
  const seen = new Set<string>();
  return models.filter((m) => !seen.has(m.lab) && seen.add(m.lab));
}

export function CompareView({
  snapshot,
  ids,
  onChange,
}: {
  snapshot: Snapshot;
  ids: string[];
  onChange: (ids: string[]) => void;
}) {
  const { lang, viewLabel, tx } = useLang();
  const [showTests, setShowTests] = useState(false);
  const sets = useMemo(() => countedTaskSets(snapshot), [snapshot]);
  const cats = categoryIds(snapshot);
  const picked = ids.map((id) => snapshot.models.find((m) => m.id === id)!);
  const bars = picked.map((m) => testBars(m, sets));
  const presets: [string, ModelEntry[]][] = [
    [tx("前四名", "Top four"), snapshot.models],
    [tx("各家最强", "Best of each lab"), bestPerLab(snapshot.models)],
    [tx("开源最强", "Best open source"), snapshot.models.filter((m) => m.open_weights)],
    [tx("最划算", "Best value"), [...valueFrontier(snapshot.models)].reverse()],
  ];

  const [first, second] = [...picked].sort((a, b) => b.score - a.score);
  const verdict = !second
    ? tx("放在一起比", "Side by side")
    : first.rank === null
      ? tx(`${first.name} 得分最高，但还没考全`, `${first.name} scores highest, but isn't fully tested`)
      : tx(`${first.name} 得分最高`, `${first.name} scores highest`);

  /** 一行里谁最好就把谁加重 */
  const line = (key: string, label: ReactNode, hue: string, cells: ({ at: number; text: string } | null)[]) => {
    const best = Math.max(...cells.map((c) => c?.at ?? -1));
    return (
      <tr key={key} style={vars({ "--hue": hue })}>
        <td>{label}</td>
        {cells.map((c, i) => (
          <td key={i}>
            {c ? (
              <>
                <span className={c.at === best && picked.length > 1 ? "text-[17px] font-extrabold" : "text-ink-2"}>
                  {c.text}
                </span>
                <span className="cell-bar">
                  <i style={vars({ "--h": c.at, opacity: c.at === best ? 1 : 0.4 })} />
                </span>
              </>
            ) : (
              <span className="text-ink-3">–</span>
            )}
          </td>
        ))}
      </tr>
    );
  };

  const add = (
    <ModelPicker
      snapshot={snapshot}
      value={null}
      taken={ids}
      label={tx("再加一个模型", "Add a model")}
      onPick={(id) => onChange([...ids, id])}
      trigger={
        <button type="button" className="picker add">
          <Plus size={17} aria-hidden="true" />
          {tx("加一个", "Add")}
        </button>
      }
    />
  );

  return (
    <>
      <section className="sky night">
        <div className="shell">
          <h1 className="h-page">{verdict}</h1>
          <div className="mt-6 flex flex-wrap gap-2">
            {presets.map(([label, models]) => (
              <button
                key={label}
                type="button"
                className="toggle"
                onClick={() => onChange(models.slice(0, MAX_COMPARE).map((m) => m.id))}
              >
                {label}
              </button>
            ))}
          </div>
          {picked.length < MAX_COMPARE && <div className="mt-5 md:hidden">{add}</div>}
        </div>
      </section>

      <div className="shell overflow-x-auto pt-9">
        <table className="list versus table-fixed" style={vars({ "--models": picked.length })}>
          <colgroup>
            <col className="w-[23%] md:w-[21%]" />
          </colgroup>
          <thead>
            <tr>
              <th />
              {/* 按位置编号：换掉一个模型时格子还是原来那个，键盘焦点不会丢 */}
              {picked.map((m, i) => (
                <th key={i} className="pb-5 align-top">
                  <div className="slot">
                    <ModelPicker
                      snapshot={snapshot}
                      value={m.id}
                      taken={ids}
                      label={tx(`第 ${i + 1} 个模型：${m.name}`, `Model ${i + 1}: ${m.name}`)}
                      onPick={(id) => onChange(ids.map((x, k) => (k === i ? id : x)))}
                    />
                    {picked.length > 1 && (
                      <button
                        type="button"
                        className="tool"
                        aria-label={tx(`移除 ${m.name}`, `Remove ${m.name}`)}
                        onClick={() => onChange(ids.filter((id) => id !== m.id))}
                      >
                        <X size={16} />
                      </button>
                    )}
                  </div>
                </th>
              ))}
              {picked.length < MAX_COMPARE && <th className="hidden w-[124px] align-top md:table-cell">{add}</th>}
            </tr>
          </thead>

          <tbody>
            {line(
              "overall",
              <strong>{tx("总分", "Overall")}</strong>,
              "var(--ink)",
              picked.map((m) => ({ at: m.score / 100, text: m.score.toFixed(1) }))
            )}
            {cats.map((c) =>
              line(
                c,
                <strong>
                  <span className="swatch" />
                  {viewLabel(c)}
                </strong>,
                `var(--${c})`,
                picked.map((m) => {
                  const s = m.category_scores[c];
                  return s === null ? null : { at: s / 100, text: s.toFixed(1) };
                })
              )
            )}
            {(
              [
                [
                  tx("名次", "Rank"),
                  (m) =>
                    m.rank ?? (
                      <span className="-ml-2">
                        <PartialTag model={m} snapshot={snapshot} />
                      </span>
                    ),
                ],
                [tx("价格", "Price"), (m) => formatPrice(m.price)],
                [tx("上下文", "Context"), (m) => formatContext(m.context)],
                [tx("开源", "Open source"), (m) => (m.open_weights ? tx("是", "Yes") : tx("否", "No"))],
                [tx("发布", "Released"), (m) => formatDay(m.released, lang, true)],
              ] as [string, (m: ModelEntry) => ReactNode][]
            ).map(([label, value]) => (
              <tr key={label}>
                <td className="font-bold">{label}</td>
                {picked.map((m) => (
                  <td key={m.id}>{value(m)}</td>
                ))}
              </tr>
            ))}
          </tbody>

          <tbody>
            <tr>
              <td colSpan={picked.length + 1} className="py-5">
                <button
                  type="button"
                  className="toggle menu"
                  aria-expanded={showTests}
                  data-popup-open={showTests || undefined}
                  onClick={() => setShowTests(!showTests)}
                >
                  {tx("每项测试", "Every test")}
                  <ChevronDown size={16} aria-hidden="true" />
                </button>
              </td>
            </tr>
            {showTests &&
              sets.map((s, k) =>
                bars.some((b) => b[k])
                  ? line(
                      s.id,
                      <>
                        <span className="swatch" />
                        {s.name}
                      </>,
                      `var(--${s.category})`,
                      bars.map((b) => b[k] && { at: b[k].height, text: barLabel(b[k]) })
                    )
                  : null
              )}
          </tbody>
        </table>
      </div>
    </>
  );
}
