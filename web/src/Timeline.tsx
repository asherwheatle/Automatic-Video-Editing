import { memo, useRef } from "react";
import { clock, type Passage, type Trim } from "./api";

type Props = {
  duration: number;
  time: number;
  trim: Trim;
  passages: Passage[];
  levels: number[];
  selected: string | null;
  onSeek: (time: number) => void;
  onSelect: (id: string) => void;
  onTrim: (trim: Partial<Trim>) => void;
};

const COLUMNS = 400;

const Wave = memo(({ levels }: { levels: number[] }) => {
  const size = Math.max(1, levels.length / COLUMNS);
  const count = Math.min(COLUMNS, levels.length);
  let path = "";
  for (let n = 0; n < count; n++) {
    const from = Math.floor(n * size);
    const high = Math.max(...levels.slice(from, Math.max(from + 1, Math.floor((n + 1) * size)))) * 46;
    path += `M${n + 0.5} ${50 - high}V${50 + high}`;
  }
  return (
    <svg className="wave" viewBox={`0 0 ${count || 1} 100`} preserveAspectRatio="none" aria-hidden>
      <path d={path} vectorEffect="non-scaling-stroke" />
    </svg>
  );
});

export function Timeline(p: Props) {
  const bar = useRef<HTMLDivElement>(null);
  const at = (time: number) => `${(Math.min(p.duration, Math.max(0, time)) / p.duration) * 100}%`;
  const timeOf = (x: number) => {
    const box = bar.current!.getBoundingClientRect();
    return Math.min(1, Math.max(0, (x - box.left) / box.width)) * p.duration;
  };
  const move = (side: "start" | "end", time: number) => {
    const good = side === "start" ? Math.max(0, Math.min(time, p.trim.end - 2)) : Math.min(p.duration, Math.max(time, p.trim.start + 2));
    const to = Math.round(good * 100) / 100;
    p.onTrim({ [side]: to });
    p.onSeek(to);
  };
  const handle = (side: "start" | "end") => (
    <div
      className={`handle ${side}`}
      style={{ left: at(p.trim[side]) }}
      role="slider"
      tabIndex={0}
      aria-label={side === "start" ? "Start of the video" : "End of the video"}
      aria-valuemin={0}
      aria-valuemax={Math.round(p.duration)}
      aria-valuenow={Math.round(p.trim[side])}
      aria-valuetext={clock(p.trim[side], true)}
      onPointerDown={(e) => {
        e.stopPropagation();
        e.currentTarget.setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && move(side, timeOf(e.clientX))}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        e.nativeEvent.stopImmediatePropagation();
        e.stopPropagation();
        const step = e.shiftKey ? 5 : 0.5;
        move(side, p.trim[side] + (e.key === "ArrowLeft" ? -step : step));
      }}
    />
  );
  return (
    <div className="timeline">
      <div className="track" ref={bar} onClick={(e) => p.onSeek(timeOf(e.clientX))}>
        <Wave levels={p.levels} />
        <div className="cut" style={{ left: 0, width: at(p.trim.start) }} />
        <div className="cut" style={{ left: at(p.trim.end), right: 0 }} />
        {p.passages.map((x) => (
          <button
            key={x.id}
            className={`mark${x.needsReview ? " check" : ""}${x.id === p.selected ? " on" : ""}`}
            style={{ left: at(x.start), width: at(x.end - x.start) }}
            title={`${clock(x.start)}  ${x.ref}`}
            aria-label={`${x.ref} at ${clock(x.start)}`}
            onClick={(e) => {
              e.stopPropagation();
              p.onSelect(x.id);
            }}
          />
        ))}
        <div className="head" style={{ left: at(p.time) }} />
        {handle("start")}
        {handle("end")}
      </div>
      <div className="row between quiet scale">
        <span>0:00</span>
        <span>{clock(p.duration)}</span>
      </div>
    </div>
  );
}
