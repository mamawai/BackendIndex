"use client";

import type { ReactElement, ReactNode } from "react";
import { Select } from "@base-ui/react/select";
import { Check, ChevronDown, Search } from "lucide-react";
import { useLang } from "@/lib/i18n";
import type { ModelEntry, Snapshot } from "@/lib/types";
import { LabLogo } from "./LabLogo";

/** 下拉面板的外壳，三种菜单共用 */
function Panel({ wide, children }: { wide?: boolean; children: ReactNode }) {
  return (
    <Select.Portal>
      <Select.Positioner className="pop-at" sideOffset={6} align="start" alignItemWithTrigger={false}>
        <Select.Popup className={wide ? "pop wide" : "pop"}>{children}</Select.Popup>
      </Select.Positioner>
    </Select.Portal>
  );
}

function SearchBox({ placeholder }: { placeholder: string }) {
  return (
    <div className="pop-search">
      <Search size={16} aria-hidden="true" />
      <Select.Input placeholder={placeholder} aria-label={placeholder} />
    </div>
  );
}

/** 挑一个模型：能搜名字和厂商，每一行带名次和分数 */
export function ModelPicker({
  snapshot,
  value,
  taken,
  onPick,
  label,
  trigger,
}: {
  snapshot: Snapshot;
  value: string | null;
  taken: string[];
  onPick: (id: string) => void;
  label: string;
  /** 不传就是带模型名的下拉框，传了就用它当按钮 */
  trigger?: ReactElement;
}) {
  const { tx } = useLang();
  const current = snapshot.models.find((m) => m.id === value);
  return (
    <Select.FilterProvider autoHighlight>
      <Select.Root value={value} onValueChange={(id) => id && onPick(id)} modal={false}>
        <Select.Trigger
          className={trigger ? undefined : "picker"}
          render={trigger}
          aria-label={label}
          onKeyDown={(e) => {
            // 菜单没打开时敲字母会直接选中一个，"加一个"按钮上不该这样
            if (trigger && e.key.length === 1 && e.key !== " ") e.preventBaseUIHandler();
          }}
        >
          {trigger ? undefined : (
            <>
              <LabLogo lab={current!.lab} />
              <span className="picker-name">{current!.name}</span>
              <ChevronDown size={17} aria-hidden="true" />
            </>
          )}
        </Select.Trigger>
        <Panel wide>
          <SearchBox placeholder={tx("搜模型或厂商", "Search models or labs")} />
          <Select.Empty className="pop-empty">{tx("没有这个模型", "No such model")}</Select.Empty>
          <Select.List className="pop-list">
            {snapshot.models.map((m) => (
              <Select.Item
                key={m.id}
                value={m.id}
                label={`${m.name} ${m.lab}`}
                disabled={m.id !== value && taken.includes(m.id)}
                className="opt model"
              >
                <span className="opt-rank">{m.rank ?? "–"}</span>
                <LabLogo lab={m.lab} />
                <span className="min-w-0">
                  <span className="opt-name">{m.name}</span>
                  <span className="opt-sub">{m.lab}</span>
                </span>
                <span className="opt-score">{m.score.toFixed(1)}</span>
              </Select.Item>
            ))}
          </Select.List>
        </Panel>
      </Select.Root>
    </Select.FilterProvider>
  );
}

/** 按厂商筛选，可以多选 */
export function LabFilter({
  models,
  value,
  onChange,
}: {
  models: ModelEntry[];
  value: string[];
  onChange: (labs: string[]) => void;
}) {
  const { tx } = useLang();
  const count = new Map<string, number>();
  for (const m of models) count.set(m.lab, (count.get(m.lab) ?? 0) + 1);
  return (
    <Select.FilterProvider autoHighlight>
      <Select.Root multiple value={value} onValueChange={onChange} modal={false}>
        <Select.Trigger
          className="toggle menu"
          data-active={value.length > 0 || undefined}
          aria-label={tx("按厂商筛选", "Filter by lab")}
        >
          {value.length === 0 ? tx("全部厂商", "All labs") : value.length === 1 ? value[0] : `${value[0]} +${value.length - 1}`}
          <ChevronDown size={16} aria-hidden="true" />
        </Select.Trigger>
        <Panel>
          <SearchBox placeholder={tx("搜厂商", "Search labs")} />
          <Select.Empty className="pop-empty">{tx("没有这家厂商", "No such lab")}</Select.Empty>
          <Select.List className="pop-list">
            {[...count].map(([lab, n]) => (
              <Select.Item key={lab} value={lab} label={lab} className="opt lab">
                <span className="tick">
                  <Select.ItemIndicator>
                    <Check size={13} strokeWidth={3} />
                  </Select.ItemIndicator>
                </span>
                <LabLogo lab={lab} />
                <span className="opt-name">{lab}</span>
                <span className="opt-sub">{n}</span>
              </Select.Item>
            ))}
          </Select.List>
          {value.length > 0 && (
            <button type="button" className="pop-foot" onClick={() => onChange([])}>
              {tx("清掉筛选，看全部", "Clear and show all")}
            </button>
          )}
        </Panel>
      </Select.Root>
    </Select.FilterProvider>
  );
}

/** 普通单选菜单 */
export function ChoiceMenu<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <Select.Root value={value} onValueChange={(v) => v && onChange(v)} modal={false}>
      <Select.Trigger className="toggle menu" aria-label={label}>
        <span className="text-ink-3">{label}</span>
        {options.find((o) => o.value === value)!.label}
        <ChevronDown size={16} aria-hidden="true" />
      </Select.Trigger>
      <Panel>
        <Select.List className="pop-list">
          {options.map((o) => (
            <Select.Item key={o.value} value={o.value} className="opt">
              <span className="tick bare">
                <Select.ItemIndicator>
                  <Check size={15} strokeWidth={3} />
                </Select.ItemIndicator>
              </span>
              <span className="opt-name">{o.label}</span>
            </Select.Item>
          ))}
        </Select.List>
      </Panel>
    </Select.Root>
  );
}
