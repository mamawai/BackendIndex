"use client";

import NumberFlow from "@number-flow/react";
import { RotateCcw } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { DEFAULT_WEIGHTS, WEIGHT_PRESETS } from "@/lib/scoring";
import type { CategoryId } from "@/lib/types";

interface WeightPopoverProps {
  weights: Record<CategoryId, number>;
  onChange: (next: Record<CategoryId, number>) => void;
}

export function WeightPopover({ weights, onChange }: WeightPopoverProps) {
  const { catLabel, tx } = useLang();
  const categories = Object.keys(DEFAULT_WEIGHTS) as CategoryId[];
  const sum = categories.reduce((acc, c) => acc + weights[c], 0) || 1;

  const isPresetActive = (presetWeights: Record<CategoryId, number>) => {
    const pSum = categories.reduce((acc, c) => acc + presetWeights[c], 0) || 1;
    return categories.every((c) => Math.abs(weights[c] / sum - presetWeights[c] / pSum) < 0.005);
  };

  return (
    <div className="blk p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-[13px] font-semibold text-[var(--color-foreground)]">
            {tx("自定义 6 维权重（实时重算排名）", "Custom 6-Dimension Weights (Live Re-ranking)")}
          </h4>
          <p className="text-xs text-[var(--color-muted-foreground)]">
            {tx(
              "默认采用完全客观的六维等权（各 1/6）；你也可以一键切换预设或拖拽滑块按业务偏好实时重排。",
              "Defaults to equal 1/6 weights across all 6 dimensions; switch presets or drag sliders to emphasize your stack."
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {WEIGHT_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              aria-pressed={isPresetActive(preset.weights)}
              onClick={() => onChange({ ...preset.weights })}
              className="chip"
            >
              {tx(preset.zh, preset.en)}
            </button>
          ))}
          <button
            type="button"
            onClick={() => onChange({ ...DEFAULT_WEIGHTS })}
            className="btn sm"
          >
            <RotateCcw className="h-3 w-3" />
            {tx("恢复等权", "Reset")}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-6">
        {categories.map((cat) => {
          const pct = Math.round((weights[cat] / sum) * 100);
          return (
            <div
              key={cat}
              className="rounded-xl bg-[var(--color-raise)] p-3 shadow-[var(--sh-thumb)]"
            >
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="font-medium text-[var(--color-foreground)]">
                  {catLabel(cat)}
                </span>
                <span className="font-mono font-semibold text-[var(--color-primary)] tabular-nums">
                  <NumberFlow value={pct} suffix="%" />
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={60}
                step={5}
                value={weights[cat]}
                onChange={(e) =>
                  onChange({
                    ...weights,
                    [cat]: Number(e.target.value),
                  })
                }
                className="weight-slider w-full"
              />
            </div>
          );
        })}
      </div>
    </div>
  );
}
