"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Slider } from "@base-ui/react/slider";
import { valueFrontier } from "@/lib/board";
import { formatPrice, roundPrice } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import type { ModelEntry } from "@/lib/types";

const PRICE_TICKS = [0.03, 0.1, 0.3, 1, 3, 10, 30, 100];
const PAD = { left: 34, right: 22, top: 26, bottom: 30 };
/** 名字按每个字符多宽估，用来判断会不会挤到一起 */
const CHAR = 7.8;

/** 拖动预算，标题就是答案：这个价位选谁 */
export function ParetoView({ models, onOpen }: { models: ModelEntry[]; onOpen: (id: string) => void }) {
  const { tx } = useLang();
  const [openOnly, setOpenOnly] = useState(false);
  // 预算按价格的对数存，和横轴同一把尺子；null 是不限
  const [budget, setBudget] = useState<number | null>(null);
  const [hover, setHover] = useState<ModelEntry | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1000);

  useEffect(() => {
    const ro = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    ro.observe(box.current!);
    return () => ro.disconnect();
  }, []);

  // 还没考全的不画，免得图上有更高更便宜的点却不推荐
  const ranked = useMemo(() => models.filter((m) => m.price && m.rank !== null), [models]);
  const priced = useMemo(() => ranked.filter((m) => !openOnly || m.open_weights), [ranked, openOnly]);
  const best = useMemo(() => valueFrontier(priced), [priced]);

  const height = Math.max(340, Math.min(480, width * 0.4));
  // 横轴不随筛选变，滑块才不会自己跑
  const [lo, hi] = useMemo(() => {
    const prices = ranked.map((m) => m.price!);
    return [Math.log10(Math.min(...prices) * 0.75), Math.log10(Math.max(...prices) * 1.35)];
  }, [ranked]);
  const top = Math.ceil(Math.max(...ranked.map((m) => m.score)) / 10) * 10;
  const along = (log: number) => PAD.left + ((log - lo) / (hi - lo)) * (width - PAD.left - PAD.right);
  const x = (price: number) => along(Math.log10(price));
  const y = (score: number) => height - PAD.bottom - (score / top) * (height - PAD.top - PAD.bottom);

  // 按显示出来的价格比，不然会出现"最多 $16"却买不起标价 $16 的
  const limit = budget === null ? Infinity : roundPrice(10 ** budget);
  const affordable = (m: ModelEntry) => roundPrice(m.price!) <= limit;
  const now = best.filter(affordable).at(-1);
  const shownBudget = budget === null ? tx("不限", "No limit") : formatPrice(limit);

  // 台阶线：预算到这一档，最高能买到多少分
  const steps = best
    .map((m, i) => (i ? `H${x(m.price!)}V${y(m.score)}` : `M${x(m.price!)} ${height - PAD.bottom}V${y(m.score)}`))
    .join("");

  // 台阶左上方一定是空的，名字都往那边放；左边放不下就放到右下方，挤在一起的只留分高的
  const labels: { m: ModelEntry; x: number; y: number; start: boolean }[] = [];
  for (const m of [now, ...[...best].reverse()]) {
    if (!m || labels.some((l) => l.m === m)) continue;
    const size = m.name.length * CHAR;
    const start = x(m.price!) - size < PAD.left;
    const at = { m, x: x(m.price!) + (start ? 13 : -11), y: y(m.score) + (start ? 20 : -12), start };
    const left = start ? at.x : at.x - size;
    const clash = labels.some((l) => {
      const other = l.start ? l.x : l.x - l.m.name.length * CHAR;
      return Math.abs(l.y - at.y) < 17 && left < other + l.m.name.length * CHAR + 8 && other < left + size + 8;
    });
    if (!clash) labels.push(at);
  }

  return (
    <>
      <section className="sky night">
        {/* 预先留够行数，拖动时模型名长短变化才不会把图顶得上下跳 */}
        <h1 className="h-page shell min-h-[3em] min-[1180px]:min-h-[2em]" aria-live="polite">
          <span className="block">
            {budget === null ? tx("预算不限？", "No limit?") : tx(`最多花 ${shownBudget}？`, `Up to ${shownBudget}?`)}
          </span>
          {now ? (
            <button type="button" className="text-left" onClick={() => onOpen(now.id)}>
              {tx(`选 ${now.name}`, `Pick ${now.name}`)}
            </button>
          ) : (
            tx("暂时没得选", "Nothing yet")
          )}
        </h1>
      </section>

      <div ref={box} className="shell relative mt-6">
        <svg className="scatter block max-w-full" width={width} height={height} role="img" aria-label={tx("价格与得分", "Price against score")}>
          {Array.from({ length: top / 20 + 1 }, (_, i) => i * 20).map((s) => (
            <g key={s}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(s)} y2={y(s)} stroke="var(--line)" />
              <text x={PAD.left - 10} y={y(s) + 4} textAnchor="end">
                {s}
              </text>
            </g>
          ))}
          {PRICE_TICKS.filter((p) => Math.log10(p) >= lo && Math.log10(p) <= hi).map((p) => (
            <text key={p} x={x(p)} y={height - 8} textAnchor="middle">
              ${p}
            </text>
          ))}

          <path d={steps} fill="none" stroke="var(--ink)" strokeWidth={3} strokeLinejoin="round" />

          {/* 超出预算的部分整片盖淡 */}
          {budget !== null && (
            <>
              <rect className="over" x={along(budget)} y={0} width={Math.max(width - along(budget), 0)} height={height - PAD.bottom + 1} />
              <line x1={along(budget)} x2={along(budget)} y1={PAD.top - 14} y2={height - PAD.bottom} stroke="var(--ink)" strokeWidth={1.5} />
            </>
          )}

          {priced.map((m) => (
            <circle
              key={m.id}
              className={best.includes(m) ? "point best" : "point"}
              cx={x(m.price!)}
              cy={y(m.score)}
              r={best.includes(m) ? 7 : 5}
              opacity={!affordable(m) ? 0.14 : hover && hover !== m ? 0.35 : best.includes(m) ? 1 : 0.6}
              onMouseEnter={() => setHover(m)}
              onMouseLeave={() => setHover(null)}
              onClick={() => onOpen(m.id)}
            />
          ))}
          {now && <circle className="now" cx={x(now.price!)} cy={y(now.score)} r={14} />}

          {labels.map((l) => (
            <text
              key={l.m.id}
              className="frontier-name"
              x={l.x}
              y={l.y}
              textAnchor={l.start ? "start" : "end"}
              opacity={!affordable(l.m) ? 0.25 : hover && hover !== l.m ? 0.35 : 1}
            >
              {l.m.name}
            </text>
          ))}
        </svg>
        {hover && (
          <div className="tip" style={{ position: "absolute", left: Math.min(Math.max(x(hover.price!), 100), width - 100), top: y(hover.score) }}>
            <strong className="block">{hover.name}</strong>
            {hover.score.toFixed(1)}, {formatPrice(hover.price)}
          </div>
        )}
        <div style={{ paddingLeft: PAD.left, paddingRight: PAD.right }}>
          <Slider.Root
            min={lo}
            max={hi}
            step={0.01}
            largeStep={0.2}
            value={budget ?? hi}
            onValueChange={(v) => setBudget(v >= hi - 0.005 ? null : (v as number))}
          >
            <Slider.Control className="slider">
              <Slider.Track className="slider-track">
                <Slider.Indicator className="slider-fill" />
                <Slider.Thumb
                  className="slider-thumb"
                  aria-label={tx("预算，每百万 token", "Budget per million tokens")}
                  getAriaValueText={() => shownBudget}
                >
                  <span className="slider-value">{shownBudget}</span>
                </Slider.Thumb>
              </Slider.Track>
            </Slider.Control>
          </Slider.Root>
        </div>
      </div>

      <div className="shell mt-2 flex flex-wrap items-center justify-between gap-3">
        <span className="text-ink-3">{tx("拖动滑块定预算（每百万 token）", "Drag to set a budget per million tokens")}</span>
        <button
          type="button"
          className="toggle"
          aria-pressed={openOnly}
          onClick={() => {
            setHover(null);
            setOpenOnly(!openOnly);
          }}
        >
          {tx("开源", "Open source")}
        </button>
      </div>
    </>
  );
}
