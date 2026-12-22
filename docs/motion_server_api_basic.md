# Motion Server Basic Mode API Manual

구조·타입의 원본은 `motion_server/api/schema/`의 JSON Schema다. 숫자 필드는 JSON 숫자로 전송한다.
`"0"`, `"0x6041"` 같은 숫자 문자열과 Boolean을 숫자 대신 보내면 `INVALID_ARGUMENT`로 거부한다.
화면의 16진수 입력은 client에서 숫자로 변환한다. 문자열 값과 hexadecimal byte payload는 문자열을 유지한다.

이 문서는 Basic mode 기준 Motion Server TCP JSON API를 설명한다. 요청은 JSON object 한 줄로 전송하며, 각 메시지는 newline으로 끝난다.

```text
TCP connect -> send JSON + "\n" -> receive JSON lines
```

요청 메시지는 `cmd` 필드를 사용한다. 응답과 이벤트 메시지는 `type` 필드로 메시지 종류를 구분한다.

## Namespace Structure

Motion Server API는 `system`을 최상위 namespace로 사용한다.

```text
system/feedback
system/authority/*
system/server/*
system/bus/*
system/axis/*
system/axes/*
system/io/*
```

역할:

```text
system/feedback      전체 runtime feedback event
system/authority/*   command authority 제어
system/server/*      Motion Server 프로세스 상태/관리
system/bus/*         EtherCAT bus 상태/관리
system/axis/*        단일 축 명령
system/axes/*        다축 명령
system/io/*          I/O 장치 명령
```

## Connection

기본 포트는 `MOTION_SERVER_PORT`로 설정한다. 일반 기본값은 `15000`이다.

동기 Bus reconnect/Axis restart 중에는 같은 server loop의 Heartbeat와 API 처리가 지연될 수 있다.
이때 Heartbeat timeout으로 client 연결이 끊기는 것을 허용한다(DEC-056). TCP listener는 유지하지만
복구 중 개별 연결이나 응답을 보장하지 않는다. 응답 전에 연결이 끊기면 새 연결에서
`system/server/status`, `system/bus/status`로 결과를 확인하고, 필요한 제어권은 명시적으로 다시 요청한다.
복구 명령이나 이전 motion을 자동 재전송하지 않는다. 기존 owner 연결 종료 안전 정책은 유지한다.

모든 TCP 연결은 transport Heartbeat에 응답해야 한다. server는 기본 50 ms마다
`{"type":"system/heartbeat","sequence":N}` challenge를 보내며 client는 일반 request를 만들지 않고
`{"type":"system/heartbeat/ack","sequence":(N+1) mod 2^32}`를 반환한다. ACK에는 `cmd`와
`request_id`를 넣지 않는다. 기본 200 ms 안에 유효한 ACK가 없으면 server는 해당 연결을 종료하며,
연결이 command authority owner였다면 전체 Axis를 Disable/Quick Stop한다. 주기와 timeout은 각각
`MOTION_SERVER_HEARTBEAT_PERIOD`, `MOTION_SERVER_HEARTBEAT_TIMEOUT`으로 설정하며 timeout은 주기보다
커야 한다.

공식 Python reference client를 설치하거나 import 경로에 추가한 뒤 사용한다.
단순 recv 한 번으로 요청 응답을 판정하지 않는다.

```python
from motion_server_reference_client import MotionServerClient

client = MotionServerClient("127.0.0.1", 15000)
client.start()
try:
    if not client.wait_connected(5):
        raise ConnectionError("Motion Server connection timed out")
    print(client.request({"cmd": "system/axes/status"}))
finally:
    client.stop()
```

서버는 연결된 client마다 주기적으로 `system/feedback`을 송신한다. 클라이언트는 요청 응답과 주기 feedback이 같은 TCP stream에 섞여 들어온다는 점을 고려해야 한다.

## Axis Selection

단일 축 명령은 `system/axis/*`를 사용하고 반드시 `axis` 필드를 포함한다.

```json
{"cmd": "system/axis/enable", "axis": 0}
```

다축 명령은 `system/axes/*`를 사용하고 반드시 `axes` 필드를 포함한다.

```json
{"cmd": "system/axes/enable", "axes": [0, 1, 2]}
```

`system/axis/*`는 `axes`를 받지 않고, `system/axes/*`는 `axis`를 받지 않는다.

## Units

Motion Server public API 단위는 다음과 같다.

```text
linear position          mm
rotary position          deg
linear velocity          mm/s
rotary velocity          deg/s
linear acceleration      mm/s^2
rotary acceleration      deg/s^2
linear jerk              mm/s^3
rotary jerk              deg/s^3
```

드라이브 내부 단위 변환은 서버가 처리한다.

## Command Authority

쓰기 명령은 command authority가 필요하다. 읽기/status 명령은 authority 없이 가능하다.

```text
system/authority/status
system/authority/request
system/authority/release
```

요청:

```json
{"cmd": "system/authority/request"}
```

성공 응답:

```json
{
  "type": "system/authority/request",
  "result": "success",
  "data": {
    "granted": true,
    "owner": 2,
    "owned_by_this_client": true,
    "available": false,
    "message": "Command authority granted."
  }
}
```

필드 의미:

```text
owner                 현재 authority owner client id
owned_by_this_client  이 응답을 받은 client가 owner인지 여부
available             owner가 없는 free 상태인지 여부
```

`available=false`는 반드시 제어 불가를 뜻하지 않는다. `owned_by_this_client=true`이면 현재 client가 제어권을 가진 상태이다.

`system/authority/release`의 성공 응답에서 `data.release_mode`로 반납 방식을 확인한다.

| 값 | 의미 |
| --- | --- |
| `controlled_stop` | 정상 반납. 운전 중인 서버에서는 Stop 후 모든 구성 축의 정지를 확인한다. 초기화 실패 등 축이 없는 경우에는 바로 반납한다. |
| `quick_stop_fallback` | Stop 적용 실패 또는 2초 내 정지 미확인으로 Disable/Quick Stop을 적용했다. 원인은 `data.fallback_reason`에 담는다. |
| `bus_disconnected` | 반납 요청 전 또는 정지 확인 중 EtherCAT이 단절돼 서버 내부 지령과 예약을 정리하고 반납했다. 실제 축의 정지는 확인되지 않았다. |

버스가 단절된 상태에서도 반납 후에는 `owner=null`, `available=true`가 된다. 이때 피드백의
`process_data_valid`와 각 축의 `motion_idle`은 계속 `false`다. 재연결이나 재시작을 실행하려면 먼저
`system/authority/request`로 제어권을 획득해야 한다.

## Status and Feedback

### system/feedback

서버가 주기적으로 송신하는 전체 runtime feedback event다. I/O 장치가 설정되어 있으면 `io.devices`에 현재 process image 상태도 포함된다.

`motion_idle`은 `statuswords`와 같은 순서와 길이의 축별 boolean 배열이다. 예를 들어
`[true, false]`이면 축 0은 공통 정지 조건을 충족하고 진행 중인 모션이 없으며, 축 1은 아직 이 조건을 충족하지 않았다.

- 유효한 최신 PDO에서 정지가 확인되고 접수 대기·운전 중인 모션이나 후속 명령을 막는 예약이 없으면 `true`다.
  PP에서는 실제 속도가 0이어도 목표 도달과 정지 확인을 기다리는 동안 `false`다.
- 정지 관측이 부족하거나 PDO가 무효이면 `false`다. Bus 단절 시 기존 축 수만큼 `false`를 보내고,
  초기화 실패로 축 정보가 없으면 빈 배열을 보낸다.
- 이 값은 조회 시점의 상태다. 제어권, Servo On, Fault, 운전 모드 등은 명령별로 검사한다.
  PV 운전 중에는 `false`여도 속도를 갱신할 수 있다. 시퀀스에서는 필요한 목표 도달 조건도 확인한다.

```json
{
  "type": "system/feedback",
  "process_data_valid": true,
  "server_health": {
    "initialized": true,
    "runtime_state": "normal",
    "diagnostic_level": "normal",
    "fault_count": 0,
    "alarm_count": 0,
    "representative_diagnostic": null,
    "initialization_failure": null
  },
  "target_positions": [0.0],
  "actual_positions": [0.0],
  "actual_velocities": [0.0],
  "statuswords": [33831],
  "motion_idle": [true],
  "mode_displays": [1],
  "io": {
    "devices": [
      {
        "id": "io0",
        "slave_index": 1,
        "profile": "cpx_ap_i_ec",
        "input_bytes": 16,
        "output_bytes": 16,
        "digital_inputs": [false, true],
        "digital_outputs": [true, false],
        "analog_inputs": [],
        "analog_outputs": [],
        "modules": []
      }
    ]
  },
  "command_authority": {
    "owner": null,
    "owned_by_this_client": false,
    "available": true
  }
}
```

### system/axes/status

전체 축 full snapshot을 요청한다. Axis Control Panel은 이 응답으로 축 수와 metadata를 파악한다.
`data.motion_idle`은 `system/feedback`과 같은 기준으로 판정한 축별 boolean 배열이다.

```json
{"cmd": "system/axes/status"}
```

주요 응답 필드:

```json
{
  "type": "system/axes/status",
  "result": "success",
  "data": {
    "target_positions": [
      0.0
    ],
    "actual_positions": [
      0.0
    ],
    "actual_velocities": [
      0.0
    ],
    "command_positions": [
      0.0
    ],
    "command_velocities": [
      0.0
    ],
    "statuswords": [
      64
    ],
    "motion_idle": [true],
    "motion_limits": [
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "profile_settings": [
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "software_position_limits": [
      0.0,
      0.0
    ],
    "axis_metadata": [
      {}
    ],
    "user_position_units": [
      null
    ],
    "converting_unit_exponents": [
      null
    ],
    "motion_mode": "pp",
    "motion_modes": [
      "pp"
    ],
    "server_mode": "basic",
    "position_counts_per_unit": 1.0,
    "axis_position_counts_per_unit": [
      1.0
    ],
    "capabilities": {
      "position_loop_gain": true,
      "profile_settings": true,
      "motion_limits": true,
      "software_position_limits": true,
      "csp_trajectory_feedback": false,
      "trajectory_commands": false
    },
    "trajectory": {
      "active": false,
      "state": "idle",
      "axes": [],
      "segment": 0,
      "time_from_start": 0.0,
      "points": [],
      "start_time": null,
      "message": ""
    },
    "homing": {
      "active": false,
      "state": "idle",
      "axes": [],
      "start_time": null,
      "message": "",
      "per_axis": []
    },
    "device_diagnostics": [],
    "diagnostic_status": {
      "level": "normal",
      "statuses": []
    },
    "command_authority": {
      "owner": null,
      "owned_by_this_client": false,
      "available": true
    }
  }
}
```

`motion_limits`, `profile_settings`, `software_position_limits`는 축별 값이 flat array로 전달된다.

```text
motion_limits per axis:
  [positive_velocity_limit, negative_velocity_limit, max_acceleration, max_deceleration]

profile_settings per axis:
  [profile_velocity, profile_acceleration, profile_deceleration, profile_jerk]

software_position_limits per axis:
  [negative_limit, positive_limit]
```

`profile_velocity`는 `0x6081`이 RxPDO에 포함된 PDO configuration에서는 device SDO readback 값만을
의미하지 않는다. 이 경우 Motion Server는 `system/axis/profile` 요청 시 `0x6081` SDO write와
RxPDO `profile_velocity` command value 갱신을 함께 수행하며, status의 `profile_settings[0]`은
앞으로 cyclic PDO로 송신할 effective profile velocity default를 표시한다.

### system/axis/status

특정 축의 full snapshot을 요청한다.

```json
{"cmd": "system/axis/status", "axis": 0}
```

응답은 `system/axes/status`에서 해당 축에 해당하는 값을 scalar 형태로 제공한다.
`data.motion_idle`은 요청한 축의 정지·운전 상태를 나타내는 단일 boolean이다.

```json
{
  "type": "system/axis/status",
  "result": "success",
  "data": {
    "axis": 0,
    "target_position": 0.0,
    "actual_position": 0.0,
    "actual_velocity": 0.0,
    "command_position": 0.0,
    "command_velocity": 0.0,
    "statusword": 64,
    "motion_idle": true,
    "mode_display": 1,
    "motion_mode": "pp",
    "server_mode": "basic",
    "position_counts_per_unit": 1.0,
    "axis_position_counts_per_unit": 1.0,
    "motion_limits": [
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "profile_settings": [
      0.0,
      0.0,
      0.0,
      0.0
    ],
    "software_position_limits": [
      0.0,
      0.0
    ],
    "axis_metadata": {},
    "user_position_unit": null,
    "converting_unit_exponents": null,
    "trajectory": {
      "active": false,
      "state": "idle",
      "axes": [],
      "segment": 0,
      "time_from_start": 0.0,
      "points": [],
      "start_time": null,
      "message": "",
      "axis": 0
    },
    "homing": {
      "active": false,
      "state": "idle",
      "axes": [],
      "start_time": null,
      "message": "",
      "per_axis": {},
      "axis": 0
    },
    "device_diagnostics": {},
    "diagnostic_status": {
      "level": "normal",
      "statuses": []
    },
    "capabilities": {
      "position_loop_gain": true,
      "profile_settings": true,
      "motion_limits": true,
      "software_position_limits": true,
      "csp_trajectory_feedback": false,
      "trajectory_commands": false
    },
    "command_authority": {
      "owner": null,
      "owned_by_this_client": false,
      "available": true
    }
  }
}
```

### system/server/status

Motion Server 프로세스 상태 요약을 요청한다. 응답에는 server mode, 초기화 상태, runtime state, cycle time과 Diagnostic 상태가 포함된다. 축 수는 system/bus/status 또는 축 feedback 배열에서 확인한다.

```json
{"cmd": "system/server/status"}
```

### system/bus/status

EtherCAT bus 상태 요약을 요청한다. 응답에는 device count, axis count, WKC, expected WKC, statusword 요약 등이 포함된다.

```json
{"cmd": "system/bus/status"}
```

## Axis Commands

단일 축 명령은 모두 `axis` 필드를 사용한다.

```text
system/axis/status
system/axis/enable
system/axis/disable
system/axis/fault_reset
system/axis/restart
system/axis/home
system/axis/stop
system/axis/move_abs
system/axis/move_rel
system/axis/move_vel
system/axis/jog_start
system/axis/jog_stop
system/axis/profile
system/axis/motion_limits
system/axis/software_position_limits
system/axis/mode
system/axis/manualCW
system/axis/param_read
system/axis/param_write
system/axis/param_save
system/axis/param_catalog
```

Examples:

```json
{"cmd": "system/axis/enable", "axis": 0}
{"cmd": "system/axis/disable", "axis": 0}
{"cmd": "system/axis/fault_reset", "axis": 0}
{"cmd": "system/axis/home", "axis": 0}
{"cmd": "system/axis/stop", "axis": 0}
{"cmd": "system/axis/mode", "axis": 0, "mode": "pp"}
```

Enable과 Disable은 지령을 PDO로 송신한 뒤 새 유효 Statusword에서 대상 축의
Servo On 또는 Servo Off가 확인되면 Success를 반환한다. 다축 요청에서 일부 축만
확인되면 `PARTIAL_FAILURE`로 대상을 구분한다. Disable의 Success는 Servo Off를 확인하며,
정지 여부는 별도의 공통 정지 판정을 따른다. 기본적으로 최소 50 ms 동안 서로 다른 유효 PDO
3개 이상에서 실제 속도(`0x606C`)의 절댓값이 매번 2 이하이고, 실제 위치(`0x6064`)의
최댓값과 최솟값 차이가 5 이하여야 한다. 두 허용치는 원시 PDO 값 기준이다.

PV와 CSP에서만 관측 구간 내내 해당 모드의 속도 지령이 0인지 추가로 확인한다.
PV는 Target Velocity(`0x60FF`), CSP는 궤적 생성기의 지령 속도를 확인한다.
CSP에서 Velocity Offset(`0x60B1`)을 사용하면 이 값도 0이어야 한다.
PP·Jog·Homing에서는 속도 지령을 검사하지 않는다.

메인 `.env` 또는 Windows 패키지의 `config.txt`에서 전축에 적용할 값을 설정한다.
관측 시간은 초 단위이고, 두 허용치는 0 이상의 정수다. PV·CSP의 속도 지령 0 조건은 고정이다.

```ini
MOTION_SERVER_STANDSTILL_WINDOW=0.05
MOTION_SERVER_STANDSTILL_POSITION_TOLERANCE=5
MOTION_SERVER_STANDSTILL_VELOCITY_TOLERANCE=2
```

PP 위치 이동, Homing 시작 및 모드 변경은 유효한 PDO의 실제 속도·위치로 대상 축의
정지가 확인되고 진행 중인 지령이 없을 때 접수한다. PP의 접수 보호는 목표 도달과 정지가
확인되면 해제한다.

먼저 각 대상 축에 `system/axis/mode`(`mode: "pv"`)를 보내 실제 Mode Display
(`0x6061=3`) 확인을 뜻하는 Success를 기다린다. 단축·다축 `move_vel`은 서버 모드,
PDO 출력 모드, 유효한 Mode Display가 모두 PV인 대상에 속도 지령을 적용한다.
속도 0을 포함해 한 축이라도 PV가 미확인인 경우 전체 요청을 `INVALID_STATE`
(`pv_mode_unconfirmed`)로 거부한다.

확인된 PV에서는 운전 중에도 0을 포함해 속도를 갱신할 수 있다. 대상마다 제어권,
Servo On, Fault, 유효 PDO와 속도 한계를 확인한다. 명시적 `stop` 후에는 새 PDO에서
실제 정지가 확인될 때까지 기다린다. `move_vel`의 Success는 해당 속도 벡터의 PDO 송신
확인 시점에 반환한다. 같은 축에 앞 요청의 송신 확인이나 모드 전환이 진행 중이면
`OPERATION_CONFLICT`이며, 앞 요청의 응답 후 갱신한다.
([TD-057](tasks/td/TD-057-explicit-pv-mode-selection.md),
[TD-055](tasks/td/TD-055-axis-standstill-motion-state.md))

Homing은 대상 축이 이미 Operation Enabled인 상태에서 요청한다. 서버는 대상 축의
잔여 Start=0을 먼저 전송하고 Homing 모드를 요청한다. 모든 대상 축의 실제
Mode display(0x6061)=6을 확인한 뒤 Halt=0/Start=0 주기를 전달하고 새 Start
상승 에지를 보낸다. 자동 Enable/Fault Reset은 수행하지 않는다.

모드 확인은 최대 2초 동안 비동기로 대기한다. 이때 Homing 상태는 `starting`이며
PDO·Feedback·Heartbeat 및 다른 TCP 요청 처리는 계속된다. Start 전송 후 `running`으로
전환하고 원래 request_id의 Success를 반환한다. 시작 절차가 기한을 넘기면 `TIMEOUT`으로
실패하며 Start=0/Halt=1을 유지하고 원래 요청 모드로 복원한다. 이전 운전을 자동 재개하지 않는다.

정상 진행 중에는 Start(B4)=1을 유지한다. `running` 진입 후 50 ms부터 유효한 Homing 모드
피드백에서 Statusword의 B13(Homing error)=0, B12(Homing attained)=1, B10(Target reached)=1을
확인한다. 오류는 50 ms 유예 없이 처리한다. 종료 조건을 만족하면 Homing 모드에서 B4=0 송신을
확인한 후 이전 운전 모드를 요청한다. 실제 Mode Display까지 복원되면 상태 조회에서
`homing.state=complete`로 표시한다. B15(Referenced)는 축의 원점 참조 유효성을 나타내며
재Homing 중 B15가 잠시 꺼지는 구간을 관측할 필요는 없다. 위치 지령의 참조 조건은 그대로 유지한다.

준비/실행 중 Home 재요청은 `OPERATION_CONFLICT`로 거부한다. 서버가 하나의 Homing
작업을 관리하므로 다른 축을 지정한 재요청도 최초 대상 축·복귀 모드를 덮어쓰지 않는다.
Stop·Disable·Drive Fault·권한 상실·연결 종료·Bus 복구 이후에는 대기하던 요청이
뒤늦게 Start를 전송하지 않는다. 정상 완료 시 최초 PP/PV 등 운전 모드로 복귀한다.
([TD-049](tasks/td/TD-049-homing-halt-clear.md),
[TD-051](tasks/td/TD-051-homing-mode-confirmation.md),
[TD-061](tasks/td/TD-061-homing-statusword-mode-restore.md))


절대 위치 이동:

```json
{"cmd": "system/axis/move_abs", "axis": 0, "position": 50.0, "profile_velocity": 10.0}
```

상대 위치 이동:

```json
{"cmd": "system/axis/move_rel", "axis": 0, "distance": 10.0, "profile_velocity": 10.0}
```

PP의 `move_abs`·`move_rel` Success는 드라이브의 새 목표 접수 확인을 뜻한다.
목표 도달은 기존 Feedback을 사용한다.

PP 시작 시 속도(`0x6081:00`), 가속도(`0x6083:00`), 감속도(`0x6084:00`)는 **드라이브에
적용할 정수값이 각각 1 이상**이어야 한다. 작은 양수도 단위 변환 후 0이 되면 거부된다.
속도 인자를 생략하면 다음 RxPDO로 보낼 속도를 사용한다. 초기 속도가 0이면 이동 요청에
`profile_velocity`를 지정하거나 먼저 `system/axis/profile`로 설정한다.

- 요청 속도가 유효하지 않으면 `INVALID_ARGUMENT`, 기존 속도나 가감속이 0이거나 확인되지
  않았으면 `INVALID_STATE`를 반환한다. 원인은 각각 `failure.details.reason` 또는
  `failure.details.state`에서 확인한다.
- `failure.details.operation_context`에 축 번호(`axis`), 항목(`field`), OD(`index`, `subindex`)를 담는다.
  양수 조건 위반 시 `raw_value`에 비교한 값을 담고, 미확인 값은 `null`로 표시한다.
  예를 들어 축 1의 감속도가 0이면 `axis=1`, `field=profile_deceleration`, `index=24708`,
  `subindex=0`, `raw_value=0`이다.
- 해당 축의 프로파일 쓰기 처리 중에는 `OPERATION_CONFLICT`를 반환한다. 설정 응답을 확인한 뒤 이동을 요청한다.

PP는 접수 전에 최종 목표 위치를 축별 Software Position Limit과 비교한다.
상대 이동은 현재 위치에 이동량을 더한 값을 검사한다. 하한과 상한은 허용한다.
한 축이라도 범위를 벗어나면 요청 전체가 `LIMIT_VIOLATION`으로 실패하며 다른 축도 이동을 시작하지 않는다.
`failure.details.field`에는 축 번호와 `target_position`이, `value`·`minimum`·`maximum`에는
해당 축의 목표·하한·상한이 드라이브 단위(count)로 담긴다.

속도 이동 전 모드 전환을 요청하고 Success를 기다린다.

```json
{"cmd": "system/axis/mode", "axis": 0, "mode": "pv"}
```

속도 이동:

```json
{"cmd": "system/axis/move_vel", "axis": 0, "velocity": 30.0}
```

`velocity` 단위는 축 설정에 따라 결정된다. Linear axis는 `mm/s`, rotary axis는 `deg/s`를 사용한다.
`move_vel`은 linear/rotary 모두에서 사용할 수 있으며, command authority, axis enabled/fault 상태,
motion limit, software limit와 timeout safety 계약을 따른다. Success는 유효한 PDO로
목표 속도 지령을 송신했음을 뜻하며 실제 속도는 Feedback에서 확인한다.

Jog:

```json
{"cmd": "system/axis/jog_start", "axis": 0, "direction": "positive", "speed": "slow"}
{"cmd": "system/axis/jog_stop", "axis": 0}
```

운전 중 Jog 진입과 Jog Stop 후 이전 모드 복원은 RxPDO의 `mode_of_operation`(0x6060:00)을
변경하여 전달하며, 해당 OD에 SDO를 중복 쓰지 않는다. 모드별 필수 PDO 필드가 없으면 거부한다.
진입·정지·복원은 정상 cyclic 안의 상태 전이로 진행하여 TCP/Heartbeat 처리를 막지 않는다.
다른 모드에서 Jog로 들어가려면 공통 정지 판정을 통과하고 진행 중인 지령이 없어야 한다.
`jog_start` Success는 0x6061로 Jog 모드를 확인하고 운전 지령을 전송한 결과이며 목표 속도 도달을 뜻하지 않는다.
`jog_stop`은 정지 지령 송신 이후 실제 속도와 위치로 정지를 확인하고 이전 모드를 요청한다.
이전 모드와 그 모드에서의 새 정지 증거가 모두 확인되면 Success를 반환한다.
Jog 모드 진입 확인은 100 ms, 이전 모드 복원 확인은 250 ms까지 기다린다.
정지 중 감속 진행이 100 ms 이상 확인되지 않으면 `TIMEOUT` Fail이다. 실제 속도가 처음 허용 범위에 들어오면 설정한 정지 관측 시간을 추가한다.
시간 초과 시 정지 지령은 유지하며 자동 Disable/Enable/Fault Reset은 하지 않는다.

Start 준비 중 Stop은 미실행 Start를 취소한다. Stop/복원 중 Start와 진입 준비 중 추가 Start는
`OPERATION_CONFLICT` Fail이며 보관·자동 재실행하지 않는다. 완료 후 버튼을 다시 눌러야 한다.
중복 Stop은 기존 절차의 결과를 공유한다. client는 Start 응답 대기와 무관하게 버튼 해제 시 Stop을 보내야 한다.

Profile:

```json
{
  "cmd": "system/axis/profile",
  "axis": 0,
  "profile_velocity": 100.0,
  "profile_acceleration": 1000.0,
  "profile_deceleration": 1000.0,
  "profile_jerk": 0.0
}
```

> **구버전 CMMT-AS 호환성**
> Motion Server는 PP Profile Jerk를 `0x60A4:01`로만 읽고 쓴다.
> `0x60A4:00`에 Jerk 값을 제공하는 구버전 CMMT-AS에서는 이 기능을 지원하지 않는다.
> `0x60A4:01`이 없는 경우 읽은 속도·가속도·감속도는 유지하고 Jerk만 0으로 표시한다.
> 이 장치의 `system/axis/profile` 요청에서는 `profile_jerk`를 생략한다. Jerk 쓰기 실패는 그대로 반환한다.

Motion limits:

```json
{
  "cmd": "system/axis/motion_limits",
  "axis": 0,
  "positive_velocity_limit": 100.0,
  "negative_velocity_limit": -100.0,
  "max_acceleration": 1000.0,
  "max_deceleration": 1000.0
}
```

Software position limits:

```json
{
  "cmd": "system/axis/software_position_limits",
  "axis": 0,
  "negative_limit": -100.0,
  "positive_limit": 100.0
}
```

축 상태 조회와 PP는 서버가 보관한 `0x607D:01` 하한과 `0x607D:02` 상한을 함께 사용한다.
기동 시 두 값을 읽지 못하면 기존 대체 범위인 **±1,000,000 count**를 적용하고 해당 범위에서 PP를 허용한다.
이 범위는 실제 장치의 한계와 다를 수 있다. 외부 도구에서 값을 바꿨다면 두 항목을
`system/axis/param_read`로 각각 `int32`로 읽어 갱신한다. 이동 요청마다 장치를 다시 읽지 않는다.

같은 축의 한계 변경과 PP 접수 확인이 겹치면 나중 요청은 `OPERATION_CONFLICT`로 실패한다.
쓰기 결과를 확인하지 못한 경우 상태 조회에는 마지막 값이 남을 수 있다. 값이 확인되지 않았거나
하한이 상한보다 크면 해당 축을 포함한 PP 요청은 `INVALID_STATE`로 실패한다.
두 한계를 정상적으로 다시 읽거나 설정한 후 재시도한다.

Parameter read/write/save:

```json
{
  "cmd": "system/axis/param_read",
  "axis": 0,
  "index": 24641,
  "subindex": 0,
  "data_type": "uint16"
}
```

```json
{
  "cmd": "system/axis/param_write",
  "axis": 0,
  "index": 24705,
  "subindex": 0,
  "data_type": "uint32",
  "value": 1000
}
```

```json
{"cmd": "system/axis/param_save", "axis": 0}
```

CMMT 저장은 비동기 완료 응답이다. 장치 메서드가 성공적으로 끝나고 준비 상태로
초기화된 뒤 다음 result를 반환한다. 기다리는 동안 다른 요청과 Feedback 처리는 계속된다.

```json
{"axis": 0, "result": {"status": 0, "return_code": 0, "return_value": 1}}
```

`status=0`은 최종 ready 상태이며, 저장 중/원본 완료 상태를 그대로 반환하는 값이 아니다.
서버는 내부적으로 완료 Status=2, Return code=0, Return value=1을 확인한다.
같은 축의 진행 중 중복 저장은 `OPERATION_CONFLICT`로 거부한다.
저장 대기 제한은 10초, 저장 전/후 ready 복귀 대기는 각각 2초다.

실패 상세의 선택형 `operation_context`는 단계(`stage`), 마지막 메서드 상태(`method_status`),
확인한 원본 저장 결과(`store_result`)를 제공한다.
예를 들어 `stage=reset_after`, `store_result={status:2, return_code:0, return_value:1}`이면
저장은 성공했고 이후 초기화가 실패한 것이다. 저장 실패와 초기화 실패가 함께 발생하면
최초 failure를 유지하고 `cleanup_failure`로 후처리 오류를 덧붙인다.
timeout/연결 종료 시 이미 시작한 장치 저장을 취소하거나 자동 재시도하지 않는다.
실제 저장 여부가 불명확한 실패를 무조건 재저장하는 것으로 처리하지 않는다.

`system/axis/restart`는 같은 Bus의 전축에서 Servo Off와 공통 정지가 모두 확인됐을 때
접수한다. 조건을 충족하지 않으면 Fail을 반환한다. 장치 재발견, process image 재구성 및
parameter refresh 이후에 응답하며, 기존 TD-047 축 준비 전이를 적용한다.
동기 Bus 복구 중 TCP 연결이 끊길 수 있다. 재연결한 뒤 server/bus status에서
복구 결과를 확인하고 필요한 제어권과 Enable을 명시적으로 요청한다.
`system/axis/manualCW`는 Advanced mode에서만 사용하는 수동 Control Word 명령이다.

## Axes Commands

다축 명령은 모두 `axes` 배열을 사용한다.

```text
system/axes/status
system/axes/enable
system/axes/disable
system/axes/fault_reset
system/axes/stop
system/axes/move_abs
system/axes/move_rel
system/axes/move_vel
system/axes/trajectory
system/axes/trajectory_stop
```

Examples:

```json
{"cmd": "system/axes/enable", "axes": [0, 1, 2]}
{"cmd": "system/axes/disable", "axes": [0, 1, 2]}
{"cmd": "system/axes/fault_reset", "axes": [0, 1, 2]}
{"cmd": "system/axes/stop", "axes": [0, 1, 2]}
```

다축 절대 위치 이동:

`positions`, `distances`, `profile_velocities`는 요청의 `axes` 순서에 맞춘다. 예를 들어 `axes=[1, 0]`이면
첫 번째 값은 축 1에, 두 번째 값은 축 0에 적용된다.
공통 속도는 `profile_velocity`로 지정한다. 어느 한 PP 축이라도 프로파일 검사를 통과하지 못하면
요청 전체를 거부한다. 다른 축도 새 속도와 목표를 적용하지 않으며 B4를 올리지 않는다.

```json
{
  "cmd": "system/axes/move_abs",
  "axes": [0, 1],
  "positions": [50.0, 20.0],
  "profile_velocities": [10.0, 5.0]
}
```

다축 상대 위치 이동:

```json
{
  "cmd": "system/axes/move_rel",
  "axes": [0, 1],
  "distances": [10.0, -5.0],
  "profile_velocity": 10.0
}
```

다축 속도 이동은 각 대상 축의 `system/axis/mode` Success 확인 후 요청한다.

```json
{
  "cmd": "system/axes/move_vel",
  "axes": [0, 1],
  "velocities": [30.0, -20.0]
}
```

각 `velocities` 값의 단위는 해당 axis metadata를 따른다. Linear axis는 `mm/s`, rotary axis는
`deg/s`이며, linear/rotary가 섞인 다축 velocity command도 하나의 요청으로 사용할 수 있다.

Trajectory 명령은 Advanced mode 전용이다.

## IO Commands

I/O namespace는 CPX-AP-I 같은 I/O 장치를 위한 영역이다.
주기 모니터링은 `system/feedback`의 `io` 블록을 사용한다.
`system/io/status`와 `system/io/input_read`는 panel 초기화, 수동 refresh, full snapshot 요청처럼 단발성 조회가 필요할 때 사용한다.
`output_write`는 출력 process image를 변경한다.

```text
system/io/status
system/io/input_read
system/io/output_write
system/io/reset
system/io/restart
system/io/param_read
system/io/param_write
system/io/param_storage
system/io/ethercat/param_catalog
system/io/iol/param_catalog
system/io/ap/param_read
system/io/ap/param_write
system/io/iol/param_read
system/io/iol/param_write
```

`system/io/ethercat/param_catalog`는 CPX-AP-I-EC 본체 EtherCAT OD catalog를 반환한다.
AP module별 parameter catalog는 이 API에 섞지 않고 `system/io/ap/param_catalog`에서 별도로
다룬다. 따라서 `system/io/ethercat/param_catalog`는 `module` 또는 `slot` 입력을 사용하지 않는다.
응답의 `scope`는 `station`이고, 각 object에는 `station`, `identity`, `diagnosis`, `sync`,
`pdo_mapping` 같은 `group`이 포함된다.

`system/io/reset`은 선택한 I/O device의 Fault acknowledge/clear 또는 device reset sequence 용도다.
장치 profile이 해당 sequence를 지원하지 않으면 `UNSUPPORTED_OPERATION` Fail response를 반환한다.
CPX-AP-I-EC는 현재 reset sequence를 지원하지 않는다.

`system/io/restart`는 선택한 I/O device의 restart sequence 용도다. 장치 profile이 해당 sequence를
지원하지 않으면 `UNSUPPORTED_OPERATION` Fail response를 반환한다. CPX-AP-I-EC는 현재 restart
sequence를 지원하지 않는다.

`system/io/param_storage`는 선택한 I/O device의 parameter 저장 대상을 설정한다.
CPX-AP-I-EC는 `0x27F1:01 Mode`를 사용하며, `mode="volatile"`은 `0`,
`mode="non_volatile"`은 `1`을 쓴다. `Mode=2` factory reset은 이 API에서 사용하지 않는다.
별도 저장 결과 확인 readback은 수행하지 않으며, write가 성공하면 명령 성공으로 처리한다.
이 명령은 현재 parameter snapshot을 Motion Server의 Persistent Parameter Store에 저장하지 않는다.

```json
{"cmd": "system/io/param_storage", "io": "io0", "mode": "non_volatile"}
```

### IO-Link Input Decoding (RF-015)

`system/feedback.io.devices[]`, `system/io/status.devices[]`, `system/io/input_read`의
`modules[].inputs.io_link_channels[]`는 다음 형태이다. `output_write` 응답의 input도 동일하다.

```json
{
  "port": 0,
  "data": "3f800000c00000003f000000000000004080000040a0000041d6666600800000",
  "qualifier": 160,
  "decode_status": "ok",
  "decoded": {
    "profile": 1,
    "profile_name": "Vibration Velocity",
    "values": [
      {"subindex": 1, "name": "PD v-RMS X", "value": 1.0, "unit": "mm/s"}
    ],
    "status_bits": [
      {"subindex": 16, "bit_offset": 23, "name": "Severity Zone A", "active": true}
    ]
  }
}
```

위 예시는 values/status_bits를 축약했다. 실제 응답은 inactive bit도 포함한 전체 지원 field를 제공한다.
`profile`은 설정의 숫자 Condition value이며 무조건부 profile은 null이다. scalar subindex는 0,
RecordItem은 IODD subindex를 사용한다. field 식별에는 IO id/module slot/port/subindex를 조합한다.

| decode_status | 의미 |
|---|---|
| `ok` | 선택된 profile의 기본 숫자/Boolean/flat Record 디코딩 성공 |
| `not_configured` | 해당 포트에 IODD binding 없음 |
| `unsupported` | 지원하지 않는 datatype/구조 또는 해석할 수 없는 metadata |
| `invalid_data` | 공통 process-data 무효, qualifier 무효/누락, 길이 부족 또는 비정상 float |

`ok`가 아니면 decoded는 null이고 raw/qualifier는 유지된다. 미설정 포트는 데이터 유효성과 관계없이
not_configured이다. 설정된 포트는 데이터 유효성 검사 후 지원 여부를 판정한다.
CPX PQ(bit7), DevCom(bit5)가 모두 1이어야 유효하며 DevErr(bit6)만으로 무효화하지 않는다.
qualifier byte 자체가 없으면 null이다. Bus 단절 시에는 stale 값이 정상 측정값으로 제공되지 않는다.

raw `data`는 variant padding을 포함하지만 decoder는 IODD 유효 길이만 사용한다.
`inputs.io_link` module raw는 유지하며 별도 `inputs.io_link_qualifiers` 배열은 제거했다.
outputs의 `io_link_channels`는 기존 port/data 형식 그대로이다.
단위는 확인된 표에 없으면 null이며 값은 반올림하지 않는다. 타입/단위 지원 범위는
[RF-015](tasks/rf/RF-015-io-link-feedback-decoding.md)를 참조한다.

### Virtual I/O Simulation

Virtual CPX 입력 주입은 일반 I/O 명령과 분리된 개발·시험용 namespace를 사용한다.

```text
system/simulation/io/input_write
system/simulation/io/input_reset
```

`.env`에서 mock backend를 선택한 경우에만 사용할 수 있다.

```env
MOTION_SERVER_BACKEND=mock
```

이 명령은 command authority를 요구하지 않는다. 설정한 값은 다음 PDO cycle부터 기존
`system/feedback`, `system/io/status`, `system/io/input_read`에 반영된다.

Digital Input:

```json
{
  "cmd": "system/simulation/io/input_write",
  "io": "io0",
  "slot": 2,
  "kind": "digital",
  "channel": 0,
  "value": true
}
```

Analog Input:

```json
{
  "cmd": "system/simulation/io/input_write",
  "io": "io0",
  "slot": 4,
  "kind": "analog",
  "channel": 0,
  "value": 1234
}
```

IO-Link Input Process Data는 module 전체 raw payload로 지정한다.

```json
{
  "cmd": "system/simulation/io/input_write",
  "io": "io0",
  "slot": 5,
  "kind": "io_link",
  "payload": "0001020304050607"
}
```

현재 입력 상태 조회는 일반 I/O API인 `system/io/input_read`를 사용한다. mock backend에서는
Virtual CPX에 주입된 입력 상태가, real backend에서는 실제 장치 입력 상태가 반환된다.

Module 또는 station 입력 초기화:

```json
{"cmd": "system/simulation/io/input_reset", "io": "io0", "slot": 2}
{"cmd": "system/simulation/io/input_reset", "io": "io0"}
```

입력은 client 연결이 끊겨도 유지되며 reset, bus reconnect 또는 server restart 시 기본값으로
초기화된다. `pysoem` backend에서는 `UNSUPPORTED_OPERATION` Failure를 반환한다.

I/O SDO parameter access는 `axis`가 아니라 `io` selector를 사용한다.
`io`는 `MOTION_SERVER_BUS`에서 선언한 I/O id 또는 I/O index다.

```json
{
  "cmd": "system/io/param_read",
  "io": "io0",
  "index": 4096,
  "subindex": 0,
  "data_type": "uint32"
}
```

```json
{
  "cmd": "system/io/param_write",
  "io": "io0",
  "index": 32768,
  "subindex": 1,
  "data_type": "uint16",
  "value": 1
}
```

축 OD catalog는 `system/axis/param_catalog`에 `axis`를 지정해 조회한다.

```json
{"cmd": "system/axis/param_catalog", "axis": 0}
```

### CPX-AP Module Parameters

CPX-AP-I-EC station의 AP module parameter는 일반 I/O SDO 명령 대신 AP 전용 명령을 사용한다.

```text
system/io/ap/param_read
system/io/ap/param_write
```

AP parameter access는 CPX-AP-I-EC의 `0x27F0 AP Parameter Access`
object를 통해 수행된다. 사용자는 EtherCAT OD subindex를 직접 다루지 않고
`module`, `parameter_id`, `instance`, `length`를 지정한다.
`module`은 Motion Server의 public module 번호다. `module=0`은
CPX-AP-I-EC base/interface module이고, `module=1..N`은
`MOTION_SERVER_IO_<id>_MODULES`에서 선언한 AP module 번호다.
Motion Server는 이 번호를 장치의 `0x27F0:02 Module` 필드에 맞게
내부 변환한다.

```json
{
  "cmd": "system/io/ap/param_read",
  "io": "io0",
  "module": 1,
  "parameter_id": 1,
  "instance": 0,
  "length": 1,
  "data_type": "uint8"
}
```

```json
{
  "cmd": "system/io/ap/param_write",
  "io": "io0",
  "module": 1,
  "parameter_id": 1,
  "instance": 0,
  "data_type": "uint8",
  "value": 1
}
```

응답에는 내부 access object index `0x27F0`과 AP parameter 정보가 포함된다.

```json
{
  "type": "system/io/ap/param_read",
  "result": "success",
  "data": {
    "io": "io0",
    "object_index": "0x27F0",
    "module": 1,
    "parameter_id": 1,
    "parameter_id_hex": "0x00000001",
    "instance": 0,
    "data_type": "uint8",
    "status": 0,
    "length": 1,
    "data": "01",
    "value": 1,
    "ap_access_module": 2
  }
}
```

### IO-Link Parameters

IO-Link device catalog와 process-data decoding은 `system/io/iol/*` namespace를 사용한다.

```text
system/io/iol/param_catalog
system/io/iol/param_read
system/io/iol/param_write
```

`system/io/iol/param_catalog`는 설정된 IODD binding과 해당 IO-Link port의 parameter catalog를
반환한다. 응답의 `object_index`는 CPX-AP-I-EC firmware별 module index stride를 반영한 내부
ISDU Access object다. 예를 들어 `MOTION_SERVER_IO_io0_MODULE_PDO_INDEX_STRIDE=0x0010`이고
IOL module이 slot 1이면 `object_index`는 `0x2011`이다.

`system/io/iol/param_read`와 `system/io/iol/param_write`는 이 ISDU Access object를 통해 실행된다.
사용자는 EtherCAT OD subindex를 직접 다루지 않고 `module`, `port`, IO-Link `index/subindex`,
`data_type`, `length/value`를 지정한다.

```json
{
  "cmd": "system/io/iol/param_read",
  "io": "io0",
  "module": 1,
  "port": 1,
  "index": 81,
  "subindex": 0,
  "length": 1,
  "data_type": "uint8"
}
```

대표 응답:

```json
{
  "type": "system/io/iol/param_read",
  "result": "success",
  "data": {
    "io": "io0",
    "object_index": "0x2011",
    "module": 1,
    "port": 1,
    "index": 81,
    "index_hex": "0x0051",
    "subindex": 0,
    "subindex_hex": "0x00",
    "data_type": "uint8",
    "status": 0,
    "length": 1,
    "data": "01",
    "value": 1
  }
}
```

ISDU parameter는 IODD catalog에 선언된 access 권한과 subindex 범위 안에서만 허용한다.

## Server and Bus Management

Server와 Bus의 Fault 처리 및 recovery 명령은 다음과 같다.

```text
system/server/fault_reset
system/server/restart
system/bus/fault_reset
system/bus/reconnect
```

Bus reconnect는 현재 runtime과 TCP client를 유지하며 transport/process image/parameter refresh를
동기 수행한다. Server restart는 PID를 유지하며 설정을 다시 읽고 Diagnostic/runtime/listener를 새로 만든다.
기존 TCP 연결과 제어권은 해제되며 자동 복원하지 않는다. Success는 요청 수락이며 재접속 후
`system/server/status`로 초기화 결과를 확인한다. 저장 접수 건은 완료 후 정리하지만 자동 저장은 하지 않는다.
프로그램 업데이트 적용에는 외부 프로세스 재시작이 필요하다. Bus reconnect는 `initialization_error`,
`bus_disconnected`, `fault` 상태에서만 허용되고 `normal` 상태에서는 거부된다. 별도 recovery
worker가 없으므로 reconnect가 완료될 때까지 status/stop을 포함한 다른 API 요청 처리는
일시 정지하지만 기존 TCP socket과 command authority는 유지된다. Parameter refresh는 PRE-OP에서
완료하며 OP 진입 후 expected WKC가 3회 연속 확인되어야 Success를 반환한다.

## Rejection Response

명령이 거부되면 일반적으로 다음 형식의 응답을 받는다.

```json
{
  "type": "system/axis/move_abs",
  "result": "fail",
  "failure": {
    "code": "AUTHORITY_REQUIRED",
    "message": "Command authority is required."
  }
}
```

자주 보는 reason:

```text
authority_required   아무 client도 authority를 갖고 있지 않음
authority_busy       다른 client가 authority를 갖고 있음
```

일부 validation error는 `reason` 없이 `message`만 포함할 수 있다.

## Recommended Basic Flow

가장 단순한 위치 이동 flow:

```text
1. TCP connect
2. system/axes/status 확인
3. system/authority/request
4. system/axis/fault_reset 필요 시 수행
5. system/axis/enable
6. system/axis/home
7. system/axis/mode -> pp
8. system/axis/profile로 PP 속도·가속도·감속도 설정
9. system/axis/move_abs
10. system/feedback 또는 system/axis/status로 상태 확인
11. system/authority/release
```

예시:

```json
{"cmd": "system/axes/status"}
{"cmd": "system/authority/request"}
{"cmd": "system/axis/enable", "axis": 0}
{"cmd": "system/axis/home", "axis": 0}
{"cmd": "system/axis/mode", "axis": 0, "mode": "pp"}
{"cmd": "system/axis/profile", "axis": 0, "profile_velocity": 100.0, "profile_acceleration": 1000.0, "profile_deceleration": 1000.0}
{"cmd": "system/axis/move_abs", "axis": 0, "position": 50.0}
{"cmd": "system/authority/release"}
```

## 상태 및 AP catalog 명령

```text
system/server/status
system/bus/status
system/io/ap/param_catalog
```

`system/io/ap/param_catalog`는 선택한 station의 AP 모듈 catalog 조회이며, EtherCAT 전체
catalog인 `system/io/ethercat/param_catalog`와 구분한다. 요청 필드는 Schema를 따른다.
