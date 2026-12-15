"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/lib/cn";
import { currentSpeechLevel } from "@/lib/speech";

export type WaveState = "idle" | "listening" | "thinking" | "speaking";

type Line = { color: string; width: number; speed: number; freq: number; phase: number; amp: number; alpha: number };

/** Peach, mint and light lines (design/zamor-handoff app-ask `.wave`). */
const LINES: readonly Line[] = [
  { color: "255,155,106", width: 2.2, speed: 1.0, freq: 1.6, phase: 0, amp: 1.0, alpha: 0.95 },
  { color: "142,230,184", width: 1.8, speed: 1.35, freq: 2.1, phase: 1.7, amp: 0.8, alpha: 0.85 },
  { color: "245,245,242", width: 1.4, speed: 0.8, freq: 2.7, phase: 3.1, amp: 0.6, alpha: 0.75 },
  { color: "255,155,106", width: 1, speed: 1.7, freq: 3.4, phase: 4.4, amp: 0.45, alpha: 0.4 },
];
const TARGETS: Readonly<Record<WaveState, { amp: number; speed: number; freq: number }>> = {
  idle: { amp: 0.16, speed: 0.55, freq: 1 },
  listening: { amp: 0.1, speed: 1.2, freq: 1.15 },
  thinking: { amp: 0.2, speed: 2.6, freq: 1.6 },
  speaking: { amp: 0.26, speed: 1.6, freq: 1.2 },
};

/**
 * Zamor's presence in Ask Zamor (ported from the VITAL app's `AssistantWave`): layered, glowing
 * waveforms that breathe when idle, ripple while an answer is being worked out and pulse when it
 * arrives. Canvas-drawn and decorative (`aria-hidden`; the screen's status text says what is
 * happening). Under `prefers-reduced-motion` it draws one still frame per state.
 */
export function AssistantWave({
  state = "idle",
  height = 140,
  live = false,
  className,
}: {
  state?: WaveState;
  height?: number;
  /** Follow the voice: the wave swells with the current speech level (`currentSpeechLevel`). */
  live?: boolean;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef<WaveState>(state);
  const liveRef = useRef(live);
  const redrawRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    stateRef.current = state;
    liveRef.current = live;
    redrawRef.current?.();
  }, [state, live]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext?.("2d") ?? null;
    if (!canvas || !context) return;
    const reduced = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const current = { ...TARGETS[stateRef.current] };
    let width = 0;
    let heightPx = 0;
    let ratio = 1;
    let time = 0;
    let level = 0;
    let last = performance.now();
    let frameId = 0;

    const size = () => {
      ratio = Math.min(2, window.devicePixelRatio || 1);
      width = canvas.clientWidth;
      heightPx = canvas.clientHeight;
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(heightPx * ratio));
    };

    const draw = () => {
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, heightPx);
      const middle = heightPx / 2;
      const pulse = stateRef.current === "speaking" ? 0.5 + 0.5 * Math.sin(time * 6) : 0;
      const amplitude = heightPx * (current.amp + level * 0.42 + pulse * 0.07);
      context.globalCompositeOperation = "lighter";
      for (const line of LINES) {
        context.beginPath();
        for (let i = 0; i <= 120; i += 1) {
          const u = i / 120;
          // Fades to a flat line at both ends.
          const envelope = Math.pow(Math.sin(Math.PI * u), 2.2);
          const y = middle + amplitude * line.amp * envelope * Math.sin(u * Math.PI * 2 * line.freq * current.freq + line.phase + time * line.speed * current.speed * 2);
          if (i === 0) context.moveTo(u * width, y);
          else context.lineTo(u * width, y);
        }
        context.strokeStyle = `rgba(${line.color},${String(line.alpha)})`;
        context.lineWidth = line.width;
        context.shadowColor = `rgba(${line.color},0.9)`;
        context.shadowBlur = 14;
        context.stroke();
      }
      context.globalCompositeOperation = "source-over";
    };

    const frame = (now: number) => {
      const delta = Math.min(0.05, (now - last) / 1000);
      last = now;
      time += delta;
      const target = TARGETS[stateRef.current];
      const ease = 1 - Math.pow(0.001, delta);
      current.amp += (target.amp - current.amp) * ease;
      current.speed += (target.speed - current.speed) * ease;
      current.freq += (target.freq - current.freq) * ease;
      level += ((liveRef.current ? currentSpeechLevel() : 0) - level) * Math.min(1, delta * 12);
      draw();
      frameId = requestAnimationFrame(frame);
    };

    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(() => { size(); if (reduced) draw(); }) : null;
    observer?.observe(canvas);
    size();
    if (reduced) {
      redrawRef.current = () => {
        Object.assign(current, TARGETS[stateRef.current]);
        draw();
      };
      draw();
    } else {
      frameId = requestAnimationFrame(frame);
    }
    return () => {
      cancelAnimationFrame(frameId);
      observer?.disconnect();
      redrawRef.current = null;
    };
  }, []);

  return (
    <div aria-hidden="true" className={cn("app-wave w-full", className)} style={{ height }} data-testid="assistant-wave" data-state={state}>
      <canvas ref={canvasRef} className="block h-full w-full" />
    </div>
  );
}

/** The small still wave beside Zamor's name and answers. */
export function WaveGlyph({ className }: { className?: string }) {
  return (
    <svg width="30" height="14" viewBox="0 0 30 14" aria-hidden="true" focusable="false" className={cn("shrink-0", className)}>
      <defs>
        <linearGradient id="zamor-wave-glyph" x1="0" x2="1">
          <stop offset="0" stopColor="#FF9B6A" />
          <stop offset=".55" stopColor="#F5F5F2" />
          <stop offset="1" stopColor="#8EE6B8" />
        </linearGradient>
      </defs>
      <path d="M1 7 C4 1, 7 1, 9.5 7 S15 13, 17.5 7 S23 1, 25.5 7 S28.5 10, 29 7" fill="none" stroke="url(#zamor-wave-glyph)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
