# TD-056 운전 중 PDO 메인 루프의 동기 대기·통신 정리

## 현재 상태

- 등록일: 2026-12-10
- 범위 확대 및 메인 루프 책임 확정: 2026-12-11
- 상태: `complete`
- 완료일: 2026-12-16
- 우선순위: 높음
- 관련: DEC-028, DEC-050, DEC-056, DEC-057,
  [TD-025 Runtime Parameter Cache](TD-025-runtime-parameter-cache.md), TD-037·038, [TD-046 Jog 상태 전이](TD-046-motion-command-standstill-admission.md),
  [TD-047 축 준비 전이](TD-047-axis-startup-recovery-preparation.md),
  [TD-051 Homing 모드 확인](TD-051-homing-mode-confirmation.md),
  [TD-053 PP 핸드셰이크](TD-053-pp-setpoint-handshake.md), TD-055,
  [TD-058 EtherCAT SDO 자체 비동기화](TD-058-nonblocking-ethercat-sdo.md).

## 변경 전 문제와 확인 근거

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
- 변경 전 `handlers/command/axis_state.py::reset_faults()`는 Controlword B7을 낮게·높게·낮게
  출력할 때 각각 2회, `0x0006` 및 `0x0007` 출력에 각각 5회씩 동기 `exchange()`를
  수행했다. 10 ms 주기에서 sleep만 약 160 ms였고, 같은 서버 루프의 TCP·Heartbeat·Feedback
  처리가 그동안 밀렸다. 이 처리 시간은 직전 Heartbeat 이후 이미 경과한 시간에 더해진다.

## 확정한 메인 루프 책임

- 정상 PDO 송수신과 프로세스 이미지는 메인 루프와 같은 EtherCAT Master가 관리한다.
  명령은 출력 반영, 실제 송신, 이후의 유효한 피드백 확인 순서로 진행한다.
  장치 상태를 기다리는 단계는 `DeferredResponse`로 다음 정상 주기에 이어간다.
- 명령의 고정 `exchange()`, 반복 대기와 중복 통신을 정리해 PDO·Heartbeat·Feedback·상태 조회가
  계속 처리되도록 한다. timeout·취소·버스 이상·runtime 교체 시 보류 요청을 정리한다.
  같은 요청의 자동 재송신이나 이전 운전의 재개를 막는다.

### 운전 중 Bus 공통 SDO 실행 한도

- 정상 운전 중 Bus 전체에서 PDO 주기당 SDO 호출을 최대 1건 실행한다. AP·IO-Link, 축 설정,
  일반 SDO 요청 등 같은 Master를 사용하는 여러 클라이언트·장치의 작업이 한도를 공유한다.
- 읽기·쓰기·Busy 상태 확인과 다시 시도하는 통신은 각각 한 건으로 계산한다. 오류가 난
  호출도 한도를 사용하며, 재시도 가능한 접근은 다음 주기 이후에 이어간다.
- 기본값 `1`은 한 곳의 코드 상수에서 관리하고, 성능 측정에 따라 수정할 수 있게 한다.
  설정 파일·환경 변수·공개 API에는 이 값을 노출하지 않는다.
- PDO 및 기존 정지·안전 출력의 처리를 우선한다. 기동·재연결의 PRE-OP 구성 통신은 해당
  초기화·복구 절차를 따른다. 개별 SDO 호출 자체의 비동기 전송은 TD-058에서 다룬다.

### 같은 축에 겹치는 정지 출력의 우선순위

| 우선순위 | 이벤트 | 정상 PDO에 반영할 출력 |
| --- | --- | --- |
| 1 | 제어권 상실 | TCP 단절·Heartbeat timeout 등으로 제어권을 상실하면 모든 축의 보류 전이와 기존 운전 지령을 정리하고 기존 전축 Disable 경로를 적용한다. |
| 2 | Disable | 지정 축의 보류 전이와 기존 운전 지령을 정리하고 Servo Off 출력을 적용한다. |
| 3 | Stop | 지정 축에 현재 운전 모드의 정지 출력을 적용한다. 해당 주기에 Servo Off가 결정된 축은 그 상태를 유지한다. |

- 같은 정상 PDO 송신 전에 동일 축에 여러 이벤트가 도착하면 처리 순서와 상관없이 가장 높은
  이벤트의 출력이 반영된다. 서로 겹치지 않는 축에는 각 명령을 적용한다.
  예를 들어 X축 Disable과 X·Y축 Stop에서 X는 Servo Off, Y는 Stop이다.
- 정지 출력을 먼저 반영하고, 취소된 Fault Reset·Homing 등 보류 작업과 뒤늦게 도착한 피드백이
  해당 출력을 덮어쓰거나 이전 운전을 재개시키지 않도록 한다.
- 명시적 제어권 반환은 [DEC-050](../../decisions.md#dec-050-command-authority-해제-원인에-따라-stop과-quick-stop을-구분)에 따라
  전축 Stop과 정지 확인이 끝나면 해제한다. 정지 실패나 확인 timeout에는 기존 Disable 경로를 적용한다.

## 확정한 Fault Reset 상태 전이·응답·ACK

1. **펄스 전송**. 단축·다축 요청의 각 대상 축에 `0x6040` B7을 `0 → 1 → 0`으로 전송한다.
   각 단계는 정상 PDO에서 해당 출력의 송신을 확인한 뒤 진행한다. Fault가 없는 축과 Warning만
   있는 축도 명시적 Reset 대상이다.
2. **Fault 확인**. 펄스 이후 새 유효 PDO의 Statusword B3를 확인한다. Fault가 해제됐거나 없던
   축은 준비 단계로 진행한다. 확인 기한까지 B3가 1인 축은 준비 단계를 생략하고 Fault를
   Feedback에 표시한다.
3. **Servo On 전 준비**. `0x0006` 송신 후 Ready to Switch On(`0x0021`), `0x0007` 송신 후
   Switched On(`0x0023`)을 확인한다. 상태 판정은 CiA 402 마스크를 적용한다. Servo On은
   별도 Enable 명령으로 수행한다.

| 결과 | API 최종 응답 |
| --- | --- |
| 펄스 전송과 축 준비를 확인함 | `Success` |
| 펄스를 전달했고 확인 기한까지 Fault 조건이 활성임 | `Success`. 남은 Fault는 Feedback에서 확인한다. |
| Fault는 해제됐으나 준비 전이가 기한 안에 확인되지 않음 | `Fail` · `TIMEOUT`. 어느 전이에서 멈췄는지 기록한다. |
| 펄스 전송 미확인, 통신 실패 또는 안전 이벤트에 의한 취소 | 연결이 유지되면 해당 사유로 `Fail`을 보낸다. |

- 다축 요청에서는 축별 전이를 독립적으로 진행하고 원래 `request_id`에 최종 응답을 한 번
  보낸다. 일부 축의 실행이 실패하면 기존 부분 실패 응답으로 성공·실패 대상을 전달한다.
- 서버 내부 Fault ACK는 Reset 펄스 전달이 확인된 축의 활성 Fault에 적용한다. 펄스 전송
  확인 전에 취소된 축은 ACK 대상에 포함하지 않는다. ACK와 장치 조건 해제가 모두 확인되면
  기존 진단 계약에 따라 Fault가 해제된다. `fault_count`는 내부 ACK 건수를 표현한다.
- 드라이브 Warning은 `0x6041` B7을 따른다. B7이 0이면 서버의 Warning을 자동 해제한다.
  Warning만 있는 축에는 서버 내부 Fault ACK가 0건일 수 있으며, 드라이브 Reset 펄스는 별도다.
- 펄스의 최소 폭과 각 전이 기한의 수치는 기존 송신 이력 및 Mock·실장비 검증으로 확인한다.

## 확정한 Homing 전이와 TD-051 재발 방지

- TD-051은 Mode Display 확인 없이 고정 주기 뒤 Start를 올렸을 때 첫 요청을 놓치는 경우를
  재현했다. 진행 중 중복 Home은 최초 복귀 모드를 덮어쓸 수 있었다. TD-056에서는 TD-049의
  Halt 해제 순서와 TD-051의 실제 모드 확인·중복 요청 거부를 유지한다.
- 한 번 접수된 Home에서 다음 순서로 진행한다.
  1. Controlword B4(Start)=0을 정상 PDO에 먼저 송신한다.
  2. Homing 모드(`0x6060=6`)를 요청하고, 해당 송신 이후 새 유효 PDO에서 대상 전체의
     `0x6061=6`, Operation Enabled 및 Fault 없음 상태를 확인한다.
  3. B4=0을 유지하고 B8(Halt)=0을 정상 PDO로 보낸다. 송신 뒤 새 유효 PDO에서 모든 대상의
     Homing 모드와 시작 가능 상태를 다시 확인한다.
  4. B4를 한 번 올려 새 Start 상승 에지를 보낸다. Start 송신 확인 뒤 원래 요청에
     `Success`를 반환한다.
- 기존 시작 전 중립 출력과 Start 송신 확인 구간에서 사용하던 2회 PDO 교환은 정상 PDO
  주기에서 유지하는 것을 검증한다. 대기는 단계 사이에 두며 메인 루프에서 교환을 반복하지 않는다.
- 준비·실행 중 중복 Home은 `OPERATION_CONFLICT`로 거부하며 최초 복귀 모드를 유지한다.
  timeout, 기존 인터락 상실, Stop·Disable·제어권 상실로 시작이 취소된 뒤에는 뒤늦은
  Mode Display 확인으로 B4를 올릴 수 없다.
- 정상 완료는 기존 Referenced 조건과 이전 모드의 유효한 Mode Display 확인 후 `complete`로
  표시한다. 취소 시에는 정지 출력을 먼저 송신하고 이후 복원도 정지·Servo Off 상태를 보존한다.
- Windows 기준 코드의 TD-049·051 단위 및 격리 Mock TCP 시험 27건 통과(2026-12-11).
  TD-056 수정본에서도 모드 확인이 지연된 축에 Home 한 번으로 시작하고 최초 모드로 복원되는지
  검증한다. 다축 모드 대기, Stop→Home, 모드 확인 timeout과 취소 뒤 늦은 확인도 재시험한다.

## 확정한 Enable·Disable 전이와 응답

- 단축·다축 Enable·Disable의 고정 3회 PDO 교환을 정상 PDO 주기와 지연 응답으로
  바꾼다. 출력이 실제 송신된 뒤 수신한 새 유효 Statusword에 CiA 402 상태 마스크를
  적용하고 축별로 실제 전이를 판정한다.
- **Enable**은 `0x000F` 송신 뒤 `Operation Enabled`가 확인되면 성공이다.
  **Disable**은 기존 공통 경로에서 운전 지령을 정리하고 Servo Off 출력을 송신한 뒤
  `Operation Enabled`를 벗어난 것이 확인되면 성공이다.
- 단축에서 전이를 확인하지 못하면 해당 사유로 Fail을 반환한다. 다축에서는 기존 부분
  실패 응답으로 확인된 축과 미확인 축을 구분하고 원래 `request_id`로 한 번만 응답한다.
- Servo Off와 공통 정지 판정(TD-055)은 별개다. Disable 응답은 정지 확인을 기다리지
  않으며 Axis Restart의 접수 조건은 전축 Servo Off와 공통 정지 확인을 모두 요구한다.
- 같은 축에서 제어권 상실 → Disable → Stop 순의 기존 출력 우선순위를 유지한다.
  제어권 상실이나 Disable로 취소된 Enable은 뒤늦은 피드백으로 재개되지 않는다.

## 확정한 Axis Restart 접수 조건

- `system/axis/restart`는 대상 축과 같은 Bus의 나머지 전축이 새 유효 PDO에서 **Servo Off와
  공통 정지 판정(TD-055)**을 충족한 경우에만 접수한다. 진행 중인 운전 지령이 없는 상태에서
  Restart를 요청한다. 접수 전제조건이 미충족이면 즉시 `Fail`로 응답한다.
- Restart 요청의 접수 과정에서 전축 Stop 또는 Disable을 실행하거나 정지 완료를 기다리지
  않는다. 기존 기본 1초의 별도 Disable 안정화 대기를 제거한다. 공통 정지는 Restart 전에
  유효 PDO로 이미 확인돼 있어야 한다.
- 조건을 충족하면 지정한 축에만 장치 Restart를 보내고 공유 Bus는 기존 방식으로 복구한다.
  Restart 송신 전 제어권과 접수 조건을 확인한다. 실제 Bus 단절 이후의 복구·TCP 연결 처리와
  최종 API 응답은 DEC-029·056의 절차를 따른다.
- 기존 DEC-029의 **전축 자동 정리·Disable**은 이 명령의 명시적 접수 전제조건으로 대체한다.
  구현 시 해당 결정의 대체 관계, API 안내와 기존 Disable 안정화 설정을 정합화한다.

## 확정한 운전 중 장치 상태 조회 기준

- 같은 runtime의 정상 운전 중에는 최신 유효 PDO·WKC와 Bus 세션 상태를 지연 응답의 공통
  통신 상태 근거로 사용한다. 보류된 API 응답 건마다 전체 slave의 상태를 조회하는
  `read_state()` 호출을 줄인다.
- AL 상태가 실제로 필요한 장애 확인·복구 경로에서 명시적으로 조회하고 결과를 공유한다.
  같은 주기에 여러 보류 요청이 있더라도 중복 조회하지 않는다. runtime 교체·Bus 단절 시
  보류 요청 취소와 장애 검출은 유지한다.

## 확정한 AP·IO-Link Busy 처리

- 헤더·데이터 준비, Direction 쓰기, Busy 확인, 결과 읽기·캐시 갱신을 정상 PDO 주기
  사이에 나눠 진행한다. 요청 처리 중 `sleep()`으로 Busy 해제를 기다리지 않는다.
- Busy 응답이면 다음 조회 시각만 예약한다. 현재 20 ms polling 간격과 1초 Busy 제한을
  유지하며, 성공·장치 오류·timeout에 기존 API 결과를 사용한다. 완료 응답은 원래
  `request_id`에 한 번 전송한다.
- 동일 slave의 같은 접근 객체를 사용하는 요청은 직렬화한다. Busy 재조회와 SDO
  통신 오류 후 재시도를 구분한다. 재시도 가능한 접근은 이후 주기에 다시 시도하며,
  전달 결과를 알 수 없는 Direction 시작 쓰기를 자동 재전송하지 않는다.
- 개별 SDO 호출의 송신·응답 확인 분리는 [TD-058](TD-058-nonblocking-ethercat-sdo.md)의 범위다.

## 확정한 운전 중 axis/mode 처리

- `system/axis/mode`는 필요한 PDO 매핑을 확인하고 `0x6060:00`을 RxPDO로 전송한다.
  같은 OD에 쓰던 SDO를 제거한다. 명령 송신 뒤 수신한 새 유효 TxPDO의 `0x6061:00`에서
  대상 전체의 Mode Display를 확인한 뒤 기존 성공 응답을 반환한다.
- 기존 정지·제어권·Fault·타임아웃 처리와 명시적 모드 전환 로그를 유지한다.
  `move_vel`은 PV 확인 이후 속도만 처리한다.

## 확정한 기동·재연결 모드 적용

- 최초 기동은 설정에 지정된 초기 모드, Bus Reconnect 및 Axis Restart 복구는 서버가 보관한
  축별 모드를 `0x6060:00` RxPDO에 준비한다. 기동·복구에서 같은 OD에 쓰던 SDO도 제거한다.
- EtherCAT 전이 중은 Controlword를 중립 상태로 준비한다. OP 진입 뒤 실제 모드 지령을 송신한
  이후의 새 유효 TxPDO에서 `0x6061:00`이 요청 모드와 일치할 때 해당 축의 모드가 확인된
  것으로 판정한다. 기존 TD-047의 축 준비 및 명시적 Enable·Fault Reset 원칙을 유지한다.
  Bus 복구와 축 준비 결과의 구분 및 기동·복구 응답은 TD-047·DEC-029의 기존 계약을 따른다.
- PDO 매핑·동기화 설정 및 장치 파라미터 refresh 등 기존 PRE-OP SDO를 유지한다.
  실축·Soft ESC에서 `0x6060` SDO 제거 뒤 OP 및 모드 반영을 후속 검증한다.

## 확정한 축 설정 쓰기·Readback

- `set_motion_limits`, `set_profile`, `set_software_position_limits`의 OD 쓰기와
  Readback을 정상 PDO 주기 사이의 단계로 나눈다. 지연 응답은 기존 API 결과와
  `request_id`를 사용한다.
- [TD-025](TD-025-runtime-parameter-cache.md)의 실제 장치 값 기준 cache·제어 상태
  갱신을 유지한다. 일부 쓰기가 실패하면 가능한 Readback으로 실제 반영 상태를
  동기화한 뒤 원래 실패를 반환한다. Readback 실패를 요청값으로 대체하거나 성공 처리하지 않는다.
- Profile Velocity `0x6081` 매핑 구성의 SDO 쓰기와 RxPDO 값 동기화, 미매핑 구성의
  SDO 쓰기·Readback 규칙을 유지한다. 매핑 구성에서는 쓰기가 적용된 값과 RxPDO 출력이
  서로 덮어쓰지 않도록 다음 PDO 송신 전 일치시키고, 캐시에는 유효 지령값을 반영한다.

## 대상과 구현 방향

1. **Fault Reset과 공통 전송 상태 확인**. 위의 단축·다축 전이와 응답·ACK 기준을 구현한다.
   지연 응답이 여럿일 때 중복 `read_state()` 호출이 줄고 단절 검출·취소가 유지되는지 검증한다.
2. **Homing 시작·완료·이전 모드 복원**. TD-051의 Mode Display 대기는 이미 상태 기반이다.
   남은 시작·종료 교환과 복원을 정상 PDO에 연결한다. 현재 종료·복원은 2회와 축당 5회의
   고정 교환 및 SDO를 수행해 10 ms·6축 기준 sleep만 약 320 ms다. Stop·Disable·제어권
   상실 경로에서도 정지 출력이 복원보다 앞선다.
3. **AP·IO-Link Busy 대기, 모드 변경, 축 설정**. AP·IO-Link 대기와 축 설정의 쓰기·
   Readback을 주기별로 진행한다. `axis/mode` 및 기동·복구는 모드 지령을 PDO로 보내고
   새 Mode Display를 확인한다. 일반 IO 파라미터 접근과 CMMT 저장의 남은 동기 대기를
   점검한다. 개별 SDO 전송의 비동기화는 TD-058에서 다룬다.
4. **Axis Restart 접수와 Enable·Disable**. Axis Restart는 전축 Servo Off·정지를
   접수 전에 확인하고 별도 안정화 대기를 제거한다. Enable·Disable은 정상 PDO에서
   실제 출력 송신과 새 Statusword를 확인하고 축별 결과를 반환한다.

## 단계별 검증과 완료 조건

- **1차 기능 시험은 Windows 직접 실행과 내장 CMMT Mock 축**으로 한다. 전용 시험 포트,
  제어·조회 TCP 두 연결과 단축·다축 구성을 사용한다. Reset, Homing, Enable/Disable,
  Axis Restart 접수 조건과 지연·미응답·취소·부분 실패를 검증한다.
  권한 상실·Disable·Stop이 같은 주기에 겹칠 때 도착 순서를 바꿔도 최종 PDO 출력이 같은지 확인한다.
- Enable·Disable에서 이전 Statusword의 사용을 막고 지연·미확인 축과 다축 부분 실패를
  확인한다. Servo Off는 물리 정지보다 먼저 확인될 수 있으며, 이때 Axis Restart는 정지
  조건이 충족될 때까지 거부되는지 검증한다.
- 여러 클라이언트와 장치의 SDO 요청이 겹쳐도 한 주기의 Bus 공통 호출 수가 한도를
  초과하지 않는지 확인한다. Busy 상태 조회, 오류 후 재시도, 대기 중 정지 출력도 검증한다.
- 기존 Heartbeat 설정에서 TCP 연결·제어권 유지, 상태 조회와 Feedback을 확인한다.
  최대 PDO 송신 간격, Heartbeat 간격, 조회 응답 시간, Stop·Disable 접수부터 정지 PDO 첫
  송신까지의 시간을 비교하며 Windows 실시간 주기·jitter 및 CSP 성능 판정은 DEC-057을 따른다.
- Windows의 기준 커밋 `d905c6e`에서 Drive Fault 대응, Mock Homing 지연·취소 및 6축 Mock
  TCP 시험 13개를 통과했다. 전용 시험 환경은 내장 CMMT-AS 6축·포트 15056으로 준비됐다.
- CPX AP/ISDU는 가상 CPX 또는 시험용 gateway에서 Busy→성공·timeout, 같은 접근 객체의
  동시 요청, 시작 쓰기 재전송 방지, 대기 중 PDO·Heartbeat·조회 응답을 확인한다.
- `axis/mode` 및 기동·복구는 `0x6060` SDO 호출 없이 실제 RxPDO 송신 뒤 새 Mode Display를
  확인한다. 다축의 지연·불일치·취소와 기동·복구 시 기존 장치 모드와 요청 모드가 다른 경우를 검증한다.
- 축 설정은 다중 OD 쓰기 중 PDO·Heartbeat가 계속 처리되고, 부분 쓰기 실패·Readback 실패 및
  `0x6081`의 매핑 유무에 따른 TD-025 계약이 유지되는지 검증한다.
- PySOEM의 `read_state()`·SDO 지연과 실제 드라이브 전이·Warning ACK는 후속 시험에 포함한다.
  Soft ESC는 PySOEM 경로를 확인할 필요가 있을 때 사용한다.

## 작업 경계

- Server/Bus Fault Reset은 기존 진단 ACK 계약을 따른다. 구현 범위는 Motion Server이며
  명령의 공개 응답과 장치 상태 판정 사이의 변경은 설계가 완료된 뒤 반영한다.
- TD-058은 단일 SDO 호출의 메일박스 송신·응답 대기를 분리하는 별도 작업이다.

## 구현과 Windows 검증 결과 · 2026-12-11

- Fault Reset, Enable·Disable, Homing의 Start·완료·모드 복원을 정상 PDO에서 진행한다.
  Fault Reset의 B7 낮음·높음·낮음은 각각 동일 출력이 확인된 PDO 2회로 구성한다. 축 제어
  확인 기한은 코드에서 0.5초와 5 PDO 주기 중 큰 값으로 두고 실장비에서 확인한다.
- 정상 운전 중 SDO의 단계별 실행, Bus 전체 실행 한도, 접근 객체별 직렬화, TD-025의
  파라미터 Readback·부분 실패 규칙을 구현했다. 보류 응답은 같은 Bus 연결 세대에 속하는지
  확인하고, 실제 AL 상태 확인은 기존 진단·복구 경계에서 처리한다.
- Windows 내장 CMMT-AS Mock 6축에서 Servo Off 준비 상태, Fault Reset, 다축 Enable·Disable,
  첫 Home 요청과 PP 복원, 축 설정·SDO 읽기 중 상태 조회, 기존 TCP 두 연결 유지를 확인했다.
- Servo On 상태의 Axis Restart 거부, 전축 Servo Off·정지 이후 Axis Restart 및 시험용 Bus
  단절 뒤 Bus Reconnect를 확인했다. 동기 복구에서 Heartbeat 연결 단절이 발생했고
  재접속 후 축 준비와 PDO로 선택했던 PV 모드 복원을 확인했다. DEC-056의 복구 계약에 해당한다.
- CPX AP·IO-Link Busy와 공통 SDO 한도는 자동 시험의 가상 장치 응답으로 확인했다.
  PySOEM 경로의 주기 지연과 실제 드라이브의 전이·Warning ACK 검증을 후속으로 남긴다.
- Windows 변경 경로 회귀 116건 통과. API 문서 검사 57개 명령·61개 예제 오류 0건.
  전체 회귀 787건 중 785건 통과, 1건 스킵. 미통과 1건은 비활성 가상 저장소의
  CMMT 저장 상태 기대값(기대 0, 실제 3)이며 기준 커밋에서도 재현됐다.

## Linux 실장비 검증 · 2026-12-16

- DT-Demo Linux에서 `9f6e489`, PySOEM 1.1.14, 10 ms PDO, Heartbeat 50 ms와 ACK 제한
  200 ms를 사용했다. 실축 0~2와 Soft ESC 3~5, CPX 2개 스테이션을 연결했다.
- 1차 시험에서 실제 Fault가 있던 0번 단축, 1·2번 다축 Reset을 포함한 Reset 요청 13건이
  129.34~170.09 ms에 성공했다. 실제·가상 X축 동시 Enable 429.92 ms 동안 다른 TCP 연결의
  상태 조회 14건이 완료됐다. X축 모드 전환, Soft ESC 설정 변경·복원, CPX AP 동시 조회도 확인했다.
- 후속 시험은 같은 이미지의 임시 계측 프로세스로 진행했다. 운영 컨테이너를 정지한 뒤 시험했고
  종료 시 운영 컨테이너와 기존 설정을 복원했다. 두 EtherCAT Master를 동시에 실행하지 않았다.
- 정상 운전 중 약 8.1초의 표본에서 PDO 송신 호출 간격 810개의 중앙값은 10.000 ms,
  최대는 10.220 ms였다. SDO 읽기 90건과 쓰기 48건은 Bus 전체에서 주기당 최대 1건이었다.
  개별 PySOEM 호출은 읽기 최대 7.970 ms(`0x6083:00`), 쓰기 최대 2.084 ms였다.
  `read_state()`는 OP 진입 전 별도 측정 3회에서 0.197~0.248 ms였고 정상 운전 중 호출은 0건이었다.
- 실축 0과 Soft ESC 3을 PP로 Enable한 정지 상태에서 CPX AP 읽기 도중 Stop과 Disable을 보냈다.
  서버 요청 처리 진입부터 첫 해당 PDO 송신 호출까지 각각 9.442 ms, 9.582 ms가 걸렸다.
  두 축 모두 다음 PDO에서 Stop은 `0x010F`, Disable은 `0x0007`을 확인했다.
  Soft ESC의 Reset 도중 Stop과 Disable은 각각 `axis_stop`, `axis_disabled`로 Reset을 취소했다.
  측정값은 명령 출력 지연이다. 이동 중 실제 감속 시간은 측정하지 않았다.
- 후속 시험 중 상태 조회 182건의 최대 응답 시간은 61.387 ms, 최대 Heartbeat 수신 간격은
  101.499 ms였다. 각 시험 구간에서 제어·조회 연결과 제어권을 유지했다.
- 격리 환경에서 기존 회귀 170건 및 시험용 추가 7건이 통과했다. 제어권 상실·Disable·Stop의
  여섯 가지 순서, 서로 다른 축에 걸친 정지 출력, 다축 Disable 부분 실패, Reset 전송 전 취소,
  지속 Fault와 준비 시간 초과의 응답 차이, Warning만 있는 상태의 Reset을 확인했다.
  Mock에서는 Fault ACK 0건과 Reset 펄스를 확인했으며 B7이 내려갈 때까지 Warning이 유지됐다.

## 실축 Z Warning 단독 Reset 및 완료 · 2026-12-16

- DT-Demo의 운영 서버에서 실축 Z(축 2)가 Servo Off, Fault 없음, Warning 발생 상태인 것을 확인했다.
  `system/axis/fault_reset`을 축 2에만 한 번 보냈다. Enable과 이동 명령은 보내지 않았다.
- `python-166986-3`은 129.26 ms에 한 번 성공 응답했다. 제어 및 조회 클라이언트가 각각
  89.489 ms와 89.584 ms 후 처음 수신한 B7 해제 상태는 `0x8233`이었다. 직전 값은 `0x82B3`이었다.
  B3는 0을 유지했고 내부 Fault ACK는 0건이었다. 축 2의 `AXIS_DRIVE_WARNING`은 해제됐으며
  Soft ESC 축 3과 5의 기존 Warning은 그대로 남았다.
- 응답 대기 중 다른 연결에서 상태 조회 3건이 완료됐고 제어 연결은 Heartbeat 2회와 Feedback 2회를
  수신했다. 시험 중 최대 Heartbeat 수신 간격은 100.08 ms, 최대 상태 조회 응답 시간은 41.408 ms였다.
  두 TCP 세션 모두 재접속이 없었고 명시적 반환까지 제어권을 유지했다.
- 별도 관찰로, 응답 1.05초 뒤 제어 클라이언트의 한 표본에서 축 1 속도 `-1.0`이 기록돼 시험 도구의
  전축 속도 0 검사가 실패했다. 원인과 실제 미세 이동 여부는 미확정이다. 두 클라이언트의 93개
  Feedback 표본에서 전축 Servo Off와 위치 불변, 축 2 속도 0을 확인했다. 추가 Reset 없이 원본 기록으로
  대상 축의 Warning 해제와 통신 유지 조건을 검증했다.
- 실축 Z는 시험 전후 3.028 mm로 서버의 하한 5.000 mm 밖에 있었다. Warning 해제로 위치가
  한계 안에 복귀했음을 판단할 수 없다. 실축 X와 Y도 당시 서버의 설정 한계 밖에 있었다.
- TD-056의 정상 주기 처리와 통신 유지 검증을 완료했다. 단일 SDO 전송 자체의 비동기화는 TD-058에 남긴다.
