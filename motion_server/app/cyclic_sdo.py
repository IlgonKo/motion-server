"""Run bounded mailbox steps between normal PDO exchanges."""
from collections import deque
import time

from ethercat.sdo_steps import SdoCall, SdoDelay, run_sdo_steps, sdo_call
from ethercat.sdo_transfer import GUARD_RATIO, QUEUE_TIMEOUT, SdoTransfer
from motion_server.api.deferred import DeferredResponse
from motion_server.app.session import ServerRuntimeState
from motion_server.failure import (
    AuthorityRequiredException, CommunicationException, CommunicationTimeoutException,
    InvalidStateException,
)


# One new mailbox frame (or one synchronous backend call) for the whole bus.
SDO_CALLS_PER_PDO_CYCLE = 1


class SdoJob:
    def __init__(self, sequence, key, owner):
        self.sequence = sequence
        self.key = key
        self.owner = owner
        self.step = None
        self.not_before = 0.0
        self.attempts = 0
        self.queued_at = time.monotonic()
        self.transfer = None
        self.plan = None
        self.done = False
        self.result = None
        self.error = None

    def advance(self, value=None, error=None):
        self.attempts = 0
        self._release_transfer()
        previous = self.step
        try:
            self.step = self.sequence.send(value) if error is None else self.sequence.throw(error)
            if isinstance(self.step, SdoDelay):
                self.not_before = time.monotonic() + self.step.seconds
            elif previous is not None:
                self.queued_at = time.monotonic()
        except StopIteration as completion:
            self.result = completion.value
            self.done = True
        except Exception as failure:
            self.error = failure
            self.done = True

    def poll(self):
        if self.error is not None:
            raise self.error
        return ({} if self.result is None else self.result) if self.done else None

    def cancel_request(self, error=None):
        if self.done:
            return
        if self.owner is not None and self.step is not None:
            self.owner = None
            self.advance(error=error or AuthorityRequiredException())
        else:
            self.cancel()
            if error is not None:
                self.error = error

    def _release_transfer(self):
        if self.transfer is not None:
            self.transfer.cancel()
            self.transfer = None
        self.plan = None

    def cancel(self):
        if not self.done:
            self._release_transfer()
            self.sequence.close()
            self.done = True
            self.error = CommunicationException("sdo_request_cancelled")


class CyclicSdoScheduler:
    def __init__(self, master, state):
        self.master = master
        self.state = state
        self.jobs = deque()
        self.key_jobs = {}
        self.unconfirmed_gateways = set()
        self.mailbox = getattr(master, "sdo_mailbox", None)
        self.active = None

    def submit(self, sequence, key=None, owner=None):
        job = SdoJob(sequence, key, owner)
        self.jobs.append(job)
        if key is not None:
            self.key_jobs.setdefault(key, deque()).append(job)
        return DeferredResponse(job.poll, job.cancel_request)

    def has_pending_write(self, key):
        return any(job.owner is not None and not job.done for job in self.key_jobs.get(key, ()))

    def cancel_all(self):
        for job in self.jobs:
            job.cancel()
        self.jobs.clear()
        self.key_jobs.clear()
        self.unconfirmed_gateways.clear()
        self.active = None

    def _ready(self, job, can_start):
        if job.done:
            return False
        if job.owner is not None:
            session = self.state.get("server_session")
            if (self.state.get("command_authority_owner") != job.owner
                    or self.state.get("authority_release")):
                job.cancel_request(AuthorityRequiredException())
            elif session is not None and session.runtime_state is not ServerRuntimeState.NORMAL:
                job.cancel_request(InvalidStateException("sdo_access", session.runtime_state.value))
            if job.done:
                return False
        if (self.mailbox is not None and job.transfer is None
                and not isinstance(job.step, SdoDelay)
                and time.monotonic() - job.queued_at >= QUEUE_TIMEOUT):
            failure = CommunicationTimeoutException("sdo_queue", QUEUE_TIMEOUT)
            if job.step is None:
                job.cancel_request(failure)
            else:
                job.advance(error=failure)
            return False
        if job.key is not None and self.key_jobs[job.key][0] is not job:
            return False
        if time.monotonic() < job.not_before:
            return False
        if not can_start:
            return False
        if job.step is None or isinstance(job.step, SdoDelay):
            job.advance()
        return not job.done and isinstance(job.step, SdoCall)

    def advance(self, *, next_pdo=None, spin_wait_time=0.0, allow_io=True):
        if not self.jobs:
            return
        send_before = float("inf")
        if self.mailbox is not None and next_pdo is not None:
            send_before = next_pdo - max(self.master.cycle_time * GUARD_RATIO, spin_wait_time)
        if not allow_io:
            send_before = float("-inf")
        # Check cancellation and expiry on every job, including blocked gateways.
        # An active transfer retains the bus until the last reply or discard.
        if self.active is not None and self.active.transfer is None:
            self.active = None
        budget = SDO_CALLS_PER_PDO_CYCLE
        resume_index = 0
        for remaining in reversed(range(len(self.jobs))):
            if not self.jobs:  # Restart may have closed the runtime.
                break
            job = self.jobs.popleft()
            can_start = self.active is job or (
                self.active is None and budget > 0 and time.monotonic() < send_before
            )
            if self._ready(job, can_start):
                budget -= 1
                self._call(job, send_before)
                self.active = job if job.transfer is not None else None
                # Rotate past the serviced job and surviving predecessors.
                # Expired jobs later in the scan must not change that order.
                resume_index = len(self.jobs) - remaining + int(not job.done)
            if not job.done:
                self.jobs.append(job)
        if resume_index > 0:
            self.jobs.rotate(-resume_index)
        for key, jobs in list(self.key_jobs.items()):
            while jobs and jobs[0].done:
                jobs.popleft()
            if not jobs:
                del self.key_jobs[key]

    def _call(self, job, send_before=None):
        tries = getattr(self.master, "sdo_communication_retry_count", 1)
        uses_transport_retry = hasattr(self.master, "sdo_communication_retry_count")
        value = failure = None
        try:
            if self.mailbox is not None:
                if job.transfer is None:
                    job.plan = self.master.plan_sdo(job.step.operation)
                    if job.plan.request is None:
                        job.advance(job.plan.result)
                        return
                    job.transfer = SdoTransfer(
                        self.mailbox, job.plan.request, job.queued_at, job.step.before_send,
                    )
                data = job.transfer.advance(send_before)
                if data is not None:
                    job.advance(job.plan.complete(data))
                return
            # Each scheduled step permits one transport attempt.
            if uses_transport_retry:
                self.master.sdo_communication_retry_count = 1
            value = job.step.operation()
        except Exception as error:
            failure = error
        finally:
            if uses_transport_retry:
                self.master.sdo_communication_retry_count = tries
        if self.mailbox is None and isinstance(failure, CommunicationException):
            job.attempts += 1
            if job.step.retryable and job.attempts < tries:
                job.not_before = time.monotonic() + self.master.sdo_communication_retry_delay_s
                return
        job.advance(value, error=failure)


def submit_sdo(runtime, sequence, *, key=None, owner=None):
    scheduler = getattr(runtime, "cyclic_sdo", None)
    if scheduler is not None:
        return scheduler.submit(sequence, key, owner)
    return run_sdo_steps(sequence)


def prepare_sdo_gateway(runtime, key, poll, busy, require_success):
    scheduler = getattr(runtime, "cyclic_sdo", None)
    if scheduler is None:
        return
    if key in scheduler.unconfirmed_gateways:
        status = yield from poll()
        if status == busy:
            require_success(status)
    scheduler.unconfirmed_gateways.add(key)


def finish_sdo_gateway(runtime, key, status, busy):
    scheduler = getattr(runtime, "cyclic_sdo", None)
    if scheduler is not None and status != busy:
        scheduler.unconfirmed_gateways.discard(key)
