# Motion Server Python Reference Client

This package provides the minimal reusable transport boundary for the Motion Server TCP JSON-lines API.
It intentionally does not wrap individual Motion Server commands as Python methods.

## Install

```powershell
python -m pip install -e reference_clients/python
```

## Use

API numeric fields must be Python `int`/`float` values, not numeric strings or Boolean values.
For example use `{"cmd": "system/axis/param_read", "axis": 0, "index": 0x6041, "subindex": 0}`.
Python hexadecimal integer literals serialize as JSON numbers. The transport does not coerce fields or
validate response schemas; text and hexadecimal byte payload fields remain strings.

```python
from motion_server_reference_client import MotionServerClient

client = MotionServerClient("127.0.0.1", 15000)
client.start()
if not client.wait_connected(timeout=5.0):
    raise RuntimeError(client.last_error)

response = client.request({"cmd": "system/server/status"})
feedback = client.get_feedback(timeout=1.0)
client.stop()
```

`request()` returns the raw Motion Server Success or Fail envelope. A server Fail response is not converted
to a Python exception. Client connection, timeout and usage failures use the exceptions exported by this
package.

The client reconnects every second. Requests that were pending when the connection was lost fail and are
never retransmitted. Command authority is connection-owned and is never reacquired automatically.
Every connection also answers the required 50 ms Motion Server Heartbeat challenge. If no new challenge is
received for 200 ms, the client closes the socket, fails all pending requests, clears feedback, and reconnects
without reacquiring authority.

## AI reference program

[Pick & Place](examples/pick_place/README.md) demonstrates direct API composition, shared CLI/Tkinter
execution and optional Teaching. It is source-only example code, not an additional client API layer.
Read and adapt its configuration before explicitly running motion; defaults are illustrative, not safe hardware presets.

### Held-button Jog requests

The optional `request(..., sent_event=threading.Event())` notification is set after the request
has been written to the socket, before waiting for its response. Use a fresh event per request.
This is a local client notification, not a Motion Server API field.

A held-button UI must send `jog_stop` on release even while `jog_start` is awaiting its response.
The Pick & Place teaching example uses this notification to preserve Start/Stop wire order.
There is no automatic retry or queued restart after a rejected Start.
