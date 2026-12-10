# TD-056 축 Fault Reset 상태 기반 처리 및 Heartbeat 단절 방지

## 현재 상태

- 등록일: 2026-12-10
- 상태: `open`
- 우선순위: 높음
- 관련: DEC-028, DEC-050, TD-037, [TD-046 Jog 상태 전이](TD-046-motion-command-standstill-admission.md),
  [TD-047 축 준비 전이](TD-047-axis-startup-recovery-preparation.md),
  [TD-051 Homing 모드 확인](TD-051-homing-mode-confirmation.md),
  [TD-053 PP 핸드셰이크](TD-053-pp-setpoint-handshake.md), TD-055.

## 문제와 확인 근거

- 2026-12-10 20:36:59 KST, DT-Demo의 Motion Server(HEAD `e006b3b`, 작업 트리 적용)에서
  실축 Z(Axis 2)는 리밋 안인 13.724 mm에서 정지해 있었다. Reset 전 Statusword는
  `0x82B3`(Fault B3=0, Warning B7=1)였다.
- 제어권을 보유한 시험 클라이언트의 `system/axis/fault_reset`(`python-44b8d7-9`) 처리가
  170.620 ms 걸렸다. 서버는 Controlword `0x0007`, Statusword `0x8233`(Warning B7=0) 및
  `AXIS_DRIVE_WARNING` 해제를 기록했다.
- 같은 요청에 시험 클라이언트는 `Motion Server Heartbeat timed out`으로 응답 수신 전에 연결을 닫았다.
  서버에는 처리 직후 `peer_eof`, 서비스 간격 171.862 ms, 마지막 Heartbeat ACK 경과 222.040 ms가
  기록됐다. 기존 owner disconnect 경로에서 Quick Stop과 제어권 회수가 실행됐다.
  재접속 조회에서 Z축 위치 13.724 mm, Warning 해제 및 제어권 반환을 확인했다.
  이번 시험의 단절 확인 범위는 시험 제어 연결이다.
- 2026-12-10 [Work Log](../../worklog.md)의 TD-053·055 실장비 항목에도 준비용 Reset 중
  Heartbeat 타임아웃이 기록되어 있다.
- 현재 `handlers/command/axis_state.py::reset_faults()`는 Controlword B7을 낮게·높게·낮게
  출력할 때 각각 2회, `0x0006` 및 `0x0007` 출력에 각각 5회씩 동기 `exchange()`를
  수행한다. 10 ms 주기에서 sleep만 약 160 ms이고, 같은 서버 루프의 TCP·Heartbeat·Feedback
  처리가 그동안 밀린다. 이 처리 시간은 직전 Heartbeat 이후 이미 경과한 시간에 더해진다.

## 수정 방향

- 단축·다축 Fault Reset의 공통 핸들러에서 Jog/Homing의 `DeferredResponse` 방식을 재사용한다.
  서버의 정상 PDO 주기로 각 축의 단계를 진행하고, 해당 출력의 실제 송신 주기와 이후의 유효한
  PDO 피드백을 연결한다. 메인 루프에서 정상 PDO·Feedback·Heartbeat·상태 조회를 계속 처리한다.
- **Reset 펄스 → 축 준비 → 종료** 순서를 유지한다. 먼저 `0x6040` B7을
  `0 → 1 → 0`으로 전송한다. 펄스 이후 축 준비 전이는 TD-047의 `0x0006` →
  Ready to Switch On(`0x0021`), `0x0007` → Switched On(`0x0023`) 순서와
  CiA 402 상태 마스크를 기준으로 한다. 전이 확인에는 해당 출력 송신 뒤의 유효한 Statusword를 사용한다.
- 기존 요청 형식과 request_id를 유지하고 접수한 요청의 최종 응답을 한 번 보낸다.
  Fault가 없는 축이나 Warning만 있는 축에도 사용자 Reset을 전송한다. 드라이브 B3/B7의
  해제 여부는 피드백으로 확인하고, 서버 내부의 축 Fault ACK와 장치의 상태를 구분한다.
  자동 Enable, 운전 재개, Reset 재시도는 추가하지 않는다.
- 대상 축의 단계가 중복 Reset이나 후속 Enable·모션에 의해 덮어쓰이지 않도록 한다.
  Stop·Disable·제어권 상실·연결 종료·버스 이상·runtime 교체 시 보류 작업을 정리한다.
  Reset 비트를 다시 올리거나 기존 정지 출력을 덮어쓰지 않으며, 지연된 피드백이 취소된 요청을
  되살리지 않도록 한다.
- 구현 전 확인할 항목은 장치별 Reset 최소 펄스 폭·전이별 제한 시간, Fault가 남아 준비가
  불가능할 때의 응답·내부 ACK 처리, 다축에서 일부 축의 전이 실패를 반환하는 방식이다.
  기존 API의 Reset 실행과 장치 Fault/Warning 해제 판정의 경계를 기준으로 정한다.

## 완료 조건

- 기존 Heartbeat 타이밍에서 단축·다축 Reset과 지연 피드백 대기 중 동일한 제어·조회 TCP
  연결이 유지되며, Heartbeat·Feedback·조회 응답과 제어권 유지 여부를 기록한다.
- Mock에서 Fault, Warning만 있는 축, 정상 축, 지연·불능·부분 실패 및 취소 경계를 검증한다.
  펄스 후에만 준비 전이를 진행하며, timeout 또는 취소 뒤 자동 재전송과 이전 운전 재개가 없음을 확인한다.
- Soft ESC에서 회귀 검증하고, 수정본 실장비에서 리밋 복귀 후 Warning만 남은 축에 Reset을
  보내 B7과 서버 진단 해제, 연결·제어권 유지 및 별도 Enable 전 Servo Off를 확인한다.

## 범위

- 운전 중 사용자 축 Fault Reset의 처리 방식과 검증을 다룬다. Server/Bus Fault Reset,
  기동·재연결 정책, Heartbeat 제한값, 공개 API 추가, Soft ESC·DT Demo 코드 변경은 제외한다.
- 현재 단계는 실장비 증거와 수정 방향 등록까지다. 구현은 대기한다.
