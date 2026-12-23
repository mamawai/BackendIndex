"use client";

import { X } from "lucide-react";
import { useLang } from "@/lib/i18n";
import type { ModelEntry } from "@/lib/types";

/** 在榜单里勾了模型以后，页面底部冒出来的那一条 */
export function CompareTray({
  models,
  onRemove,
  onCompare,
}: {
  models: ModelEntry[];
  onRemove: (id: string) => void;
  onCompare: () => void;
}) {
  const { tx } = useLang();
  return (
    <div className="tray" role="region" aria-label={tx("要对比的模型", "Models to compare")}>
      <div className="tray-chips">
        {models.map((m) => (
          <button key={m.id} type="button" onClick={() => onRemove(m.id)} aria-label={tx(`移除 ${m.name}`, `Remove ${m.name}`)}>
            {m.name}
            <X size={14} aria-hidden="true" />
          </button>
        ))}
      </div>
      <button type="button" className="tray-go" disabled={models.length < 2} onClick={onCompare}>
        {models.length < 2 ? tx("再选一个", "Pick one more") : tx("对比", "Compare")}
      </button>
    </div>
  );
}
