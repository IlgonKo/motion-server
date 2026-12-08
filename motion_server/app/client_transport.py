import json
import select
import time
from collections.abc import Mapping

from motion_server.api.encoder import (
    ResponseContext,
    fail_response,
    send_client_message,
)
from motion_server.failure import InvalidRequestException, map_exception
from motion_server.handlers.status import system_feedback_message
from motion_server.app.authority_release import abort_owner_connection

HEARTBEAT_PERIOD_SECONDS = 0.05
HEARTBEAT_TIMEOUT_SECONDS = 0.2
UINT32_MODULUS = 1 << 32


def initialize_client_heartbeat(client, *, now=None):
    current_time = time.monotonic() if now is None else float(now)
    client["connection_token"] = time.monotonic_ns()
    client["last_service_at"] = current_time
    client["last_service_gap_ms"] = 0.0
    client["heartbeat_sequence"] = 0
    client["heartbeat_outstanding"] = False
    client["heartbeat_deadline"] = None
    client["next_heartbeat_time"] = current_time


def send_heartbeat_if_due(
    client,
    period=HEARTBEAT_PERIOD_SECONDS,
    timeout=HEARTBEAT_TIMEOUT_SECONDS,
    *,
    now=None,
):
    current_time = time.monotonic() if now is None else float(now)
    if client.get("heartbeat_outstanding", False):
        return False
    if current_time < client.get("next_heartbeat_time", current_time):
        return False
    send_client_message(
        client,
        {
            "type": "system/heartbeat",
            "sequence": int(client.get("heartbeat_sequence", 0)),
        },
    )
    client["heartbeat_enqueued_at"] = current_time
    client["heartbeat_outstanding"] = True
    client["heartbeat_period"] = float(period)
    client["heartbeat_deadline"] = current_time + float(timeout)
    client["next_heartbeat_time"] = current_time + float(period)
    return True


def heartbeat_timed_out(client, *, now=None):
    if not client.get("heartbeat_outstanding", False):
        return False
    current_time = time.monotonic() if now is None else float(now)
    return current_time >= float(client["heartbeat_deadline"])


def handle_heartbeat_ack(client, message, *, now=None):
    if message.get("type") != "system/heartbeat/ack":
        return False
    sequence = message.get("sequence")
    expected = (int(client.get("heartbeat_sequence", 0)) + 1) % UINT32_MODULUS
    if (
        client.get("heartbeat_outstanding", False)
        and set(message) == {"type", "sequence"}
        and isinstance(sequence, int)
        and not isinstance(sequence, bool)
        and 0 <= sequence < UINT32_MODULUS
        and sequence == expected
    ):
        current_time = time.monotonic() if now is None else float(now)
        client["last_heartbeat_ack_at"] = current_time
        client["heartbeat_sequence"] = sequence
        client["heartbeat_outstanding"] = False
        client["heartbeat_deadline"] = None
        client["next_heartbeat_time"] = current_time + float(
            client.get("heartbeat_period", HEARTBEAT_PERIOD_SECONDS)
        )
    return True


def service_client(client, runtime, state, dispatch_message):
    now = time.monotonic()
    gap = now - client.get("last_service_at", now)
    client["last_service_gap_ms"] = gap * 1000
    client["last_service_at"] = now
    conn = client["conn"]
    try:
        readable, _, _ = select.select([conn], [], [], 0.0)
        if readable:
            try:
                chunk = conn.recv(4096)
            except BlockingIOError:
                chunk = None
            if chunk == b"":
                client["close_reason"] = "peer_eof"
                return False
            if chunk:
                client["buffer"] += chunk.decode("utf-8")
    except OSError as error:
        client["close_reason"] = "receive_error"
        client["socket_error"] = str(error)
        raise
    while "\n" in client["buffer"]:
        line, client["buffer"] = client["buffer"].split("\n", 1)
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _send_invalid_request(client, "malformed_json")
            continue
        if not isinstance(message, Mapping):
            _send_invalid_request(client, "request must be a JSON object")
            continue
        if handle_heartbeat_ack(client, message):
            continue
        started = time.monotonic()
        client["last_request"] = {key: message[key] for key in ("cmd", "request_id", "axis", "axes") if key in message}
        try:
            dispatch_message(message, runtime, state, client)
        finally:
            duration = (time.monotonic() - started) * 1000
            client["last_handler_ms"] = duration
            logger = getattr(runtime, "logger", None)
            if logger is not None and duration >= 100:
                logger.status(f"Client handler delayed: id={client['id']} duration_ms={duration:.3f} request={client['last_request']}")
    # Release/Stop already available on this connection must cancel preparation
    # before a pending Start can emit its run command.
    process_pending_responses(client, runtime)
    return True


def _send_invalid_request(client, reason):
    send_client_message(
        client,
        fail_response(
            ResponseContext("invalid_request"),
            map_exception(InvalidRequestException(reason)),
        ),
    )


def flush_client_output(client):
    output_buffer = client.get("output_buffer")
    if not output_buffer:
        return

    try:
        sent = client["conn"].send(output_buffer)
    except BlockingIOError:
        return
    except OSError as error:
        client["close_reason"] = "send_error"
        client["socket_error"] = str(error)
        raise

    if sent == 0:
        client["close_reason"] = "send_closed"
        raise ConnectionError("client connection closed while sending")
    del output_buffer[:sent]
    client["last_socket_write_at"] = time.monotonic()
    if not output_buffer:
        client["output_drained_at"] = client["last_socket_write_at"]


def send_feedback_if_due(client, runtime, state, feedback_period):
    now = time.monotonic()
    if now - client["last_feedback_time"] < feedback_period:
        return

    send_client_message(
        client,
        system_feedback_message(runtime, state, client["id"]),
    )
    client["last_feedback_time"] = now


def close_client(client, runtime, state, *, reason=None):
    now = time.monotonic()
    reason = reason or client.get("close_reason", "server_shutdown")
    logger = getattr(runtime, "logger", None)
    deadline = client.get("heartbeat_deadline")
    evidence = {
        "id": client["id"], "connection": client.get("connection_token"),
        "peer": client.get("addr"), "reason": reason,
        "heartbeat_sequence": client.get("heartbeat_sequence"),
        "heartbeat_outstanding": client.get("heartbeat_outstanding"),
        "ack_overdue_ms": None if deadline is None else round(max(0, now - deadline) * 1000, 3),
        "last_ack_age_ms": None if client.get("last_heartbeat_ack_at") is None else round((now - client["last_heartbeat_ack_at"]) * 1000, 3),
        "heartbeat_enqueued_at": client.get("heartbeat_enqueued_at"),
        "output_drained_at": client.get("output_drained_at"),
        "buffered_bytes": len(client.get("output_buffer", b"")),
        "service_gap_ms": client.get("last_service_gap_ms"),
        "last_handler_ms": client.get("last_handler_ms"),
        "last_request": client.get("last_request"),
        "socket_error": client.get("socket_error"),
    }
    message = "Client closing: " + json.dumps(evidence, ensure_ascii=False)
    if logger is not None:
        logger.status(message)
    else:
        print(message, flush=True)
    for _, deferred, _ in client.pop("pending_responses", []):
        try:
            deferred.cancel()
        except Exception:
            pass  # Session teardown must still close the connection.
    client_id = client["id"]
    if state.get("command_authority_owner") == client_id:
        if runtime is None:
            state["authority_release"] = None
            state["command_authority_owner"] = None
        else:
            abort_owner_connection(runtime, state, client_id)
        logger = getattr(runtime, "logger", None)
        if logger is not None:
            logger.status(
                "Command authority released after owner disconnect Quick Stop: "
                f"client={client_id}",
            )
    try:
        client["conn"].close()
    except OSError:
        pass
    logger = getattr(runtime, "logger", None)
    if logger is not None:
        logger.status(f"Client disconnected: id={client_id}")


def allocate_client_id(clients):
    next_id = 1
    used_ids = {client["id"] for client in clients}
    while next_id in used_ids:
        next_id += 1
    return next_id


def process_pending_responses(client, runtime):
    from motion_server.api.router import request_response
    from motion_server.api.deferred import DeferredResponse
    from motion_server.failure import CommunicationException
    for item in list(client.get("pending_responses", [])):
        message, deferred, owner_runtime = item
        def operation():
            if runtime is not owner_runtime or not runtime.transport_available():
                try:
                    deferred.cancel()
                except Exception:
                    pass
                raise CommunicationException("request_session_lost")
            result = deferred.poll()
            return DeferredResponse() if result is None else result
        response = request_response(message, operation)
        if not isinstance(response, DeferredResponse):
            client["pending_responses"].remove(item)
            send_client_message(client, response)
