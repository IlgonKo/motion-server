"""One cyclic mailbox frame at a time on the master's existing SOEM port."""

from dataclasses import dataclass

from ethercat.coe_sdo import CoeExchange, EMERGENCY, INIT_HEADER, unpack_mailbox
from ethercat.sdo_transfer import Phase, Reply
from motion_server.failure import CommunicationException


@dataclass
class _Token:
    exchange: CoeExchange
    frame: Phase | None = None
    awaiting_coe: bool = False
    drain_read: bool = False


class PysoemMailbox:
    def __init__(self, master):
        self.master = master
        self._active = None
        self._retired = None
        self._stale = {}

    @property
    def _port(self):
        self.master._require_connected()
        return self.master._master

    def _sizes(self, request):
        try:
            return self._port._mbx_sizes(request.slave)
        except (OSError, ValueError) as exc:
            raise CommunicationException("sdo_mailbox_config") from exc

    def segmented(self, request):
        outgoing, incoming = self._sizes(request)
        capacity = (incoming if request.reading else outgoing) - INIT_HEADER
        return request.size > max(4, capacity)

    def begin(self, request):
        if self._active is not None:
            raise RuntimeError("An SDO exchange is already active")
        self.after_processdata()
        outgoing, _ = self._sizes(request)
        self._active = _Token(CoeExchange(request, outgoing))
        return self._active

    def _validate(self, token):
        if token is not self._active:
            raise CommunicationException("sdo_session_lost")

    def send(self, token, phase):
        self._validate(token)
        if token.frame is not None:
            raise RuntimeError("Previous mailbox frame has not been received")
        slave = token.exchange.request.slave
        if slave in self._stale:
            # Spend the normal frame budget on draining the old response.
            # Never risk resending a write or reusing another request's ACK.
            phase = Phase.RECEIVE if token.drain_read else Phase.CHECK_IN
        payload = token.exchange.encode() if phase == Phase.SEND else b""
        try:
            self._port._mbx_send(slave, phase.value, payload)
        except OSError as exc:
            raise CommunicationException("sdo_frame_send") from exc
        token.frame = phase
        if phase == Phase.SEND:
            token.awaiting_coe = True

    def poll(self, token):
        self._validate(token)
        return self._poll_frame(token)

    def _poll_frame(self, token):
        try:
            result = self._port._mbx_poll()
        except OSError as exc:
            token.frame = None
            raise CommunicationException("sdo_frame_receive") from exc
        if result is None:
            return None
        phase, token.frame = token.frame, None
        wkc, data = result
        slave = token.exchange.request.slave
        if wkc != 1:
            if phase == Phase.SEND and wkc == 0:
                token.awaiting_coe = False
            raise CommunicationException("sdo_frame_wkc")
        if phase == Phase.CHECK_OUT:
            return Reply(ready=not (data[0] & 8))
        if phase == Phase.SEND:
            return Reply()
        if phase == Phase.CHECK_IN:
            full = bool(data[0] & 8)
            if slave in self._stale:
                token.drain_read = full
                return Reply(ready=False)
            return Reply(ready=full)
        token.drain_read = False
        service, body = unpack_mailbox(data)
        if service == EMERGENCY:
            self.master.emergency_messages.append({
                "slave": slave, "message": "CoE emergency", "repr": body.hex(),
            })
            return Reply(ready=False)
        old = self._stale.get(slave)
        if old is not None:
            if old.matches(service, body):
                del self._stale[slave]
            return Reply(ready=False)
        if not token.exchange.matches(service, body):
            return Reply(ready=False)
        token.awaiting_coe = False
        return token.exchange.accept(body)

    def discard(self, token):
        if token is not self._active:
            return
        self._active = None
        if token.frame == Phase.RECEIVE:
            # The slave may already have consumed SM1. Keep its frame slot
            # until the next PDO receive can cache the returning datagram.
            self._retired = token
        else:
            self._release(token)

    def after_processdata(self):
        if self._retired is not None:
            token, self._retired = self._retired, None
            self._release(token)

    def _release(self, token):
        if token.frame is not None:
            try:
                self._poll_frame(token)
            except CommunicationException:
                pass
            finally:
                self._port._mbx_discard()
        if token.awaiting_coe:
            self._stale[token.exchange.request.slave] = token.exchange

    def reset(self):
        if self._active is not None or self._retired is not None:
            self._port._mbx_discard()
        self._active = self._retired = None
        self._stale.clear()
