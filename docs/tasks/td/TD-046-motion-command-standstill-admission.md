# TD-046 운전 중 명령 접수 제한 및 Jog 비동기 상태 전이

> `move_vel`의 자동 PV 진입 계약은 [TD-057](TD-057-explicit-pv-mode-selection.md)로 개정됐다.
> PV 모드는 `axis/mode`로 명시적으로 선택한다.

## 현재 상태

- 등록일: 2026-11-26
- 상태: `open`
- 갱신일: 2026-12-08
- 우선순위: 높음
- 진행: Jog 비동기 전환·공통 3사이클 정지 판정과 Jog 실장비 인수 완료. PP/PV·Homing·명시적 모드 변경 접수 제한은 TD-053에서 구현했다. 수정본 혼합 X축 저속 PP·PV·Jog 인수 결과는 [TD-055](TD-055-axis-standstill-motion-state.md) 참조.
- 관련: DEC-050, DEC-051, DEC-052, TD-037, TD-038, TD-051, [TD-053 PP 핸드셰이크 및 PV 대기 정리](TD-053-pp-setpoint-handshake.md)
- 작업 저장소: DT-Demo `/home/festo/Documents/motion-server`
- 2026-12-08 사용자의 구현 지시로 Jog 범위를 구현했다. 운영 배포·실장비 시험·커밋·푸쉬는 별도 진행한다.


## 2026-12-08 통합 등록 범위

- 기존 TD-046은 Jog 진입/이탈의 정지 조건과 jog_stop의 정지 확인 후 모드 복원을 이미 포함한다.
  이번 상태 전이는 그 절차를 메인 루프를 막지 않게 수행하는 구현 방식이므로 별도 TD 번호를 만들지 않는다.
- 기존 PP/PV·Homing·명시적 모드 변경의 접수 제한은 본 TD에 그대로 남긴다.
  우선 구현 순서는 Jog 비동기 전환·종료 사유 기록을 먼저 처리하는 방향을 제안한다.
  Jog 개선만 완료됐다고 TD-046 전체를 완료 처리하지 않는다.
- TD-037의 50 ms Heartbeat / 200 ms timeout과 TD-038의 owner 연결 종료 대응은 유지한다.
  완료된 TD-037을 다시 열지 않고, 이번 원인 확인용 로그와 Jog 회귀를 TD-046에서 추적한다.
- TD-051의 DeferredResponse와 상태 전이 경험을 재사용하되 Homing 완료 이력은 유지한다.
  일반 장시간 handler 전체 개편이나 새 통신 worker 도입으로 범위를 넓히지 않는다.

## Sync Jog Stop 장애와 확인 근거

- 사용자 보고: 2026-12-08 갤럭시 탭 DT Demo HMI에서 Sync Z축 Jog 버튼을 놓은 뒤
  Windows의 DT Demo와 Axis Control Panel 연결이 거의 동시에 종료됐다.
  DT Demo의 WinError 64와 서버 제어권 해제가 기록됐다.
- Sync Z Stop은 Axis 5와 Axis 2의 `system/axis/jog_stop` 두 건이다.
  운영 로그에서 첫 접수 04:42:27.910351507Z부터 두 번째 복원 완료
  04:42:28.125834458Z까지 215.483 ms를 확인했다.
- 이어 client 1과 2의 종료 기록은 복원 완료 후 약 0.024 ms, 0.097 ms다.
  이는 서버의 종료 처리/로그 시각이며 실제 FIN/RST 또는 client timeout 시작 시각으로 단정하지 않는다.
- 사용자 조사에서 같은 시험 구간 16건 중 8건의 Panel 단절 상관관계와
  Edge/Windows 사이 약 20초 시계 차이가 보고됐다. 전체 표본 통계·Windows 링크 상태를
  Motion Server 측에서 새로 독립 검증한 결과와 구분한다.
- 코드 확인: 축별 정지 PDO 5회 + 모드 복원 PDO 5회가 동기 exchange로 실행된다.
  cycle_time=0.01이면 두 축의 sleep만 200 ms이며 PDO 통신 시간이 더해진다.
  PDO 교환은 진행되지만 TCP·Heartbeat·Feedback·메인 루프의 다른 처리는 대기한다.
- 서버 ACK 제한과 Axis Control Panel의 Heartbeat 수신 제한은 각각 200 ms다.
  양방향 timeout을 유발할 수 있는 구조와 시간 상관관계는 확인됐으나,
  이번 사건에서 서버 ACK timeout/상대 EOF/소켓 오류 중 어느 경로가 먼저였는지는 미확정이다.
- 고정 5회 대기는 장치 완료 확인이 아니다. 2026-07-16 이력에 이미 존재하며,
  DEC-051의 중복 SDO 제거 시 기존 교환 순서 유지 대상으로 남았다.

## 합의된 Jog 처리 방식

- 메인 루프는 정상 PDO·TCP·Heartbeat·Feedback 처리를 계속한다.
  Jog 처리의 대기 부분은 축별 내부 상태로 보관하고, 매 주기 조건을 평가한 뒤 바로 반환한다.
- 별도 thread/worker에서 EtherCAT PDO를 병행 처리하지 않는다.
  Jog handler 및 pending poll에서 반복 exchange/sleep으로 다른 처리를 막지 않는다.
- Jog 진입과 Stop 후 모드 복원의 대기를 같은 원칙으로 정리한다.
  이미 Jog 모드에서의 방향/속도 갱신은 기존 허용 계약을 유지한다.
- jog_stop은 정지 지령을 우선 설정하고, 유효한 Feedback으로 실제 정지를 확인한 뒤 이전 모드를 복원한다.
  이는 기존 TD-046의 모드 전환 조건이며 시퀀스 완료 판정 기능을 서버에 추가하는 것이 아니다.
- 개념적 흐름은 `정지 지령 설정 → 정지 확인 대기 → 이전 모드 복원 → 처리 종료`다.
  축별로 독립 진행하여 다른 축의 정지 접수를 첫 축의 완료까지 지연시키지 않는다.
  실축/가상축 페어 의미나 다축 동기·연계 정지 책임을 Motion Server에 새로 추가하지 않는다.
- 기존 API 이름·요청 형식·request_id·Success/Fail을 사용한다.
  대기 결과는 기존 DeferredResponse 경로로 전달하며, 확정된 응답 시점은 아래 계약을 따른다.
  새 public 상태 객체·장치 capability·simulation 구분은 추가하지 않는다.
- Fault·Disable·Stop·제어권 상실·연결 종료·Bus/Server 복구에 의해 무효화된 작업은
  뒤늦게 운전/모드 복원 지령을 보내지 않는다. DEC-050/052의 기존 대응과 충돌하지 않게 정리한다.
- 모드 전환은 기존 RxPDO 경로를 유지하며 0x6060 SDO 쓰기나 자동 Enable/Fault Reset을 추가하지 않는다.

## 종료 사유 및 지연 기록

운영 로그에는 클라이언트 연결·종료와 종료 사유를 한 줄로 기록한다. 아래 상세 필드는
Jog Stop 장애 재현에 사용한 시험 계측이다. 인수 후 `Client closing` JSON 출력과 전용
시각·요청 상태 수집을 제거했다. Heartbeat timeout·소켓 오류 및 owner 안전 종료 기록을 제공한다.

- 공통 client 종료 경로에 ACK timeout, peer EOF, receive/send error, server shutdown 등의
  직접적인 종료 사유를 전달한다. owner 해제·motion 정리와 종료 감지 시각을 구분한다.
- client/connection 식별, peer, 마지막 명령·request_id·axis, 명령 처리 시간과 메인 루프 공백을 기록한다.
- Heartbeat sequence/outstanding 상태, 마지막 유효 ACK 처리 시각, deadline 초과량,
  Heartbeat enqueue 시각과 socket flush 정보를 가능한 범위에서 함께 남긴다.
  출력 버퍼에 넣은 시각을 실제 전송 완료 시각이라고 표기하지 않는다.
- 내부 경과 시간은 monotonic clock을 사용한다. 서로 다른 PC의 벽시계 차이로 지연을 계산하지 않는다.
- 매 Heartbeat의 상시 상세 출력 대신 종료/지연 사건에 필요한 정보를 모아 기록한다.
  구체적인 로그 필드·지연 보고 기준은 구현 전 확정한다.
- Heartbeat 제한을 늘리거나 종료 감지를 비활성화하는 방식으로 이 문제를 해결하지 않는다.

## 누르고 있는 동안 Jog / 버튼 해제 시 Stop 호환성 검토 — 2026-12-08

- 사용자 요청에 따라 버튼 운전 경계를 검토한 뒤 아래 계약을 확정했다.
  정지·복원 중 새 Start를 보관하는 제안은 채택하지 않는다. 해당 Start는 미접수하고,
  사용자가 정지·복원 완료 후 버튼을 놓았다 다시 눌러야 시작한다.
  이 입력을 계속 유지해도 나중에 자동 시작하지 않는 동작을 사용자가 명시적으로 선택했다.
- Axis Control Panel은 ButtonPress에서 jog_start, ButtonRelease/Leave에서 jog_stop을 보낸다.
  motion.py의 jog_active_axis로 해제 대상 축을 기억하며, send_json은 송신 후 반환한다.
  Start Success를 기다리지 않으므로 같은 연결로 준비 중 Stop을 전달할 수 있다.
- 서버 DeferredResponse도 요청별 대기 목록에 저장하며 후속 요청 접수를 막지 않는다.
  따라서 일반적인 누름 → 운전 → 놓음 → 정지·복원 흐름은 제안과 양립한다.
  단, 현재 pending poll은 수신 요청 처리보다 먼저 실행되므로 비동기 전환만으로
  해제 취소가 보장되는 것은 아니다. 이미 수신된 Stop의 처리 순서와 운전 지령 확정 시점을 함께 검토한다.
- 별도 Python 참조 GUI `reference_clients/python/examples/pick_place/gui.py`의 jog 작업은
  동기 `client.request(jog_start)`가 반환한 뒤에야 해제 event를 확인하고 finally에서 Stop을 보낸다.
  모드 확인을 기다리는 동안 놓으면 해제 event는 설정되지만 Stop 송신이 늦어진다.
  이는 Axis Control Panel과 다른 경로이며, 지연 응답 변경 시 함께 보완해야 한다.
  reference client 자체는 응답 대기 중 송신 lock을 잡지 않아 별도 Stop 요청 전송이 가능하다.
  DT Demo의 버튼/송신 구현은 이번 Motion Server 저장소 검토로 검증한 것이 아니다.

### 확정 계약 — 2026-12-08

1. **상태 확인과 API Success 시점**
   - Jog 진입은 0x6061의 요청 모드 일치를 확인한 뒤 Jog 운전 지령을 전송하고 jog_start Success를 반환한다.
   - jog_stop은 정지 지령 전송 후 유효하고 새로운 PDO Feedback으로 기존 장치의 Moving 해제를 확인한다.
     이전 주기의 정지 상태·Target Reached·순간 속도 0만으로 전환하지 않는다.
   - 정지를 확인한 뒤 이전 모드를 요청하고 0x6061의 복원 일치를 확인한 후 jog_stop Success를 반환한다.
   - 대기 중 메인 루프와 후속 요청 접수는 계속한다. 확인을 위해 동기 exchange/sleep을 반복하지 않는다.
   - API 응답은 해당 내부 절차의 처리 결과이며 애플리케이션 시퀀스 완료 판단을 추가하지 않는다.
2. **Start 준비 중 Stop은 시작 취소를 우선 처리한다.**
   - 이전 Start의 Success를 기다리거나 Start 대기 중이라는 이유로 Stop을 거부하지 않는다.
   - 아직 전송하지 않은 Jog 운전 지령을 무효화하고, 정지 유지·필요한 모드 복원을 수행한다.
   - 취소된 pending Start가 나중에 운전 비트를 설정하거나 거짓 Success를 반환하지 않는다.
     이미 전송된 운전 지령은 정상 감속 정지하며 네트워크/주기 지연까지 없는 즉시 정지를 보장하지 않는다.
   - client는 해제 시 Start 응답 대기와 무관하게 Stop을 전송한다.
     Python 참조 GUI의 응답 대기 때문에 Stop 송신이 지연되는 경로도 이번 구현에서 최소 보완한다.
3. **정지·복원 중 새 Start는 실행·보관하지 않는다.**
   - jog_stop의 정지 대기 또는 이전 모드 복원 진행 중 접수된 jog_start는 무시한다.
     API 요청에는 기존 OPERATION_CONFLICT Fail로 미접수를 알린다. 무응답이나 거짓 Success로 처리하지 않는다.
   - 진행 중인 Stop/복원, 목표값·모드·Controlword·원래 모드 기록을 변경하지 않는다.
     아직 장치 mode display가 Jog여도 Stop/복원 진행 중이면 같은 정책을 적용한다.
   - 최신 Jog 입력 저장, 명령 큐, 자동 재시작, 버튼 유지에 의한 재전송을 추가하지 않는다.
   - 사용자는 정지·복원이 끝난 뒤 버튼을 놓았다 다시 눌러 새 Start를 보낸다.
     계속 누르고 있기만 하면 복원 완료 후에도 움직이지 않는다.
   - 이미 Jog 운전 중이고 Stop/복원이 진행 중이지 않으면 기존 방향/속도 갱신 허용을 유지한다.
4. **요청별 결과와 취소 소유권**
   - 무시한 Start 때문에 진행 중인 Stop을 취소하거나 그 결과를 바꾸지 않는다.
   - 취소된 Start의 지연 응답·cleanup이 이후 새 요청이나 Fault/Disable 대응을 덮어쓰지 않는다.
   - Success는 실제 해당 절차를 완료한 요청에만 반환한다.
     취소된 Start는 기존 INVALID_STATE Fail로 반환하고 중복 Stop은 같은 작업의 최종 결과를 공유한다.


### 최초 확인 시간 계약 — 2026-12-08

아래 최초 합의의 복원 확인 100 ms는 실축 측정 후 250 ms로 변경했다.

- Jog 모드 진입과 이전 모드 복원은 각각 최대 **100 ms** 동안 확인한다.
  고정 대기 시간이 아니며 유효한 Feedback으로 조건이 확인되면 즉시 다음 단계로 진행한다.
- Stop 접수 직후 정지 지령을 설정하여 다음 정상 PDO 전송에 반영한다.
  정지·모드 확인을 먼저 기다린 뒤 Stop을 보내는 방식이 아니다.
- 실제 정지 확인의 상한은 실제 Jog 감속에 필요한 정상 정지 시간을 확인하고 짧은 여유를 더해 정한다.
  후속 구현은 아래의 실제 감속 진행 감시와 100 ms 무진행 여유를 사용한다. 모드 확인 100 ms를 전체 정지 시간 제한으로 적용하지 않는다.
- 앞서 제안한 모드/정지 각 2초는 채택하지 않는다. Homing 및 제어권 해제의 기존 2초 계약은 이번 결정으로 변경하지 않는다.
- 이 합의는 매 주기 검사하는 비동기 대기의 상한이다. 메인 루프를 막는 sleep이나 고정 PDO 교환 대기를 만들지 않는다.


검토 대상: `control_panel/axis_control_panel/{motion.py,client.py,ui_builders/single_axis_view.py}`,
`motion_server/api/router.py`, `motion_server/app/client_transport.py`,
`reference_clients/python/{motion_server_reference_client/client.py,examples/pick_place/gui.py}`.
위 호환성 검토 시점에는 소스만 확인했으며, 이후 구현·격리 시험 결과는 아래에 별도로 기록했다.

## Jog 구현 결과 — 2026-12-08

- 공개 API 이름·요청 필드·Success/Fail envelope는 유지했다. 새로운 capability나 worker는 추가하지 않았다.
- `JogTransition`은 축별 진입·운전 지령 전송·정지·복원 단계를 관리하고 기존 DeferredResponse로 요청별 결과를 반환한다.
  handler/poll 내부에는 exchange/sleep이 없다. Start는 모드 확인 후 운전 지령이 실제 전송돼야 Success,
  Stop은 실제 정지와 이전 모드 복원 확인 후 Success다.
- Runtime은 prepare 당시 mode/controlword와 send 이후 전송 번호를 기록하고 정상 WKC의 새 receive에 연결한다.
  절대 shift 방식에서 먼저 준비된 이전 PDO를 새 명령의 확인으로 오인하지 않는다.
- 모드 전환은 요청 PDO 전송 후 100 ms 상한이다. 전송/유효 Feedback 자체가 없는 경우에도 대기를 무한 연장하지 않는다.
- 정지는 Jog 비트를 즉시 해제한다. 실제 속도 감소를 새 PDO로 관측하여 정상 감속이 이어지는 동안 기다리며,
  마지막 최저 속도 갱신 이후 100 ms 안에 추가 감속 또는 Moving 해제를 확인하지 못하면 TIMEOUT을 반환한다.
  이는 고정 2초 대기나 모든 장치에 0x6084를 적용한 정지 시간 계산이 아니다.
  실장비의 Jog 저속·Jerk·속도 분해능에서도 이 관측 여유가 적절한지는 수동 인수에서 확인한다.
- 미합의 자동 Disable은 추가하지 않았다. timeout/복원 실패에서는 Jog 운전 비트를 해제한 출력을 유지하고
  실패 단계를 기존 OperationTimeoutException/API `TIMEOUT` 또는 기존 Fail로 반환한다.
  이전 모드를 확인하지 못했으면 복원 완료로 기록하지 않는다. 실패 후 자동 운전·Enable·Fault Reset은 없다.
- Stop이 Start 준비/미전송 운전 지령을 취소한다. 현재 읽은 TCP 요청을 먼저 처리한 뒤 pending 작업을 진행해
  같은 수신 묶음의 Stop이 준비 중 Start보다 늦게 처리되는 문제를 막았다.
- Stop/복원 중 새 Start와 진입 준비 중 중복 Start는 OPERATION_CONFLICT다.
  보관·자동 재전송하지 않는다. 이미 Jog 운전 중의 방향/속도 변경은 계속 허용한다.
- 중복 Stop은 기존 작업·deadline·결과를 공유한다. 완료된 Jog의 늦은 해제는 다른 모드의 새 운전을 변경하지 않는다.
  이전 요청의 취소/응답은 이후 작업을 수정하지 않는다.
- Stop/Disable/Fault/제어권 해제/Bus 단절·복구/Server 재시작 경로에 취소를 연결했다.
  다른 모션 API가 진행 중 Jog 전환의 출력을 덮어쓰는 것은 거부한다.
  기존 Fault 대응 및 다른 축의 정책은 유지한다. 복귀 모드가 없는 경우 기존 PP 복원 기준을 유지했다.
- 복원 PDO 필드가 누락돼도 Stop 자체는 먼저 보낸다. 정지 후 복원 검증에서 Fail을 반환한다.
- 연결 종료 로그에 peer EOF/Heartbeat ACK timeout/receive·send error/shutdown, connection token,
  마지막 요청·handler 시간·service 간격, ACK 초과 시간, enqueue·출력 버퍼 drain 시각을 기록한다.
  서버가 EOF를 감지한 시각을 상대방이 실제 연결을 닫은 시각이라고 해석하지 않는다.
- Python 참조 GUI의 held-Jog 처리만 Tk와 분리하고 Start 응답 대기 중에도 Stop을 전송하게 했다.
  reference client의 선택적 `sent_event`는 socket 전송 이후에만 알림을 주어 Stop이 Start보다 먼저 나가는 경합을 막는다.
  Motion Server API에는 필드를 추가하지 않았다.

### 검증 및 남은 범위

- 격리 Docker 환경, 실제 TCP·Mock backend에서 관련 테스트 **145개 통과** (Jog/수명주기/클라이언트 114개 + API/응답/PDO parity 31개).
- 10 ms cyclic / 50 ms Heartbeat / 200 ms timeout을 유지하고 두 축 Jog Stop을 8회 반복했다.
  각 쌍 정지·복원 완료는 약 431~470 ms였으며 두 client의 연결·조회·제어권과 두 축 PP 복원을 확인했다.
  서로 다른 축의 Stop을 첫 축의 완료까지 직렬 대기하지 않는다.
- 빠른 해제, Stop 준비 중 새 Start 미접수, 중복 Stop, 모드 100 ms timeout, 감속 정체, 오래된/불완전 Feedback,
  Fault/owner 상실/복구 취소, 전송 snapshot과 현재 RxPDO 불일치, 복원 mapping 누락을 검증했다.
- 지연 Start 응답을 사용하는 TCP 시험에서 Python 참조 GUI의 해제 처리 함수가 Start 응답 전에 Stop을 보내는 것을 확인했다.
  테스트 이미지에는 Tk가 없어 실제 창의 버튼·포커스 조작은 이번에 검증하지 않았다.
- 운영 컨테이너·실축·Soft ESC는 조작하지 않았다. 실제 DT Demo/Axis Panel Sync Jog 반복 시험은 pending이다.
- 기존 TD-046의 PP/PV·Homing·명시적 모드 변경 일반 접수 제한은 이번 Jog 구현과 구분하여 남긴다.
  TD-046 전체를 complete로 변경하지 않는다. Node-RED 시험은 실행하지 않았다.

## Jog 및 TCP 검증 계획

- 축별 지연 상태 전이에서 handler/poll이 동기 PDO 반복 또는 sleep으로 메인 루프를 점유하지 않음을 검증한다.
- 10 ms 정상 cyclic, 50 ms Heartbeat / 200 ms timeout을 유지한 격리 Mock/TCP 시험을 수행한다.
  서로 다른 client를 동시에 연결하고 두 jog_stop을 같은 수신 묶음/별도 묶음으로 보내며 Heartbeat 위상을 달리한다.
- 빠른 누름/해제(Start 모드 대기 중 Stop), 정지·복원 중 재누름, Start/Stop/Start/Stop 연속 입력을 검증한다.
  Stop 접수 후 취소된 Start가 늦게 운전을 시작하지 않아야 한다.
  Stop/복원 중 Start는 Fail이며 진행 중 절차와 PDO를 변경하지 않고, 계속 누르거나 복원이 끝나도 자동 시작하지 않는다.
  정지·복원 완료 후 새로 누른 Start는 기존 권한/상태 조건을 충족하면 정상 동작해야 한다.
- Axis Panel과 Python 참조 GUI에서 Start 응답 대기 중에도 해제가 Stop 송신으로 이어지는지 확인한다.
  Start/Stop을 같은 수신 묶음과 별도 묶음으로 보내고 pending poll 경계와 요청별 결과를 검증한다.
- 모드 확인은 100 ms 상한과 그 직전/초과 경계를 검증하고, 조건이 먼저 확인되면 즉시 전이해야 한다.
  모드 상한을 실제 정지 상한으로 오용하지 않고 정상 감속 시간/정지 상한 경계는 별도로 검증한다.
- 정지·모드 전환 지연, timeout, 오래된 Feedback, 중복 Stop, 빠른 +/- 재입력,
  Fault·Disable·제어권 상실·연결 종료·runtime 복구와 이전 작업의 지연 완료를 검증한다.
- 정상 대기 중 새 Heartbeat/Feedback·조회 응답과 제어권 유지, 요청별 응답 대응을 확인한다.
  실제 ACK 누락/EOF/소켓 오류는 기존 timeout·안전 종료 규칙으로 처리돼야 한다.
- 별도 실장비 시험에서는 사용자가 준비한 Sync Jog Stop을 반복하여 실제·가상 두 축의 정지와
  모드 복원, DT Demo/Axis Panel 연결·제어권 유지, 두 번째 정지 지령 전달 지연을 확인한다.
- 실장비 시험 전에는 해당 결과를 완료된 것으로 기록하지 않는다. Node-RED 시험은 제외한다.

## 2026-12-08 실장비 Sync Z축 Jog Stop 1차 시험

- Edge 로그 15:57:45 KST. 같은 클라이언트가 가상축 5/실축 2 정지를 거의 동시에 접수했다.
  가상축 5는 약 50 ms에 PP로 복원했고, 실축 2는 요청 `dt-demo-15`에서 약 200 ms 후 `TIMEOUT`을 반환했다.
  DT Demo가 후속 `system/axes/stop`을 전송했다. 두 기존 TCP 연결의 종료 기록이 없고 제어권은 client 1에 유지됐다.
- 후속 읽기 전용 Feedback은 유효했고, 두 축 속도는 0이며 실제 장치 `0x6061`은 모두 PP였다.
  서버가 보고하는 모드는 실축 2만 Jog에 남았다. PP 복원 확인 경로까지 진행한 정황이 있으나
  실패 당시 로그에는 세부 operation과 PDO 값이 없어 정확한 timeout 조건은 미확정이다.
- timeout 시 축·단계·실패 조건과 PDO 근거를 기록한다. fallback Stop 후 서버 모드와 RxPDO/TxPDO가
  다르면 다음 Jog의 시작 비트를 보내기 전에 유효한 새 Feedback에서 Jog 모드를 확인한다.
  정지·복원 시간 제한은 기존 값을 사용한다.
- Jog, 일반 Stop, Drive Fault, PDO Feedback 및 2축 Mock TCP 회귀 41개 통과.
  해당 코드 적용 후 실장비 1회 재시험으로 timeout 단계 및 제어권/모드 복원을 확인한다.

### 16:02 KST 추가 시험

- 15:52 KST에 기동된 동일 컨테이너에서 두 번 시험했다. 위 timeout 근거 로그를 추가한 코드는
  이 시험의 서버 프로세스에 아직 로드되지 않았다.
- 첫 시도에서 실축 2는 약 21 ms, 가상축 5는 약 50 ms에 Stop 및 PP 복원을 완료했다.
- 두 번째 시도는 실축 2의 Start 접수 후 약 20 ms 만에 버튼 해제로 Stop이 접수됐다.
  실축 Start가 취소됐고, 그 뒤 실축 Stop이 약 120 ms에서 timeout으로 끝났다.
  가상축 5는 약 60 ms에 복원했다. DT Demo가 재차 일반 Stop을 보냈으며 시험 중 제어권을 유지했다.
- 후속 유효한 Feedback에서 양축 속도 0과 드라이브 PP를 확인했다. 서버의 실축 2 모드는 Jog였다.
  새 로그를 포함한 서버로 재기동한 후 정지 단계 확인이 필요하다.

### 16:04 KST 상세 로그 적용 후 시험

- Windows DT Demo가 Linux Motion Server에 접속했다. 16:04에 Motion Server를 새로 기동한 뒤 저속
  Sync Z축 Jog를 짧게 눌렀다. Start 대기 중 버튼을 놓아 실축 2의 Start는 취소됐다.
- 가상축 5는 약 50 ms에 PP 복원. 실축 2 Stop은 복원 단계 `jog_restoring`에서 TIMEOUT이었다.
  복원 시작 후 110 ms 시점의 PDO는 `mode_command=1, mode_display=-3, controlword=0x000F,
  statusword=0x8337, actual_velocity_raw=0, feedback_valid=True`였다. 서버는 PP를 보냈지만 당시
  드라이브는 Jog를 보고했고 서버가 Moving으로 해석하는 bit 8이 켜져 있었다.
  두 TCP 연결과 제어권은 유지됐으며 DT Demo가 일반 Stop을 추가로 전송했다.
- 빠른 해제 시 첫 정지 Feedback에서 바로 모드를 복원하던 경로를 수정했다. Start가 진행 중이었다면
  Stop 지령을 바로 보내고, 요청한 모드를 보고하는 유효한 정지 Feedback이 연속 두 사이클일 때 복원한다.
  모드 확인 상한 100 ms는 유지한다. 이 변경으로 실축 timeout이 해소되는지는 재시험에서 확인한다.
- 지연된 mode display, 첫 정지 표시 뒤 움직임, 유효하지 않은 PDO 사이클을 재현하도록 회귀를 추가했다.
  관련 테스트 56개가 통과했으며 두 축 Mock TCP Jog Stop 8회에서 연결·제어권을 유지했다.

## 2026-12-08 확정 — 공통 정지 판정과 Jog 상태 전이

16:07 KST 재시험에서는 실축 2의 Start가 완료된 상태에서도 복원 타임아웃이 재현됐다.
실축 2는 Stop 접수 약 10 ms 뒤 이전 모드 복원에 들어갔고, 확인 만료 시 PP를 요청 중이었으나
드라이브는 Jog를 보고했다. PDO는 유효했고 속도는 0이었지만 bMoving은 켜져 있었다.
가상축 5는 PP 복원을 완료했고 두 TCP 연결 및 제어권은 유지됐다.

**공통 판정:** 축별로 새롭고 유효한 PDO에서 bMoving=0을 **연속 3사이클** 확인한다.
bMoving=1, 무효 피드백 또는 사이클 누락이면 연속 확인을 초기화한다. 같은 응답은 한 번만 센다.
정지 명령의 완료를 기다리는 구간에서는 해당 명령을 전송하기 전의 피드백을 제외한다.

| 전이 | 조건과 동작 |
| --- | --- |
| NOT_READY → READY | Enable, 유효한 피드백, 현재 모드 및 연속 정지 확인. Enable은 사용자 명령으로만 실행한다. |
| READY → ENTERING_JOG | 제어권 및 연속 정지가 확인된 새 Start 요청. 이전 모드를 저장하고 Jog 비트를 끈 채 Jog 모드를 보낸다. |
| ENTERING_JOG → STARTING_JOG → JOGGING | Jog 모드 피드백 확인 후 시작 비트를 보내고 전송 확인 후 Start Success. 이미 Jog 운전 중이면 방향·속도 갱신을 허용한다. |
| ENTERING_JOG / STARTING_JOG / JOGGING → STOPPING | Stop 접수 즉시 Jog 비트를 끈다. 진행 중인 Start는 취소한다. |
| STOPPING → RESTORING | 정상 Start와 빠른 해제에 동일한 규칙을 적용한다. Stop을 실제로 보낸 뒤 Jog 모드에서 연속 3사이클 정지를 확인하고 이전 모드를 보낸다. |
| RESTORING → READY | 이전 모드와 연속 정지를 모두 확인한 뒤 Stop Success. bMoving이 다시 켜지면 확인을 초기화하고 이전 모드 요청과 Stop 출력은 유지한다. |
| STOPPING / RESTORING → 같은 상태 | 새 Start는 OPERATION_CONFLICT로 거부한다. 자동 재시작은 없다. |
| 진행 중 → FAILED | 모드 또는 정지 확인이 제한 시간을 넘기면 TIMEOUT을 반환하고 Stop 출력을 유지한다. |
| 임의 상태 → FAULT → NOT_READY | Drive Fault는 즉시 기존 축 공통 Fault 대응을 적용한다. Fault Reset과 Enable은 사용자 명령으로 수행한다. |

모드 확인의 100 ms 상한과 정지 무진행 제한을 별도로 적용한다. Stop·Disable·Fault 대응은
정지 확인에 앞서 실행한다. 제어권 해제의 정상 정지 확인에도 같은 판정을 적용하고,
기존 2초 fallback은 유지한다. PP/PV·Homing·명시적 모드 변경의 신규 접수 제한은
이 TD의 기존 잔여 범위에서 동일한 판정을 사용한다.

### 구현 및 검증

- 공통 판정은 Runtime의 유효 PDO 수신 시 갱신하며, 누락·중복 전송과 이전에 준비한
  PDO가 새 명령의 정지 완료 조건에 포함되지 않음을 확인했다.
- 정상 Jog의 한 사이클짜리 정지 표시, 빠른 해제, 복원 중 Moving 재검출, 모드 확인의
  100 ms와 후속 정지 확인의 구분, Fault 취소 및 제어권 해제 경계를 회귀에 포함했다.
- 격리 회귀 134개 통과. 2축 Mock Jog Stop 8회에서 약 491~559 ms가 걸렸으며,
  기존 Heartbeat 제한에서 두 TCP 연결·제어권·이전 모드 복원을 유지했다.
- 운영 Motion Server 적용과 실축 Sync Z축 재시험은 남아 있다.

### 실축 복원 시간 측정용 임시 변경

- 16:35 KST 재시험에서 실축 2의 Stop은 접수 약 30 ms 후 3사이클 정지 확인을 통과했다.
  복원 단계 약 110 ms에서 TIMEOUT이었다. 유효한 PDO의 요청은 PP였고 장치 응답은 Jog였다.
- 원인 분리를 위해 **이전 모드 확인 제한만 임시로 1초**로 완화한다. Jog 진입 확인,
  유효 PDO 재수신 및 정지 무진행 제한의 100 ms와 연속 3사이클 판정은 그대로 적용한다.
  1초는 정상 복원 제한의 새 사양이 아니라 시험 종료 상한이다. 실측 후 운영 제한을 다시 정한다.
- 요청 ID와 축 번호별 상태 진입·완료 시각, 첫 명령 PDO 전송까지 걸린 시간,
  전송 후 피드백 확인 시간을 기록한다. 복원 중 bMoving 변경과 이전 모드 최초 확인도 별도로 기록한다.
  READY 진입/대기와 Jog 버튼 유지 구간은 각 상태 전이의 로그 시각으로 구분한다.

### 16:43~16:45 KST 실축·가상축 전이 시간 측정

저속 Sync Z축 Jog Stop 13쌍을 확인했다. 가상축 5는 13회 모두 PP로 복원했고,
실축 2는 복원 절차에 들어간 12회 모두 PP로 복원했다. 두 TCP 연결과 제어권을 유지했고
Jog 복원 타임아웃은 없었다. 다음 값은 서버의 monotonic 시간 기준 최소~최대이며 단위는 ms다.

| 구간 | 실축 2 | 가상축 5 |
| --- | ---: | ---: |
| Jog 모드 요청 준비 → 모드 확인 | 29.7~30.0 | 19.7~20.2 |
| Jog 시작 지령 준비 → Start 완료 | 9.9~10.2 | 9.7~10.2 |
| Stop 접수 → 첫 Stop PDO | 8.7~9.3 | 7.3~9.5 |
| Stop 접수 → 3사이클 정지 확인·복원 단계 진입 | 30.1~170.1 | 28.1~60.1 |
| 첫 PP PDO → 0x6061=PP | 120.3~130.6 | 10.2~10.6 |
| PP 확인 → 3사이클 정지 확인 | 19.7~20.1 | 19.9~20.1 |
| Stop 접수 → Stop 완료 | 179.8~329.8 | 68.2~100.1 |

- 실축 Stop `dt-demo-54`는 짧은 해제로 Start가 취소됐지만 정지·복원은 완료됐다.
- 16:44:07.572에 실축 2 Drive Fault 발생 후 약 12 ms 뒤 Stop `dt-demo-71`이 접수됐다.
  기존 Fault 대응 후 Stop 요청이 INVALID_STATE였으며 복원 타임아웃과는 다른 경로다.
  Fault Reset 후 코드 0x603F는 0으로 읽혀 당시 상세 원인은 확정하지 못했다.
- 현장 측정에서 실축의 PP 응답은 12회 모두 100 ms를 넘었다. 정지 전송이나 진입 지연과
  구분되는 측정값이다. 임시 1초 설정에서 상태 모델의 복원 동작을 확인했다.

### 복원 확인 시간 250 ms 확정

- 사용자 결정에 따라 이전 모드 확인 상한을 **250 ms**로 정했다. 기준 시점은 이전 모드를
  담은 첫 PDO의 전송이며, 3사이클 정지 확인은 별도 단계다.
- Jog 진입·유효 PDO·정지 무진행 제한 100 ms와 단계별 시간 로그는 유지한다.
- 250 ms 적용 후 같은 저속 Sync Z축 Jog로 이전 모드 복원, 연결 및 제어권 유지를 재검증한다.

### 16:49 KST 250 ms 적용 후 실장비 재시험

- 250 ms 코드가 반영된 Linux Motion Server에서 Windows DT Demo 저속 Sync Z축 Jog Stop
  7쌍을 확인했다. 실축 2와 가상축 5가 각각 7회 모두 이전 PP 모드와 정지를 확인했다.
  Jog 시험 구간에는 TIMEOUT, 연결 종료 또는 제어권 해제가 없었다.
- 실축 2의 Stop 접수 → 첫 PDO 8.9~9.1 ms, 3사이클 정지 확인 100.0~149.9 ms,
  복원 PDO → PP 확인 120.4~130.5 ms, Stop 완료 249.7~309.9 ms였다.
  가상축 5의 복원 PDO → PP 확인은 10.2~10.4 ms, Stop 완료는 89.8~100.0 ms였다.
  250 ms는 모드 확인 상한이며 전체 Stop 시간과는 구분한다.
- Jog 이전 16:49:19, 3축 Fault Reset handler가 약 171 ms 걸렸고 직후 Axis Control Panel
  연결에서 peer EOF가 한 번 기록됐다. 약 1초 후 다시 연결됐으며 DT Demo 제어권은 유지됐다.
  서버가 기록한 peer EOF는 종료 원인이 Heartbeat임을 확정하는 증거가 아니다.
  이 건은 Jog Stop·복원 시험 판정과 구분한다.
- 250 ms 기준의 이번 저속 Sync Z 합격을 기록한다. 일반 PP/PV·Homing·명시적 모드 변경
  접수 제한의 잔여 구현은 계속 TD-046에서 추적한다.

### 16:50~16:51 KST Sync Y축 추가 시험

- 250 ms 설정에서 Y 실축 1·가상축 4의 저속 Jog Stop 5쌍 모두 PP 복원 및 정지 확인 완료.
  두 TCP 연결과 제어권을 유지했다. 실축 PP 응답 120.3~130.3 ms, 전체 Stop 299.7~319.9 ms.
  가상축 PP 응답 10.2~10.4 ms, 전체 Stop 90.1~99.9 ms.
- 같은 기간 X축 실축 0·가상축 3의 Jog Stop도 14쌍 모두 복원 완료했다.
- Y의 실제 전이는 5쌍 모두 JOGGING → STOPPING이었다. 250 ms 기준에서 Start 대기 중
  해제 경로는 이번 실장비 시험으로 재현되지 않았다. 해당 경로는 분리된 Mock 회귀에서
  검증됐고, 1초 임시 설정으로 수행한 16:44 실축 시험에서도 Stop 완료를 한 차례 확인했다.

### 16:53 KST 실축 Y축 복원 중 재입력 시험

- Axis Control Panel에서 실축 1을 저속 Jog했다. `RESTORING` 중 새 Start를 2회 전송했고,
  두 건 모두 OPERATION_CONFLICT로 거부됐다. 첫 요청은 PP 확인 이후 정지 연속 판정 중
  (READY 전 약 10 ms), 두 번째는 PP 미확인 상태(READY 전 약 60 ms)에 들어왔다.
- 두 건 모두 진행 중이던 Stop은 PP 복원 및 정지 판정을 완료했다. 거부된 버튼을 계속
  누르는 동안 새 Jog 진입이 기록되지 않았으며, 복원 후 명시적으로 다시 누른 Start는 접수됐다.
- 별도로 READY 복귀 약 10 ms 뒤 들어온 재입력도 정상 접수됐다. 시험 중 TCP 단절,
  제어권 해제 또는 Jog 타임아웃은 기록되지 않았다.

### Jog 검증 마무리 — 2026-12-08

- 250 ms 기준 저속 Sync X/Y/Z의 정지 및 PP 복원과 실축 Y의 복원 중 Start 거부·재누름을 확인했다.
  Sync Jog Stop 시험 중 TCP/제어권 단절은 없었다. 시험 전 3축 Fault Reset의 Panel EOF는 별도 사건이다.
- Start 대기 중 해제는 250 ms 자동 회귀 및 앞선 1초 진단 설정의 실축 시험에서 확인했다.
  250 ms 실축 시험에서 이 타이밍을 다시 재현하지 않았으며, 해당 버튼 조작의 추가 실축 반복은 생략한다.
- Jog 구현과 합의된 범위의 인수를 마무리한다. 이 TD는 기존 PP/PV·Homing·명시적 모드 변경
  접수 제한의 구현과 검증을 위해 open을 유지한다.

## 기존 접수 제한 문제와 현재 구현

PP/PV 명령 경로에는 운전 중 신규 명령을 거부하는 공통 정지 상태 검사가 없다.
기존 권한·Fault·Enable 등 검사를 통과하면 PP는 RxPDO 목표 위치를 변경하고
set-point handshake를 수행하며, PV는 RxPDO 목표 속도를 변경하여 전송한다.
PP handshake는 새 목표 접수 확인이지 이전 이동 완료 대기가 아니다.

확인 경로:

- `motion_server/handlers/command/motion.py`
- `motion_server/control/setpoint_output.py`
- `motion_server/handlers/command/jog.py`

현재 move_abs/move_rel에서는 일부 상태 검사 전에 Profile Velocity를 변경하므로,
단순히 마지막 전송 단계에 정지 검사를 추가하면 거부된 명령도 기존 운전에 영향을 줄 수 있다.

## 기존 접수 제한의 확정 계약

- PP 위치 명령(move_abs/move_rel), Homing 시작, 명시적 모드 변경, 타 모드에서 PV로
  진입하는 `move_vel`은 대상 축이 정지한 상태에서만 접수한다.
- 확인된 PV 모드의 `move_vel`은 운전 중에도 0을 포함한 속도 갱신을 허용한다. 명시적 Stop 이후에는
  새 정지 확인 전까지 속도 지령을 받지 않는다. 자세한 계약은 [TD-053](TD-053-pp-setpoint-handshake.md)을 따른다.
- 운전 중 제한 대상 요청은 기존 API Fail 계약으로 즉시 거부한다.
  명령 대기열, 자동 정지 후 실행, 자동 재전송은 제공하지 않는다.
- **확인된 PV·Jog 모드의 속도/방향 갱신은 정지 접수 제한에서 제외한다.** 이미 Jog 모드인 상태에서는 운전 중에도
  Jog 방향/속도 갱신을 허용한다. 다른 모드에서 Jog로 진입하거나 Jog에서 다른 모드로
  전환하는 것은 정지 상태에서만 허용한다. jog_start 내부의 암묵적인 모드 변경도 동일하다.
  방향/속도 갱신을 위한 Panel 대기·재전송 로직은 만들지 않는다.
- Stop·Disable은 이 신규 정지 제한의 대상이 아니다. 기존 권한 등 별도 조건은 유지한다.
- CSP 운전의 명령 처리 변경은 범위에서 제외한다.
- 정지 상태 확인은 신규 명령 접수 조건이며 목표 도달·시퀀스 완료 판단 기능으로 확장하지 않는다.

> 정지 증거와 모드별 접수 보호는 [TD-055](TD-055-axis-standstill-motion-state.md)로 개정했다.
> 이 문서의 3사이클 및 B8 판정은 기존 구현과 실장비 시험 이력이다.

## 기존 접수 제한의 구현 방향

- PP ACK 대기의 비동기 처리와 PV·명시적 모드 변경의 고정 대기 정리는
  [TD-053](TD-053-pp-setpoint-handshake.md)에서 추적한다. 본 TD의 정지 접수 계약과 공통 3사이클
  판정을 그대로 사용하고, 보류 중 동일 축의 지령 보호를 함께 검증한다.

- 제한 대상 요청은 어떤 목표값·Profile Velocity·mode·controlword·PDO·관련 cache도
  바꾸기 전에 검사한다. 이 제한으로 거부하면 기존 운전 명령을 보존한다.
- 다축 요청은 대상 전체를 먼저 검사한다. 정지 확인이 필요한 축이 하나라도 조건을 충족하지 못하면 요청 전체를 거부한다.
  이는 접수 전 검사이며 다축 동기 제어·연계 정지·실장치 쓰기 실패의 transaction 보장을 추가하지 않는다.
- 정지 판정은 유효한 장치 feedback을 근거로 한다. Target Reached 또는 순간 속도 0만으로
  정지를 확정하지 않는다. 기존 장치 profile의 상태 의미를 재사용한다.
- 명령 접수 직후 아직 feedback이 정지로 남아 있는 구간에서 연속 명령이 통과하지 않도록 한다.
  필요한 내부 상태의 소유권·해제 조건은 구현 전 확정한다.
- 기존 예외/Fail 매핑과 Schema 설명, 사용자 문서 및 관련 시험을 함께 정리한다.
  새 public API나 backend capability는 이번 합의만으로 추가하지 않는다.

## 기존 접수 제한의 구현 전 확인할 세부 사항

1. 지원 장치별 정지 표시 및 feedback 유효성 조건, 신호 지연과 초기 상태 처리.
2. 접수 직후 보호 상태의 해제: 목표가 현재 위치인 명령, 실패, Stop, Fault, Disable,
   reconnect/restart, Homing 진행 중 정지 구간을 포함한다. 멈춰 보이는 중간 상태를
   신규 운전 가능으로 잘못 판단하지 않도록 기준을 확정한다.
3. 기존 Fail 코드와 사유/대상 축 정보 표현. 새 코드가 필요한지는 기존 계약을 먼저 확인한다.
4. CSP가 포함된 다축 요청이나 CSP 관련 모드 전환의 적용 경계.
   CSP 제외 합의를 임의로 변경하지 않고 구현 전에 범위를 확정한다.
5. 명시적 mode API뿐 아니라 Jog 내부 진입/이전 모드 복원에도 정지 조건을 적용한다.
   jog_stop의 정지 요청 자체는 즉시 허용하되, 이전 모드 복원은 실제 정지 확인 전에 실행하지 않는다.
   정지 요청과 모드 복원 순서·실패 처리는 구현 전 확인하며 새 Jog 명령을 자동 실행하지 않는다.

## 제외 범위

- 이미 Jog 모드에서 수행하는 방향/속도 갱신의 제한, 버튼 대기·자동 재전송 및 CSP 운전 변경.
- 거부된 신규 이동 요청을 자동 Stop 후 대기 실행하거나 재전송하는 기능, 시퀀스 완료 판정, Trajectory Controller 확장.
  명시적으로 접수한 Jog Stop의 내부 정지/복원 대기는 위 합의 범위에 포함한다.
- 일반 설정/파라미터 쓰기 전체에 대한 운전 중 제한 확대.
- 별도 지시 없는 Node-RED 시험 및 실장비 운전.

## 완료 조건

- Jog 진입·정지·복원 대기가 메인 루프를 막지 않고, 관련 단계·timeout·취소·재입력 계약과 테스트가 정합하다.
- 빠른 해제로 미실행 Start를 취소하고, 정지·복원 중 Start를 보관/자동 실행하지 않으며 완료 후 재누름만 새로 접수한다.
- 기존 Heartbeat 제한으로 두 축 Jog Stop 중 TCP·Feedback·제어권 유지와 실제 축 정지·복원을 검증한다.
- 종료 사유로 ACK timeout/peer EOF/소켓 오류를 구분한다. 시험 중 처리 지연은 계측 기록에서 확인하고 기존 안전 종료 계약을 유지한다.
- Jog 부분과 아래 기존 접수 제한의 진행 결과를 구분하며 두 범위 완료 전에는 TD 전체를 완료하지 않는다.

- PP·PV 모드 진입·Homing·모드 변경 요청은 대상 축이 정지하고 나머지 접수 조건을 충족할 때 접수된다.
- 운전 중 정지 접수 제한 대상 요청은 Fail이며 기존 목표·Profile Velocity·모드·PDO가 보존된다. 확인된 PV에서는 0속도 갱신도 접수된다.
- 다축 요청이 일부 축의 정지 조건을 위반하면 어느 대상 축에도 요청을 적용하지 않는다.
- 명령 직후 feedback 지연 구간의 연속 요청과 정지/Fault/복구 경계가 검증된다.
- Stop·Disable과 Jog 정지 요청은 차단되지 않으며, 이미 Jog 모드에서의 방향/속도 갱신을 허용한다.
- Jog 진입/이탈 및 암묵적 모드 변경은 운전 중 거부하거나 정지 후 복원하는 확정된 순서를 따른다.
  거부된 jog_start는 모드·목표·PDO를 변경하지 않으며 jog_stop은 정지 확인 전에 모드를 복원하지 않는다.
- CSP 회귀에서 기존 동작이 유지되며 API 문서에 접수 조건과 제외 범위가 일치한다.
