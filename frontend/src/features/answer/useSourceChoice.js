import { useLayoutEffect, useRef, useState } from "react";

/**
 * Which point and which source are marked. Both count from 0 and 1: points[0] has "[1]".
 *
 * On a phone, the source opens inside the list of points, so the text above can get shorter. We
 * measure what the reader pressed and scroll by the difference, so it stays under the finger.
 */
export function useSourceChoice(points) {
  const [choice, setChoice] = useState({ point: 0, source: 1, changed: false });
  const pressed = useRef(null);
  const panel = useRef(null);

  const choose = (point, source, element) => {
    pressed.current = { element, top: element.getBoundingClientRect().top };
    setChoice({ point, source, changed: true });
  };

  useLayoutEffect(() => {
    if (!pressed.current) return;
    const { element, top } = pressed.current;
    pressed.current = null;
    // The panel moved to another point, so its buttons are new ones
    const target = element.isConnected
      ? element
      : panel.current?.querySelector(`[data-source="${choice.source}"]`);
    if (!target) return;
    if (target !== element) target.focus({ preventScroll: true });
    const moved = target.getBoundingClientRect().top - top;
    if (moved) globalThis.scrollBy({ top: moved, behavior: "instant" });
  }, [choice]);

  return {
    ...choice,
    panel,
    /** A point was pressed. Its first source, or the one that is already shown. */
    choosePoint: (point, element) => {
      const { numbers } = points[point];
      choose(point, numbers.includes(choice.source) ? choice.source : numbers[0], element);
    },
    /** A number inside a point was pressed. */
    chooseInPoint: choose,
    /** A number above the source was pressed. The marked point stays, if it has this source. */
    chooseSource: (source, element) => {
      const stays = points[choice.point].numbers.includes(source);
      const first = points.findIndex(({ numbers }) => numbers.includes(source));
      choose(stays ? choice.point : first, source, element);
    },
  };
}
