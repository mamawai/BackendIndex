"use client";

import {
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent,
  type Ref,
} from "react";
import { categoryIds, rowsFor, type Row } from "@/lib/board";
import { useLang } from "@/lib/i18n";
import { City } from "@/lib/skyline";
import type { BoardView, Snapshot } from "@/lib/types";
import { LabLogo } from "./LabLogo";

const vars = (v: Record<string, string | number>) => v as CSSProperties;
const COUNT_MS = 1400;

export interface SkylineHandle {
  point: (id: string | null) => void;
}

/** 首屏：夜里的一座城，每栋楼是一个模型，越高越强，冠军在正中间 */
export function Skyline({
  ref,
  snapshot,
  view,
  rows,
  tests,
  onOpen,
}: {
  ref: Ref<SkylineHandle>;
  snapshot: Snapshot;
  view: BoardView;
  rows: Row[];
  tests: number;
  onOpen: (id: string, list?: string[]) => void;
}) {
  const { tx } = useLang();
  const hero = useRef<HTMLElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const city = useRef<City>(null);
  const [grown, setGrown] = useState(0);
  const [tip, setTip] = useState<{ row: Row; x: number; up: number } | null>(null);

  const ranked = useMemo(() => rows.filter((r) => r.rank !== null), [rows]);
  // 每张榜都画一样多的楼，切换时谁也不用挪地方
  const most = useMemo(() => {
    const sizes = (["overall", ...categoryIds(snapshot)] as BoardView[]).map(
      (v) => rowsFor(snapshot.models, v).filter((r) => r.rank !== null).length
    );
    return Math.min(...sizes);
  }, [snapshot]);
  const top = ranked.slice(0, 3);
  const open = (id: string) => onOpen(id, ranked.map((r) => r.model.id));

  useEffect(() => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    city.current = new City(canvas.current!, hero.current!, still);
    const start = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const t = still ? 1 : Math.min(Math.max(now - start, 0) / COUNT_MS, 1);
      setGrown(1 - (1 - t) ** 3);
      if (t < 1) frame = requestAnimationFrame(step);
    });
    return () => {
      cancelAnimationFrame(frame);
      city.current!.destroy();
    };
  }, []);

  useEffect(() => {
    const cats = categoryIds(snapshot);
    setTip(null);
    city.current!.show(
      ranked.slice(0, most).map(({ model: m, score }) => ({
        id: m.id,
        parts: cats.map((c) =>
          view === "overall" ? snapshot.categories[c].weight * m.category_scores[c]! : c === view ? score : 0
        ),
      }))
    );
  }, [snapshot, view, ranked, most]);

  /** 点亮一个模型的楼。前三名自己有牌子，两边的才弹名字 */
  const point = (id: string | null) => {
    const roof = city.current!.light(id);
    const row = ranked.find((r) => r.model.id === id);
    setTip(roof && row && !top.includes(row) ? { row, ...roof } : null);
  };
  useImperativeHandle(ref, () => ({ point }));

  const follow = (e: PointerEvent) => {
    const box = hero.current!.getBoundingClientRect();
    point(city.current!.at(e.clientX - box.left, e.clientY - box.top));
  };

  const title = {
    overall: tx("写后端，哪个 AI 最强？", "Which AI is best at backend work?"),
    code: tx("写代码，哪个 AI 最强？", "Which AI writes the best code?"),
    systems: tx("数据与系统，哪个 AI 最强？", "Which AI is best with data & systems?"),
    security: tx("安全，哪个 AI 最强？", "Which AI is best at security?"),
  }[view];

  return (
    <section
      ref={hero}
      className="hero night"
      onPointerMove={follow}
      onPointerLeave={() => point(null)}
      onClick={() => tip && open(tip.row.model.id)}
      style={{ cursor: tip ? "pointer" : undefined }}
    >
      <canvas ref={canvas} aria-hidden="true" />
      <h1 className="h-page">{title}</h1>
      <p className="lede">
        {tx(`${rows.length} 个模型，${tests} 项独立测试`, `${rows.length} models, ${tests} independent tests`)}
      </p>

      <ol className="podium">
        {top.map(({ model: m, score }, i) => (
          <li key={i}>
            <button type="button" style={vars({ "--tall": score / top[0].score })} onClick={() => open(m.id)}>
              {/* 换了模型或分数就重新淡入 */}
              <span key={m.id} className="podium-name">
                <LabLogo lab={m.lab} />
                {m.name}
              </span>
              <b key={score}>{(score * grown).toFixed(1)}</b>
            </button>
          </li>
        ))}
      </ol>

      {tip && (
        <div className="hero-tip" style={{ left: `clamp(130px, ${tip.x}px, 100% - 130px)`, bottom: tip.up }}>
          <LabLogo lab={tip.row.model.lab} />
          {tip.row.model.name} <b>{tip.row.score.toFixed(1)}</b>
        </div>
      )}
    </section>
  );
}
