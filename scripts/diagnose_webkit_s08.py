"""One-off diagnostics for the existing WebKit S08 touch test."""

import argparse
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import time
import unittest

import runner_preview_test as preview


TARGET = "test_s08_early_warning_touch_and_high_route"
CONDITION = "baseline"

VIEWPORT_MONITOR = """
(() => {
  const events = [];
  const viewport = () => {
    const v = window.visualViewport;
    return {
      innerWidth, innerHeight, scrollX, scrollY,
      visualViewport: v && {
        width: v.width, height: v.height, scale: v.scale,
        offsetLeft: v.offsetLeft, offsetTop: v.offsetTop,
        pageLeft: v.pageLeft, pageTop: v.pageTop
      }
    };
  };
  const record = kind => {
    events.push({kind, ms: performance.now(), ...viewport()});
    if (events.length > 40) events.shift();
  };
  window.__s08Viewport = {viewport, events};
  record("init");
  for (const kind of ["resize", "scroll", "orientationchange"]) {
    window.addEventListener(kind, () => record(kind), {passive: true});
  }
  for (const kind of ["resize", "scroll"]) {
    window.visualViewport?.addEventListener(
      kind, () => record("visualViewport." + kind), {passive: true});
  }
})();
"""

FAILURE_STATE = """
() => {
  const page = window.__s08Viewport;
  const button = document.querySelector("#runner-jump");
  const state = window.runnerPreviewState;
  const style = button && getComputedStyle(button);
  const rect = button && button.getBoundingClientRect();
  const center = rect && {x: rect.left + rect.width / 2, y: rect.top + rect.height / 2};
  const hit = center && document.elementFromPoint(center.x, center.y);
  return {
    url: location.href, visibility: document.visibilityState,
    viewport: page?.viewport(), viewportEvents: page?.events,
    button: {
      exists: !!button, connected: button?.isConnected, hidden: button?.hidden,
      disabled: button?.disabled, display: style?.display, visibility: style?.visibility,
      opacity: style?.opacity, pointerEvents: style?.pointerEvents,
      rect: rect?.toJSON(), clientRectCount: button?.getClientRects().length, center,
      hit: hit && {tag: hit.tagName, id: hit.id, className: String(hit.className)},
      hitIsButton: !!hit && !!button && button.contains(hit)
    },
    state: state && {
      mode: state.mode, elapsed: state.elapsed, distance: state.distance,
      lives: state.lives, supportId: state.supportId, reason: state.reason
    },
    clock: window.runnerClock?.currentTime()
  };
}
"""


def emit(event, **details):
    print(f"S08 {json.dumps(dict(event=event, **details), ensure_ascii=False)}", flush=True)


def milliseconds(since):
    return round(1000 * (time.perf_counter() - since), 2)


def attach(page, width, height, browser):
    dimensions = [width, height]
    page.add_init_script(VIEWPORT_MONITOR)
    emit("page_open", size=dimensions, browser_connected=browser.is_connected(),
         contexts=len(browser.contexts))
    page.on("pageerror", lambda error: emit("pageerror", size=dimensions, error=str(error)))
    page.on("crash", lambda _: emit("crash", size=dimensions))
    page.on("close", lambda _: emit("page_close", size=dimensions))

    def navigated(frame):
        if frame == page.main_frame:
            emit("navigation", size=dimensions, url=frame.url)

    page.on("framenavigated", navigated)


def advance(page, target, previous):
    started = time.perf_counter()
    measurements = page.evaluate(
        """ms => {
          const started = performance.now();
          runnerClock.advance(ms, 120);
          const draw_ms = performance.now() - started;
          const {elapsed, distance, lives, mode, supportId} = runnerPreviewState;
          return {draw_ms, state: {clock: runnerClock.currentTime(),
                  elapsed, distance, lives, mode, supportId}};
        }""",
        target - previous,
    )
    measurements["advance_roundtrip_ms"] = milliseconds(started)
    if CONDITION == "A":
        measurements["settle"] = page.evaluate("""async () => {
          const started = performance.now();
          const clock = runnerClock.currentTime();
          const before = JSON.stringify(runnerPreviewState);
          await runnerClock.settle();
          return {
            clock_before: clock, clock_after: runnerClock.currentTime(),
            state_unchanged: before === JSON.stringify(runnerPreviewState),
            duration_ms: performance.now() - started
          };
        }""")
    return measurements


@contextmanager
def size_scope(test):
    if CONDITION == "B":
        with ExitStack() as stack:
            test._s08_cleanup = stack.callback
            try:
                yield
            finally:
                del test._s08_cleanup
    else:
        yield


class ComparisonResult(unittest.TextTestResult):
    def addSubTest(self, test, subtest, error):
        super().addSubTest(test, subtest, error)
        emit("size_result", size=[subtest.params["width"], subtest.params["height"]],
             passed=error is None)


def jump_box(page, width, height, target, previous, timing):
    started = time.perf_counter()
    try:
        box = page.locator("#runner-jump").bounding_box()
        if box is not None:
            return box, milliseconds(started)
        locator_result = "no bounding box"
    except Exception as error:
        locator_result = f"{type(error).__name__}: {error}"
        log_failure(page, width, height, target, previous, timing, started, locator_result)
        raise
    log_failure(page, width, height, target, previous, timing, started, locator_result)
    return None, milliseconds(started)


def log_failure(page, width, height, target, previous, timing, started, locator_result):
    browser = page.context.browser
    emit("locate_failed", size=[width, height], target=target, previous=previous,
         locator_ms=milliseconds(started), locator_result=locator_result,
         page_closed=page.is_closed(), browser_connected=browser.is_connected(), **timing)
    snapshot_started = time.perf_counter()
    try:
        snapshot = page.evaluate(FAILURE_STATE)
    except Exception as error:
        emit("snapshot_failed", size=[width, height], target=target,
             response_ms=milliseconds(snapshot_started), error=str(error))
    else:
        emit("failure_snapshot", size=[width, height], target=target,
             response_ms=milliseconds(snapshot_started), snapshot=snapshot)


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f"Expected one instrumentation point for {old!r}")
    return source.replace(old, new, 1)


def instrument():
    source = Path(preview.__file__).read_text(encoding="utf-8")
    source = replace_once(source, "        page.set_default_timeout(5000)\n",
                          "        page.set_default_timeout(5000)\n"
                          "        if getattr(self, '_diagnose_s08', False):\n"
                          "            diagnostic_attach(page, width, height, self.browser)\n")
    source = replace_once(source, f"    def {TARGET}(self):\n",
                          f"    def {TARGET}(self):\n"
                          "        self._diagnose_s08 = True\n")
    source = replace_once(source, "        self.addCleanup(context.close)\n",
                          "        getattr(self, '_s08_cleanup', self.addCleanup)(context.close)\n")
    preview.canvas.MANUAL_FRAMES = replace_once(
        preview.canvas.MANUAL_FRAMES, "  window.runnerClock = {\n",
        "  window.runnerClock = {\n    currentTime: () => now,\n",
    )
    start = source.index(f"    def {TARGET}(self):")
    end = source.index("\n    def ", start + 1)
    target = source[start:end]
    target = replace_once(
        target,
        "            with self.subTest(width=width, height=height):\n",
        "            with self.subTest(width=width, height=height), diagnostic_size_scope(self):\n",
    )
    target = replace_once(
        target,
        "                def touch(selector):\n"
        "                    box = page.locator(selector).bounding_box()\n",
        "                def touch(selector, jump_target=None, previous=None, timing=None):\n"
        "                    if jump_target is None:\n"
        "                        box = page.locator(selector).bounding_box()\n"
        "                    else:\n"
        "                        box, locator_ms = diagnostic_jump_box(\n"
        "                            page, width, height, jump_target, previous, timing)\n",
    )
    target = replace_once(
        target,
        "                    page.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)\n",
        "                    page.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)\n"
        "                    if jump_target is not None:\n"
        "                        diagnostic_emit('jump_tapped', size=[width, height], target=jump_target,\n"
        "                                        locator_ms=locator_ms, **timing)\n",
    )
    target = replace_once(
        target,
        "                    page.evaluate('ms => runnerClock.advance(ms, 120)', target - now)\n"
        "                    touch('#runner-jump')\n",
        "                    timing = diagnostic_advance(page, target, now)\n"
        "                    touch('#runner-jump', target, now, timing)\n",
    )
    preview.__dict__.update(diagnostic_attach=attach, diagnostic_emit=emit,
                            diagnostic_advance=advance, diagnostic_jump_box=jump_box,
                            diagnostic_size_scope=size_scope)
    exec(compile(source[:start] + target + source[end:], "<S08 diagnostics>", "exec"),
         preview.__dict__)


def main():
    global CONDITION
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=("baseline", "A", "B"))
    CONDITION = parser.parse_args().condition

    instrument()
    emit("suite", condition=CONDITION, test=TARGET)
    case = preview.RunnerPreviewTest(TARGET)
    result = unittest.TextTestRunner(verbosity=2, resultclass=ComparisonResult).run(
        unittest.TestSuite([case])
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
