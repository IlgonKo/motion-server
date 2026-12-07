# TD-050 CMMT 파라미터 저장 완료 대기 및 메서드 초기화 누락

## 현재 상태

- 등록일: 2026-12-07
- 상태: `complete`
- 우선순위: 높음
- 진행: 구현·자동 회귀 134개 통과 및 사용자 파라미터 저장 수동 시험 완료 확인(2026-12-07).
- 작업 저장소: DT-Demo `/home/festo/Documents/motion-server`
- 관련: DEC-039, RF-017. CPX 저장 의미 정리는 별도 TD-044다.
- 조사 기준 커밋: `7ff966b498fbc197e6daec90b32831c2c114fbe6`

## 문제

실제 CMMT 저장 경로는 저장 시작 후 상태를 한 번만 읽고 `finally`에서 즉시
`0x2005:01=0`을 쓴다. 저장 중인데도 메서드를 초기화하므로 드라이브가 SDO write를
거부하고 API는 Fail을 반환한다. 드라이브는 이미 시작한 저장을 계속해 이후 성공할 수 있다.

실행 중 초기화가 거부된 뒤에는 상태가 완료(2)로 남는다. 현재 구현은 다음 요청에서
완료 상태를 초기화하지 않고 저장 시작(1)을 보내므로 이 시작 지령도 거부된다.
따라서 API 실패가 항상 장치 내부 저장 실패를 의미하지 않는다.

## 제조사 상태 정의

저장소 `Reference/CMMT-AS-S1.pdf`, 2026-02o, 129~130쪽 §3.1.5.1 및
133쪽 §3.1.5.7/표 138을 확인했다.

| OD | 의미 |
|---|---|
| `0x2005:01` uint8 | 1: 저장 실행, 0: 메서드 초기화 |
| `0x2005:02` uint8 | 0: 준비, 1: 실행 중, 2: 완료, 3: 오류 |
| `0x2005:03` uint16 | 저장할 파라미터 세트 선택. 이번 시험은 1 |
| `0x2005:04` uint16 | 반환 코드. 0: 성공 |
| `0x2005:05` uint16 | 반환값. 파라미터 세트 1 |

- 완료/오류 후 메서드 초기화를 거쳐 준비 상태로 돌아간 뒤 재호출한다.
- Control readback이 0이어도 Status가 준비(0)라고 추정하지 않는다.
  이번 장치에서는 Control=0 / Status=2 조합을 실제로 관찰했다.
- 실행 중 읽은 반환 코드/반환값은 이전 결과일 수 있으므로 새 저장 성공의 근거로 삼지 않는다.

## 2026-12-07 실축 재현 결과

- Motion Server의 `system/axis/param_save`를 직접 호출했다. 대상은 실제 CMMT-AS-EC 축 0이다.
- 각 시험 전 정지·Fault 없음과 제어권을 확인했고, 시험 후 제어권을 반납했다.
- DT Demo를 거치지 않았으며, 서버 소스 변경·재시작이나 축 이동 지령은 수행하지 않았다.
- 저장 API 요청은 총 2회다. EtherCAT 통신은 수동 수신으로 기록했다.

### A. 이전 완료 상태에서 재저장 — 11:31:09 KST

1. 시작 전 Control=0, Status=2, Return code=0, Return value=1.
2. `0x2005:03=1` 저장 대상 선택은 성공.
3. `0x2005:01=1` 저장 시작에서 SDO Abort `0x08000000` 발생.
4. 예외 후 `finally`의 `0x2005:01=0`은 성공하고 Status=0으로 복귀.
5. 이번 요청은 새 저장을 시작하지 못했다. 시작 전 성공 값은 이전 작업의 결과다.

패킷 근거: `ec-save.pcap` frame 179 시작 요청 → 200 Abort,
205 초기화 요청 → 230 성공 응답.

### B. 준비 상태에서 저장 — 11:32:38 KST

1. 시작 전 Control=0, Status=0.
2. 저장 대상 선택 및 `0x2005:01=1` 모두 성공.
3. 서버가 `0x2005:02`를 읽어 Status=1(실행 중)을 받음.
4. 완료 대기 없이 시작 write 약 23.539 ms 후 `0x2005:01=0` 전송.
5. 이 초기화 write에서 SDO Abort `0x08000000` 발생. API는 약 40.429 ms 후 Fail.
6. 1.5초 뒤에도 Status=1. 이후 읽기에서 Status=2, Return code=0, Return value=1 확인.
   실제 저장은 계속됐고 완료됐지만 서버 응답은 실패였다.

패킷 근거: `ec-save-ready.pcap` frame 186 시작 성공, 214 실행 중 상태,
279 초기화 요청 → 302 Abort.

두 실패의 API 응답 공통 부분:

```json
{
  "result": "fail",
  "failure": {
    "code": "DEVICE_REJECTED",
    "details": {"operation": "sdo_write", "device_code": 134217728}
  }
}
```

`134217728 = 0x08000000`. 코드만으로 원인을 추정하지 않고 패킷의 OD·쓰기 값·상태를
대조해 각각 저장 시작과 실행 중 초기화 실패로 구분했다.

- 원본 증거: `.codex_output/parameter-save-probe-20261207/`의 PCAP 2개,
  `api-save.json`, `api-save-ready.json`, `ec-save-decoded.json`,
  `ec-save-ready-decoded.json`, `final-observation.json`, `findings.json`.
  작업 저장소와 Windows 확인용 복사본에 보관하며, 핵심 결과는 본 문서에 기록한다.
- 마지막 확인: 서버 initialized=true / runtime_state=normal, 제어권 available=true,
  축 0 저장 Control=0 / Status=2 / Return code=0 / Return value=1.
- 실제 드라이브 재기동 후 비휘발성 복원은 이번 시험에 포함하지 않았다.
- 가상축과 이전 CMMT-AS-MP에서 정상 동작했다는 사용자 관찰은 기록하되,
  MP 비교 시험이나 EC/MP 펌웨어 차이의 원인 확정은 수행하지 않았다.

## 등록 당시 구현 위치와 책임 경계

- `motion_server/handlers/parameter_access/ethercat.py::save_parameters`:
  MockMaster만 비동기 저장 경로를 사용하고 PySOEM은 즉시 read/clear 경로를 사용한다.
- `device/cmmt/profile.py::save_parameters`:
  실축에서 단발 상태 조회 후 `finally`로 Control=0을 쓴다.
- 같은 파일의 `_save_parameters_async`는 Status=0을 완료로 보는 기존 Mock 계약을 사용한다.
  이 분기를 실축에 그대로 연결하면 Status=2를 완료로 처리하지 못하므로 상태 해석부터 정리해야 한다.
- 저장 절차와 OD 상태 해석은 장치 profile 책임이며, 서버는 기존 pending/deferred 응답 처리로
  API 완료를 전달한다. 공통 Persistent Store가 실축 저장 명령을 해석하도록 확장하지 않는다.

## 수정 방향

1. 메서드 상태 확인 → 필요 시 완료/오류 상태 초기화 → 준비 확인 → 저장 시작 순서로 정리한다.
2. 저장 중에는 메서드를 초기화하지 않고, 버스 주기와 서버 요청 처리를 막지 않도록
   비동기로 Status=2 또는 3을 확인한다. 고정 sleep으로 저장 시간을 가정하지 않는다.
3. 완료 상태에서 반환 코드·값을 확인한 뒤 메서드를 초기화하고 준비 복귀를 확인한다.
4. 저장 실패와 저장 후 초기화 실패, 시간 초과, 통신 실패를 구분한다.
   후처리 예외가 최초 실패 원인 또는 이미 확인한 저장 결과를 덮어쓰지 않도록 한다.
5. 자동 저장 재시도는 추가하지 않는다. 같은 축의 진행 중 중복 저장은 중복 실행 없이 처리한다.
6. 기존 Mock/가상 CMMT 저장 및 RF-017의 비동기 commit·실패 처리와 정합성을 검증한다.

## 구현 계약 — 2026-12-07

- 기존 API와 장치 profile의 저장 책임을 유지한다. 내부 helper
  `device/cmmt/parameter_save.py::CmmtParameterSave`가 메서드 절차만 담당하며
  capability·새 저장 API·공통 장치 framework를 추가하지 않는다.
- Mock/PySOEM 모두 기존 DeferredResponse를 사용한다. 실축의 즉시 read/finally clear 분기와
  Mock 전용 asynchronous 인수를 제거한다.
- 같은 profile/axis의 대기 요청을 예약한다. 중복은 OPERATION_CONFLICT이며 저장을 다시 시작하지 않는다.
  이전 요청이 취소됐어도 실제 Status=1이면 거부한다. Status=0/Control!=0도 아직 반영되지 않은
  Start일 수 있으므로 초기화하지 않고 충돌로 응답한다.
- Status=2/3이면 Control=0 → Status=0 확인 후 Selection=1 → Control=1 순서로 실행한다.
  Status=0에서 Control=0이면 바로 Selection/Start로 진행한다.
- polling 간격은 20 ms, 한 번의 poll에서 SDO 접근은 최대 한 건이다.
  저장 대기는 10초, 저장 전/후 ready 복귀 대기는 각각 2초다. 장시간 sleep/별도 recovery worker는 없다.
  SDO 한 건의 동기 통신 시간과 기존 전송 계층의 timeout/retry는 그대로이며,
  이번 자동 검증을 실장비의 최악 PDO 주기 보장으로 해석하지 않는다.
- Start 후 Status=0/1은 완료가 아니다. 2/3에서만 Return code/Return value를 읽는다.
  성공 조건은 Status=2, Return code=0, Return value=1이다.
- 완료/오류 결과를 읽은 뒤 Control=0을 쓰고 Status=0을 확인한다.
  공개 Success result는 `status=0, return_code=0, return_value=1`이며,
  status는 **저장 완료와 초기화 이후 확인된 ready 상태**다. 저장 중 읽은 상태가 아니다.
- 실패 응답의 기존 failure code/device_code/operation은 유지한다.
  선택형 `failure.details.operation_context`에 stage, method_status, store_result를 보존한다.
  store_result는 확인한 메서드 원본 결과(완료 2/오류 3)이며, 아직 읽지 못했다면 null이다.
  저장 자체 실패 후 초기화까지 실패하면 최초 실패를 주 원인으로 유지하고
  cleanup_failure에 초기화 단계·오류 code/details를 추가한다.
- 장치 process image 재준비 시 기존 저장 대기를 취소한다. Bus Reconnect가 같은 runtime/profile
  객체를 재사용해도 이전 요청은 COMMUNICATION_FAILED이며, 새 session에서 Start를 이어 보내지 않는다.
- timeout·SDO 실패·client 연결 종료·runtime 교체·서버 종료 시 응답 대기와 예약만 해제한다.
  실행 중 메서드에 무조건 Control=0을 보내거나 저장을 자동 재시도하지 않는다.
  이미 수락한 저장이 실제로 완료됐는지는 이후 장치 상태로 확인해야 한다.
- 내부 VirtualCiA402Servo도 ready(0) → executing(1) → ended(2)/error(3) → Control=0 후 ready(0)를 사용한다.
  실행 중 reset/재요청으로 commit을 취소·중복 실행하지 않는다.
  RF-017의 비동기 worker·저장 목록·revision/복원 정책은 유지한다. 외부 Soft ESC는 수정하지 않는다.

## 구현 및 검증 기록 — 2026-12-07

- 주요 코드:
  - 신규 `device/cmmt/parameter_save.py`: 장치별 메서드 상태 처리·예약 해제·실패 근거 보존.
  - `device/cmmt/profile.py`, parameter-access handler: backend 구분 없는 비동기 저장 연결.
  - `device/virtual_servo_drive/servo_model.py`: 실제 메서드와 같은 상태 번호 및 reset 처리.
  - failure mapping과 API Schema: 기존 실패 분류 유지, 선택형 실행 근거와 성공 결과 의미 명시.
- 회귀: 12개 관련 테스트 모듈 총 134개 통과.
  제조사 상태를 모사한 SDO endpoint로 실제 두 패킷 실패를 재현하고,
  빠른/느린 완료·이전 ended/error·연속/중복 요청·ready 지연·timeout·SDO 거부·통신 실패·
  후처리 실패·취소·같은 runtime 재연결·예상 밖 예외의 예약 해제를 검증했다.
- 격리 Mock TCP 시험을 추가 보강하여 저장 중 새 Feedback 수신·상태 조회·연속 저장과
  서버 재기동 후 저장값 복원을 확인했다. 기존 서버 Restart 중 저장 시험도 통과했다.
- 자동 시험은 운영 컨테이너와 분리한 컨테이너에서 network none / cap-drop ALL로 실행했다.
  운영 서버 재시작, 실축 저장/이동, Soft ESC/DT Demo 수정, Node-RED 시험은 수행하지 않았다.
- 자동 검증 원본: .codex_output/td050-implementation-20261207/tests.log 및 summary.json.
- 구현 직후에는 수정본의 실축 저장 인수를 대기했다. 아래 사용자 수동 시험 완료 확인으로 완료 처리했다.
  AS-MP 실물·외부 Soft ESC 비교 시험은 별도 확인 기록이 없으며 내부 Mock 결과로 대체하지 않는다.

## 사용자 수동 시험 및 완료 처리 — 2026-12-07

- 사용자가 “파라미터 세이브 테스트 메뉴얼 진행 완료”라고 확인했다.
- 직전 CMMT-AS-EC 파라미터 저장 문제의 수정본 수동 인수 완료로 기록하고,
  구현 및 자동 회귀 134개 통과 결과와 함께 TD-050을 complete로 변경한다.
- 수동 시험의 호출 횟수, 연속 저장 간격, OD readback·패킷 및 전원 재인가 후 보존 여부는
  별도로 제공되지 않았다. 해당 상세 측정이나 다른 드라이브 비교를 수행한 것으로 기록하지 않는다.
- 이번 완료 기록에서는 문서만 갱신했다. 추가 장치 조작·운영 재시작·코드 변경·커밋·푸쉬는 수행하지 않았다.

## 완료 조건

- 준비 상태에서 저장하면 실행 중 초기화 없이 완료·반환 코드 확인 후 초기화하고 정상 응답한다.
- 이전 완료/오류 상태에서 요청해도 먼저 준비 상태를 확인한 뒤 한 번만 저장을 시작한다.
- 느린 저장, 빠른 완료, 상태 오류, 반환 코드 오류, 통신 실패, timeout, 초기화 실패 및
  중복 요청이 검증되고 저장 성공 여부와 실패 단계가 보존된다.
- 대기 중 PDO 주기·Feedback·Heartbeat를 막지 않으며, 취소 시 부적절한 초기화나 자동 재저장이 없다.
- Mock 영구 저장, 변경 이력, 동일 값 재저장과 실패 회귀가 통과한다.
- CMMT-AS-EC 직접 API 및 연속 저장 시험에서 이번 두 SDO Abort가 해소되고,
  실제 수행한 MP/Soft ESC 비교 범위와 미실시 항목을 구분해 기록한다.
- 관련 API 의미와 장치 저장 절차 문서를 정합화한다.

## 제외 범위

- DT Demo 등 외부 애플리케이션의 판정·화면 수정.
- CPX `0x27F1` 저장 의미 변경(TD-044), 파라미터 이전·백업·새 저장 API.
- Soft ESC/FMU 코드 수정, Node-RED 시험. 운영 배포·재시작은 별도 요청 범위다.
