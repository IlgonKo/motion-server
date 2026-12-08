"""Held-button Jog transport coordination, independent of Tk widgets."""
import threading

from .program import success


def run_held_jog(client, axis, direction, speed, release, checkpoint, report):
    checkpoint()
    if release.is_set():
        return
    sent = threading.Event()
    start_finished = threading.Event()
    stop_errors = []

    def stop_on_release():
        # A release may happen before the Start worker gets CPU time. Send Stop
        # after Start's socket write, without waiting for Start's API response.
        while not sent.wait(0.01):
            if start_finished.is_set():
                return
        try:
            while not release.wait(0.02):
                checkpoint()
        except Exception as exc:
            report(exc)
        finally:
            try:
                success(client.request({"cmd": "system/axis/jog_stop", "axis": axis}))
            except Exception as exc:
                stop_errors.append(exc)

    stopper = threading.Thread(target=stop_on_release, daemon=True)
    stopper.start()
    try:
        success(client.request(
            {"cmd": "system/axis/jog_start", "axis": axis,
             "direction": direction, "speed": speed},
            sent_event=sent))
        stopper.join()
    finally:
        start_finished.set()
        release.set()
        stopper.join()
        if stop_errors:
            raise stop_errors[0]
