"""Enable lock tracing only around the original #213 unittest method."""
import json
from pathlib import Path
from time import time_ns
from unittest import TestCase
from unittest.mock import patch

from playwright.sync_api import Browser, Page

TARGET = "test_game_reset_test.GameResetTest.test_other_tab_refusal_and_stale_save"
TRACE = Path(__file__).with_name("locks.js").read_text()
original_run = TestCase.run


def run(test, result=None):
    if test.id() != TARGET:
        return original_run(test, result)

    new_context = Browser.new_context
    close = Page.close
    pages = []

    def traced_context(browser, *args, **kwargs):
        context = new_context(browser, *args, **kwargs)
        context.add_init_script(TRACE)

        def observe(page):
            pages.append(page)
            tab = len(pages)

            def console(message):
                if message.text.startswith("issue213 "):
                    print(f"issue213 tab={tab} {message.text[9:]}", flush=True)

            page.on("console", console)

        context.on("page", observe)
        return context

    def traced_close(page, *args, **kwargs):
        if len(pages) != 2 or page is not pages[1]:
            return close(page, *args, **kwargs)
        print(json.dumps({"event": "other.close call", "epochMs": time_ns() / 1e6}), flush=True)
        value = close(page, *args, **kwargs)
        print(json.dumps({"event": "other.close returned", "epochMs": time_ns() / 1e6}), flush=True)
        return value

    with patch.object(Browser, "new_context", traced_context), patch.object(Page, "close", traced_close):
        return original_run(test, result)


TestCase.run = run
