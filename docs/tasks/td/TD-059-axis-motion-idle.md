# TD-059 축별 motion_idle 상태 제공

- 등록일: 2026-12-16
- 상태: `complete`
- 완료일: 2026-12-17
- 우선순위: 보통
- 관련: DEC-009, DEC-033, DEC-042, [TD-055 공통 정지 판정](TD-055-axis-standstill-motion-state.md),
  [TD-057 PV 지령 접수](TD-057-explicit-pv-mode-selection.md)

## 배경

Motion Server는 축별 정지 관측 결과와 진행 중인 모션을 함께 확인한다. 기존 클라이언트는
이 판정 결과를 직접 조회할 수 없었다. 예를 들어 PP 이동 후 실제 속도가 0으로 보이더라도
정지 관측 구간이 아직 부족하거나 이전 지령의 목표 도달이 확인되지 않으면 다음 PP 명령이 거부될 수 있다.
클라이언트가 수신한 몇 개의 표본만으로 서버의 PDO 관측과 지령 처리 상태를 재현하기 어렵다.

## 응답 계약

세 메시지에 `motion_idle` 한 필드만 추가한다. 배열은 `statuswords`와 축 순서 및 길이가 같다.

| 메시지 | 필드 위치 | 형식 | 예시 |
| --- | --- | --- | --- |
| `system/feedback` | `motion_idle` | 축별 boolean 배열 | `[true, false, true]` |
| `system/axis/status` | `data.motion_idle` | 요청한 축의 boolean | `false` (축 1) |
| `system/axes/status` | `data.motion_idle` | 축별 boolean 배열 | `[true, false, true]` |

유효한 최신 PDO에서 TD-055의 정지 조건이 충족되고 해당 축에 접수 대기·진행 중인 모션이나
후속 명령을 막는 예약이 없을 때만 `true`다. 관측이 부족하거나 데이터가 무효이면 `false`다.
Bus 단절로 기존 축 배열을 유지하는 Feedback은 전 축을 `false`로 표시한다.
초기화 실패로 축 배열이 비어 있는 Feedback은 `[]`를 보낸다. 상태 조회의 기존 실패 응답은 유지한다.

`motion_idle`은 조회 시점의 축 상태다. 제어권, Servo On, Fault, 운전 모드 등은 각 명령이
기존 방식으로 검사한다. `true`만으로 특정 명령의 성공이나 직전 이동의 목표 도달을 보장하지 않는다.
클라이언트는 시퀀스에 필요한 목표 도달 조건을 별도로 확인한다.

## 구현 범위와 완료 조건

- `motion_server/control/motion_admission.py`의 `require_motion_idle()`과 같은 축별 판정을
  세 응답에서 공유한다. 조회로 예약을 해제하거나 정지 관측을 갱신하지 않는다.
- `handlers/status/feedback.py`와 `handlers/status/axis_status.py`, 관련 JSON Schema 및
  API 문서를 함께 갱신한다. 별도 `standstill` 필드나 신규 API는 추가하지 않는다.
- 동일한 상태에서 단축·다축·Feedback의 값과 축 순서가 일치하고, 한 축의 운전이 다른 축의
  `motion_idle`에 영향을 주지 않는지 확인한다.
- PP 접수 대기·이동 중 및 정지 관측 완료 전에는 `false`, 기존 목표 도달과 정지 조건을 충족해
  예약이 해제되면 `true`임을 확인한다. Stop 후 새 관측, Jog 복원, Homing, CSP, PDO 무효·복구도 검증한다.
- 명령 접수 규칙은 변경하지 않는다. 특히 확인된 PV 운전 중 `motion_idle=false`여도 기존 연속 속도 갱신을 허용한다.

## 구현 및 검증 — 2026-12-17

- 명령 접수와 조회가 같은 판정 함수를 사용한다. 조회는 정지 표본과 운전 예약을 변경하지 않는다.
  Enable·Disable의 기존 응답 형식은 유지하고 세 메시지의 JSON Schema에만 필수 필드를 추가했다.
- 내장 Mock 두 축 중 축 0만 PP로 이동시켰다. Feedback과 다축 조회는 `[false, true]`를,
  단축 조회는 각각 `false`와 `true`를 반환했다. 목표 도달과 정지 확인 후 두 축 모두 `true`가 됐다.
- PP ACK 대기, Stop 직후 재관측, Jog 정지·복원, Homing 준비, CSP 지령, PV 연속 갱신을 검증했다.
  PDO 무효·복구, Bus 단절 시 기존 축 수 유지, 초기화 실패 시 빈 배열도 확인했다.
- Windows 단위·Mock TCP 회귀 330건 통과. API 문서의 명령 57개와 JSON 예제 61개 검사에서 오류 0건.
  실장비 시험과 운영 서버 배포는 진행하지 않았다.
