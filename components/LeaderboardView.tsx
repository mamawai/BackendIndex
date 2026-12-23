"use client";

import { useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { ArrowDown, ArrowUp, Check, Plus, Search } from "lucide-react";
import {
  barLabel,
  barValue,
  categoryIds,
  countedTaskSets,
  rowsFor,
  testBars,
  type Row,
  type TaskSet,
} from "@/lib/board";
import { formatDay, formatPrice, percent } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import { MAX_COMPARE } from "@/lib/route";
import type { BoardView, Snapshot } from "@/lib/types";
import { LabLogo } from "./LabLogo";
import { ChoiceMenu, LabFilter } from "./Menus";
import { PartialTag } from "./PartialScore";
import { Skyline, type SkylineHandle } from "./Skyline";
import { TestName, TestNote } from "./TestNote";

const vars = (v: Record<string, string | number>) => v as CSSProperties;
const FIRST_ROWS = 20;
/** 单个维度的表最多摆这么多项测试，剩下的只写个数，点开详情能看全 */
const TEST_COLUMNS = 8;
const NEW_DAYS = 14;
const DAY = 86_400_000;

interface Order {
  value: string;
  label: string;
  /** 数越大越靠前，没有的排最后 */
  read: (row: Row) => number | null;
}

/** 浏览器支持的话，让每一行滑到自己的新位置 */
function slide(update: () => void) {
  if (!document.startViewTransition) return update();
  // 连着点时，没播完的动画会被下一次打断，不算出错
  document.startViewTransition(() => flushSync(update)).ready.catch(() => {});
}

/** 搜索不计较大小写、空格和连字符：gpt 6.3 也能找到 GPT-6.3 */
function squash(text: string): string {
  return text.toLowerCase().replace(/[\s-]/g, "");
}

export function LeaderboardView({
  snapshot,
  view,
  onView,
  picked,
  onPick,
  onOpen,
}: {
  snapshot: Snapshot;
  view: BoardView;
  onView: (view: BoardView) => void;
  picked: string[];
  onPick: (id: string) => void;
  onOpen: (id: string, list?: string[]) => void;
}) {
  const { lang, viewLabel, tx } = useLang();
  const [query, setQuery] = useState("");
  const [labs, setLabs] = useState<string[]>([]);
  const [wanted, setWanted] = useState("score");
  const [openOnly, setOpenOnly] = useState(false);
  const [showAll, setShowAll] = useState(false);
  // 指到表里哪一行，上面夜景里那个模型的楼就亮起来
  const skyline = useRef<SkylineHandle>(null);

  const cats = categoryIds(snapshot);
  const views: BoardView[] = ["overall", ...cats];
  const areaSets = useMemo(() => countedTaskSets(snapshot).filter((s) => s.category === view), [snapshot, view]);
  const rows = useMemo(() => rowsFor(snapshot.models, view), [snapshot, view]);

  // 总榜能按各维度和价格排，单个维度的表能按里面每一项测试排
  const orders: Order[] = [
    { value: "score", label: tx("得分", "Score"), read: (r) => r.score },
    ...(view === "overall"
      ? [
          ...cats.map((c) => ({ value: c, label: viewLabel(c), read: (r: Row) => r.model.category_scores[c] })),
          { value: "price", label: tx("价格", "Price"), read: (r: Row) => r.model.price && -r.model.price },
        ]
      : areaSets.map((s) => ({
          value: s.id,
          label: s.short,
          read: (r: Row) => {
            const [bar] = testBars(r.model, [s]);
            return bar && barValue(bar);
          },
        }))),
    { value: "newest", label: tx("最新", "Newest"), read: (r) => Date.parse(r.model.released) },
  ];
  // 换了张表，里面没有刚才那一列，就按得分排
  const order = orders.find((o) => o.value === wanted) ?? orders[0];
  const sortBy = (next: string) => slide(() => setWanted(next));
  const q = squash(query);
  const matching = rows
    .filter(
      ({ model: m }) =>
        (!openOnly || m.open_weights) &&
        (!labs.length || labs.includes(m.lab)) &&
        (!q || squash(m.name + m.lab).includes(q))
    )
    .sort((a, b) => (order.read(b) ?? -Infinity) - (order.read(a) ?? -Infinity));
  const shown = showAll || q || labs.length || openOnly ? matching : matching.slice(0, FIRST_ROWS);

  const now = new Date(snapshot.generated_at).getTime();
  const age = (released: string) => (now - new Date(released).getTime()) / DAY;

  // 按没摆出来的某一项排时，把它换到最后一列
  const columns = areaSets.slice(0, TEST_COLUMNS);
  const sortedSet = areaSets.find((s) => s.id === order.value);
  if (sortedSet && !columns.includes(sortedSet)) columns[TEST_COLUMNS - 1] = sortedSet;
  const others = areaSets.filter((s) => !columns.includes(s));

  const renderRow = ({ model: m, rank, score }: Row) => {
    const inTray = picked.includes(m.id);
    const more = testBars(m, others).filter(Boolean).length;
    return (
      <tr
        key={m.id}
        className="row"
        style={{ viewTransitionName: `m-${m.id}` }}
        onPointerEnter={() => skyline.current!.point(m.id)}
        onPointerLeave={() => skyline.current!.point(null)}
        onClick={() => onOpen(m.id, matching.map((r) => r.model.id))}
      >
        <td className="c-rank">{rank ?? "–"}</td>
        <td className="c-name">
          <LabLogo lab={m.lab} />
          <button type="button" className="name text-left">
            {m.name}
          </button>
          <span className="meta">
            {m.lab}
            {order.value === "newest" && `, ${formatDay(m.released, lang)}`}
            {age(m.released) <= NEW_DAYS && <span className="label">{tx("新", "New")}</span>}
            {rank === null && <PartialTag model={m} snapshot={snapshot} />}
          </span>
        </td>
        <td className="c-score">{score.toFixed(1)}</td>
        {view === "overall"
          ? cats.map((c) => {
              const s = m.category_scores[c];
              return (
                <td key={c} className="c-area" style={vars({ "--hue": `var(--${c})`, "--h": (s ?? 0) / 100 })}>
                  {s === null ? <span className="text-ink-3">–</span> : s.toFixed(1)}
                  <i />
                </td>
              );
            })
          : testBars(m, columns).map((b, i) => (
              <td key={columns[i].id} className={columns[i] === sortedSet ? "c-heat on" : "c-heat"}>
                {b ? (
                  <span style={vars({ "--hue-fill": `var(--${view}-fill)`, "--h": b.height })}>{barLabel(b)}</span>
                ) : (
                  <span className="none">–</span>
                )}
              </td>
            ))}
        {others.length > 0 && (
          <td className="c-heat">
            <span className="none">{more ? `+${more}` : "–"}</span>
          </td>
        )}
        {view === "overall" && <td className="c-price">{formatPrice(m.price)}</td>}
        <td className="c-pick">
          <button
            type="button"
            className="pick"
            aria-pressed={inTray}
            aria-label={tx(`把 ${m.name} 加入对比`, `Add ${m.name} to comparison`)}
            title={tx("加入对比", "Compare")}
            disabled={!inTray && picked.length >= MAX_COMPARE}
            onClick={(e) => {
              e.stopPropagation();
              onPick(m.id);
            }}
          >
            {inTray ? <Check size={16} strokeWidth={3} /> : <Plus size={16} />}
          </button>
        </td>
      </tr>
    );
  };

  /** 点表头就按这一列排，好的在前；价格是便宜的在前 */
  const sortHead = (value: string, label: ReactNode, className?: string, set?: TaskSet) => {
    const Arrow = value === "price" ? ArrowUp : ArrowDown;
    const button = (
      <button type="button" className="sort" onClick={() => sortBy(value)}>
        {label}
        <Arrow size={14} strokeWidth={2.5} aria-hidden="true" />
      </button>
    );
    return (
      <th
        key={value}
        className={className}
        aria-sort={order.value !== value ? undefined : value === "price" ? "ascending" : "descending"}
      >
        {set ? (
          <TestNote set={set} snapshot={snapshot}>
            {button}
          </TestNote>
        ) : (
          button
        )}
      </th>
    );
  };

  return (
    <>
      <Skyline
        ref={skyline}
        snapshot={snapshot}
        view={view}
        rows={rows}
        tests={view === "overall" ? snapshot.summary.tests : areaSets.length}
        onOpen={onOpen}
      />

      <section className="shell pt-6 sm:pt-8">
        <div className="bar">
          <div className="tabs" role="group" aria-label={tx("按维度看排名", "Ranking by area")}>
            {views.map((v) => (
              <button
                key={v}
                type="button"
                aria-pressed={view === v}
                style={vars(
                  v === "overall"
                    ? { "--fill": "var(--ink)", "--on-fill": "var(--paper)" }
                    : { "--fill": `var(--${v}-fill)`, "--on-fill": "#0c1338" }
                )}
                onClick={() => slide(() => onView(v))}
              >
                {viewLabel(v)}
              </button>
            ))}
          </div>
          <div className="tools-row">
            <label className="field">
              <Search size={16} aria-hidden="true" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={tx("搜索", "Search")}
                aria-label={tx("找模型或厂商", "Find a model or lab")}
              />
            </label>
            <LabFilter models={rows.map((r) => r.model)} value={labs} onChange={setLabs} />
            <ChoiceMenu label={tx("排序", "Sort")} options={orders} value={order.value} onChange={sortBy} />
            <button type="button" className="toggle" aria-pressed={openOnly} onClick={() => setOpenOnly(!openOnly)}>
              {tx("开源", "Open source")}
            </button>
          </div>
        </div>

        {matching.length === 0 ? (
          <p className="border-t border-line py-14 text-center text-ink-2">{tx("没有找到", "Nothing found")}</p>
        ) : (
          <table className="board">
            <thead>
              <tr>
                <th />
                <th />
                {sortHead("score", tx("得分", "Score"))}
                {view === "overall"
                  ? cats.map((c) =>
                      sortHead(
                        c,
                        <span>
                          {viewLabel(c)} <b>{percent(snapshot.categories[c].weight)}</b>
                        </span>,
                        "c-area"
                      )
                    )
                  : columns.map((s) =>
                      sortHead(
                        s.id,
                        <span>
                          <TestName name={s.short} />
                        </span>,
                        "c-heat",
                        s
                      )
                    )}
                {others.length > 0 && <th className="c-heat">{tx("其他", "More")}</th>}
                {view === "overall" && sortHead("price", tx("价格 / 1M", "Price / 1M"), "c-price")}
                <th />
              </tr>
            </thead>
            <tbody>{shown.map(renderRow)}</tbody>
          </table>
        )}
        {shown.length < matching.length && (
          <button type="button" className="button mx-auto mt-6 block" onClick={() => setShowAll(true)}>
            {tx(`看全部 ${matching.length} 个`, `Show all ${matching.length}`)}
          </button>
        )}
      </section>
    </>
  );
}
