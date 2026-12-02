import type { KeyboardEvent, ReactNode } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { IconButton } from "./basic";

/**
 * Swipeable slides with arrows (wide screens), dots and gentle autoplay. Scrolling uses CSS scroll
 * snap, so touch swiping is native. Autoplay pauses while the pointer, focus or a finger is on the
 * carousel, while the tab is hidden, and never runs for people who prefer reduced motion.
 */
export function Carousel({
  label,
  slides,
  interval = 6000,
}: {
  label: string;
  slides: ReactNode[];
  /** Milliseconds between automatic slides; 0 turns autoplay off. */
  interval?: number;
}) {
  const track = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [hold, setHold] = useState(false);
  const count = slides.length;

  const go = useCallback(
    (i: number) => {
      const el = track.current;
      if (!el || count === 0) return;
      const next = (i + count) % count;
      el.scrollTo({ left: next * el.clientWidth });
    },
    [count],
  );

  const onScroll = () => {
    const el = track.current;
    if (!el || el.clientWidth === 0) return;
    setIndex(Math.min(count - 1, Math.max(0, Math.round(el.scrollLeft / el.clientWidth))));
  };

  // Restarts after every slide change, so a manual swipe always gets a full interval.
  useEffect(() => {
    if (hold || count < 2 || interval <= 0) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const t = window.setTimeout(() => {
      if (document.visibilityState === "visible") go(index + 1);
    }, interval);
    return () => window.clearTimeout(t);
  }, [hold, count, interval, index, go]);

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      go(index + 1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      go(index - 1);
    }
  };

  if (count === 0) return null;
  return (
    <section
      className="k-carousel"
      aria-roledescription="carousel"
      aria-label={label}
      onMouseEnter={() => setHold(true)}
      onMouseLeave={() => setHold(false)}
      onFocus={() => setHold(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setHold(false);
      }}
      onTouchStart={() => setHold(true)}
      onTouchEnd={() => setHold(false)}
      onKeyDown={onKeyDown}
    >
      <div className="k-carousel-track" ref={track} onScroll={onScroll}>
        {slides.map((slide, i) => (
          <div
            key={i}
            className="k-carousel-slide"
            role="group"
            aria-roledescription="slide"
            aria-label={`${i + 1} of ${count}`}
          >
            {slide}
          </div>
        ))}
      </div>
      {count > 1 ? (
        <>
          <IconButton
            icon="back"
            label="Previous slide"
            className="k-carousel-arrow k-prev k-save-btn"
            onClick={() => go(index - 1)}
          />
          <IconButton
            icon="forward"
            label="Next slide"
            className="k-carousel-arrow k-next k-save-btn"
            onClick={() => go(index + 1)}
          />
          <div className="k-carousel-dots">
            {slides.map((_, i) => (
              <button
                key={i}
                type="button"
                aria-label={`Show slide ${i + 1}`}
                aria-current={i === index ? "true" : undefined}
                onClick={() => go(i)}
              />
            ))}
          </div>
        </>
      ) : null}
    </section>
  );
}
