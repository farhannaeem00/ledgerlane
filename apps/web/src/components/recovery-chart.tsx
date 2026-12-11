"use client";

import { useState } from "react";
import {
  formatMoney,
  formatMoneyCompact,
  formatShortDate,
} from "@/lib/format";
import type { DailyRecovery } from "@/lib/types";

const WIDTH = 660;
const HEIGHT = 220;
const LEFT = 52;
const RIGHT = 12;
const TOP = 16;
const BOTTOM = 28;

/** Round the top of the chart up to 1, 2 or 5 times a power of ten. */
function niceMax(value: number): number {
  if (value <= 0) return 10_000;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 5, 10]) {
    if (value <= step * magnitude) return step * magnitude;
  }
  return 10 * magnitude;
}

export function RecoveryChart({
  data,
  currency,
}: {
  data: DailyRecovery[];
  currency: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  if (data.length === 0) return null;

  const plotWidth = WIDTH - LEFT - RIGHT;
  const plotHeight = HEIGHT - TOP - BOTTOM;
  const baseline = TOP + plotHeight;
  const max = niceMax(Math.max(...data.map((item) => item.amount_cents)));
  const total = data.reduce((sum, item) => sum + item.amount_cents, 0);
  const slot = plotWidth / data.length;
  const barWidth = Math.max(2, slot * 0.65);
  const labelIndexes = [0, Math.floor((data.length - 1) / 2), data.length - 1];

  const hovered = hover === null ? null : data[hover];
  const tipWidth = 124;
  const tipHeight = 40;
  const hoverCenter = hover === null ? 0 : LEFT + hover * slot + slot / 2;
  const tipX =
    hoverCenter + 10 + tipWidth > WIDTH
      ? hoverCenter - 10 - tipWidth
      : hoverCenter + 10;

  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className="h-auto w-full"
      role="img"
      aria-label={`Cash recovered per day over the last ${data.length} days, ${formatMoney(total, currency)} in total`}
      onMouseLeave={() => setHover(null)}
    >
      {[0, 0.5, 1].map((tick) => {
        const y = baseline - tick * plotHeight;
        return (
          <g key={tick}>
            <line x1={LEFT} x2={WIDTH - RIGHT} y1={y} y2={y} stroke="#efeff2" />
            <text
              x={LEFT - 8}
              y={y + 4}
              textAnchor="end"
              fontSize="11"
              fill="#62626b"
            >
              {formatMoneyCompact(max * tick, currency)}
            </text>
          </g>
        );
      })}

      {data.map((item, index) => {
        const height = (item.amount_cents / max) * plotHeight;
        return (
          <rect
            key={item.day}
            x={LEFT + index * slot + (slot - barWidth) / 2}
            y={baseline - height}
            width={barWidth}
            height={height}
            rx="2"
            fill="#2a5bd7"
            opacity={hover === null || hover === index ? 1 : 0.45}
          />
        );
      })}

      {labelIndexes.map((index, position) => (
        <text
          key={index}
          x={LEFT + index * slot + slot / 2}
          y={HEIGHT - 8}
          fontSize="11"
          fill="#62626b"
          textAnchor={position === 0 ? "start" : position === 2 ? "end" : "middle"}
        >
          {formatShortDate(data[index].day)}
        </text>
      ))}

      {data.map((item, index) => (
        <rect
          key={`hit-${item.day}`}
          x={LEFT + index * slot}
          y={TOP}
          width={slot}
          height={plotHeight}
          fill="transparent"
          onMouseEnter={() => setHover(index)}
        />
      ))}

      {hovered && (
        <g pointerEvents="none">
          <rect
            x={tipX}
            y={TOP}
            width={tipWidth}
            height={tipHeight}
            rx="6"
            fill="#ffffff"
            stroke="#e1e1e6"
          />
          <text x={tipX + 12} y={TOP + 17} fontSize="11" fill="#62626b">
            {formatShortDate(hovered.day)}
          </text>
          <text
            x={tipX + 12}
            y={TOP + 32}
            fontSize="12"
            fontWeight="600"
            fill="#17171c"
          >
            {formatMoney(hovered.amount_cents, currency)} recovered
          </text>
        </g>
      )}
    </svg>
  );
}