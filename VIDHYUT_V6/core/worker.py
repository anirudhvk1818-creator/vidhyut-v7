"""One daemon worker thread. Gemini calls, Playwright and tool approvals always run here,
and the thread never blocks the app from exiting."""
import logging
import queue
import threading


class Worker:
    def __init__(self):
        self.q = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name="vidhyut-worker").start()

    def _run(self):
        while True:
            fn, args, done = self.q.get()
            try:
                fn(*args)
            except Exception:  # noqa
                logging.exception("worker task failed")
            finally:
                if done:
                    done.set()

    def submit(self, fn, *args):
        self.q.put((fn, args, None))

    def run_and_wait(self, fn, timeout=8):
        ev = threading.Event()
        self.q.put((fn, (), ev))
        ev.wait(timeout)
