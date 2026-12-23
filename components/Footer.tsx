"use client";

import { formatDay } from "@/lib/format";
import { useLang } from "@/lib/i18n";
import type { Page } from "@/lib/route";
import { silhouette } from "@/lib/skyline";
import type { Snapshot } from "@/lib/types";
import { REPO_URL } from "./Header";

const MORE: { id: Page; zh: string; en: string }[] = [
  { id: "ranking", zh: "看排名", en: "See the ranking" },
  { id: "compare", zh: "放在一起比", en: "Compare models" },
  { id: "value", zh: "按预算挑", en: "Stay in budget" },
  { id: "method", zh: "怎么算的", en: "How it works" },
];

/** 页脚：天亮了，还是首屏那座城 */
export function Footer({ snapshot, page, onGo }: { snapshot: Snapshot; page: Page; onGo: (p: Page) => void }) {
  const { lang, tx } = useLang();
  const { city, lamps } = silhouette(snapshot.models.filter((m) => m.rank !== null).map((m) => m.score));
  const day = formatDay(snapshot.generated_at, lang);
  const year = new Date(snapshot.generated_at).getUTCFullYear();
  const report = new URLSearchParams({
    title: tx("数据有误：", "Mistake: "),
    body: tx("哪个模型、哪项测试：\n哪里不对：\n正确的出处：\n", "Model or test:\nWhat's wrong:\nWhere the right number is:\n"),
  });

  const toTop = () => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: still ? "auto" : "smooth" });
  };

  return (
    <footer className="night">
      <div className="dawn">
        <nav className="shell" aria-label={tx("接着看", "More pages")}>
          {MORE.filter((p) => p.id !== page).map((p) => (
            <button key={p.id} type="button" onClick={() => onGo(p.id)}>
              {p[lang]}
            </button>
          ))}
        </nav>
        <div className="dawn-city">
          <svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true">
            <path d={city} />
            {lamps.map(({ x, y, w, every, since }, i) => (
              <rect
                key={i}
                x={x}
                y={y}
                width={w}
                height={3}
                style={{ animationDuration: `${every}s`, animationDelay: `-${since}s` }}
              />
            ))}
          </svg>
        </div>
      </div>
      <div className="dawn-foot">
        <div className="shell">
          <span>
            {tx(
              `© ${year} Backend.Index，测试成绩归各测试方所有`,
              `© ${year} Backend.Index. Test results belong to the teams that ran them.`
            )}
          </span>
          <span>{tx(`${day}更新`, `Updated ${day}`)}</span>
          <a href={`${REPO_URL}/issues/new?${report}`} target="_blank" rel="noopener noreferrer">
            {tx("报告错误", "Report a mistake")}
          </a>
          <button type="button" onClick={toTop}>
            {tx("回到顶部", "Back to top")}
          </button>
        </div>
      </div>
    </footer>
  );
}
