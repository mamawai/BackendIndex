"use client";

import { PreviewCard } from "@base-ui/react/preview-card";
import { categoryIds } from "@/lib/board";
import { useLang } from "@/lib/i18n";
import type { ModelEntry, Snapshot } from "@/lib/types";

/** 有一科没考过时，得分是怎么来的：一句话，加一个照着就能算的式子 */
export function PartialReason({ model, snapshot }: { model: ModelEntry; snapshot: Snapshot }) {
  const { tx, viewLabel } = useLang();
  const cats = categoryIds(snapshot);
  const share = (c: (typeof cats)[number]) => Math.round(snapshot.categories[c].weight * 100);
  const missing = cats.find((c) => model.category_scores[c] === null)!;
  const [a, b] = cats.filter((c) => c !== missing);
  return (
    <>
      <p className="text-ink-2">
        {tx(
          `${viewLabel(missing)}还没考过，所以得分只算${viewLabel(a)}和${viewLabel(b)}，仍按 ${share(a)} 比 ${share(b)} 加权。`,
          `${viewLabel(missing)} hasn't been tested yet, so the score is the average of ${viewLabel(a)} and ${viewLabel(b)}, still weighted ${share(a)} to ${share(b)}.`
        )}
      </p>
      <p className="mt-2 font-bold">
        ({model.category_scores[a]!.toFixed(1)} × {share(a)} + {model.category_scores[b]!.toFixed(1)} × {share(b)}) ÷{" "}
        {share(a) + share(b)} = {model.score.toFixed(1)}
      </p>
      <p className="mt-2 text-ink-2">{tx("三科都考过，才有名次。", "It gets a rank once all three are tested.")}</p>
    </>
  );
}

/** "没考全"的小标签，指着它就告诉你分数怎么算的 */
export function PartialTag({ model, snapshot }: { model: ModelEntry; snapshot: Snapshot }) {
  const { tx } = useLang();
  return (
    <PreviewCard.Root>
      <PreviewCard.Trigger delay={200} render={<span className="tag cursor-help" />}>
        {tx("没考全", "Not fully tested")}
      </PreviewCard.Trigger>
      <PreviewCard.Portal>
        <PreviewCard.Positioner className="pop-at" sideOffset={8}>
          {/* 浮窗算在这一行里面，点它不该打开详情 */}
          <PreviewCard.Popup className="pop note" onClick={(e) => e.stopPropagation()}>
            <PartialReason model={model} snapshot={snapshot} />
          </PreviewCard.Popup>
        </PreviewCard.Positioner>
      </PreviewCard.Portal>
    </PreviewCard.Root>
  );
}
