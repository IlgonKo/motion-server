from dataclasses import dataclass
from functools import partial
import time


@dataclass(frozen=True)
class SdoCall:
    operation: object
    retryable: bool = False
    before_send: object = None


@dataclass(frozen=True)
class SdoDelay:
    seconds: float


def sdo_call(operation, *args, retryable=False, before_send=None, **kwargs):
    return SdoCall(partial(operation, *args, **kwargs), retryable, before_send)


def run_sdo_steps(sequence):
    """Execute a device sequence synchronously before cyclic scheduling."""
    try:
        step = next(sequence)
        while True:
            if isinstance(step, SdoDelay):
                time.sleep(step.seconds)
                step = sequence.send(None)
                continue
            try:
                value = step.operation()
            except Exception as error:
                step = sequence.throw(error)
            else:
                step = sequence.send(value)
    except StopIteration as completion:
        return completion.value
