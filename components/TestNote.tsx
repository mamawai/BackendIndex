"use client";

import { Fragment, type ReactElement } from "react";
import { PreviewCard } from "@base-ui/react/preview-card";
import type { TaskSet } from "@/lib/board";
import { useLang } from "@/lib/i18n";
import type { Snapshot } from "@/lib/types";

/** 测试名放在窄格子里时，在驼峰处换行：Frontier / Code */
export function TestName({ name }: { name: string }) {
  return name.split(/(?<=[a-z])(?=[A-Z])/).map((part) => (
    <Fragment key={part}>
      {part}
      <wbr />
    </Fragment>
  ));
}

/** 指着表头上的测试名不动，就告诉你这项测试考什么、谁测的 */
export function TestNote({ set, snapshot, children }: { set: TaskSet; snapshot: Snapshot; children: ReactElement }) {
  const { lang } = useLang();
  const main = snapshot.benchmarks[set.id];
  return (
    <PreviewCard.Root>
      <PreviewCard.Trigger delay={350} render={children} />
      <PreviewCard.Portal>
        <PreviewCard.Positioner className="pop-at" sideOffset={8}>
          <PreviewCard.Popup className="pop note">
            <strong className="name block">{set.name}</strong>
            <p className="mt-1.5 text-ink-2">{main[lang]}</p>
            <a className="link mt-2 inline-block font-semibold" href={main.url} target="_blank" rel="noreferrer">
              {main.runner}
            </a>
          </PreviewCard.Popup>
        </PreviewCard.Positioner>
      </PreviewCard.Portal>
    </PreviewCard.Root>
  );
}
