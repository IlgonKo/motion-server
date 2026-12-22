# Design Decisions

이 문서는 구현 전반에 영향을 주며 장기간 유지해야 하는 결정을 기록한다.
현재 상태만 설명하는 문서는 [Software Architecture](motion_server_architecture.md),
미완료 작업은 [Remaining Tasks](remaining_tasks.md), 완료 이력은 [Work Log](worklog.md)에서 관리한다.

결정 상태는 `proposed`, `accepted`, `superseded`, `deprecated`를 사용한다.
기존 결정을 바꿀 때는 항목을 삭제하지 않고 새 결정에서 대체 관계를 명시한다.

## DEC-001 Motion Server를 장치 제어 경계로 사용

- 상태: `accepted`
- 결정일: 2026-07-16
- 결정: 상위 애플리케이션은 EtherCAT과 CiA402 세부 구현을 직접 다루지 않고
  Motion Server의 TCP JSON API를 통해 축과 I/O 장치를 제어한다.
- 이유: EtherCAT master가 실행되는 호스트와 ROS, GUI 또는 low-code client가 실행되는
  환경을 분리하면서 동일한 장치 제어 계약을 제공해야 한다.
- 영향: 장치별 SDO/PDO 처리와 상태 전이는 Motion Server 아래에 유지하고,
  client는 공개 API의 명령, 상태와 단위만 사용한다.

## DEC-002 실장치와 가상 장치에 동일한 상위 API 적용

- 상태: `accepted`
- 결정일: 2026-06-25
- 결정: mock backend와 PySOEM backend는 동일한 Motion Server API와 가능한 한 동일한
  device profile 동작을 제공한다.
- 이유: 실장치 없이 기능을 개발하고 회귀 시험을 수행하되 실제 장치 경로와의 차이를 최소화한다.
- 영향: 가상 장치 전용 동작을 상위 API에 노출하지 않으며, backend 차이는 EtherCAT/device 계층에서 처리한다.

## DEC-003 API 경계의 공학 단위 표준화

- 상태: `accepted`
- 결정일: 2026-07-06
- 결정: 선형 축은 `mm`, `mm/s`, `mm/s^2`, 회전 축은 `deg`, `deg/s`, `deg/s^2`를
  Motion Server API 단위로 사용한다.
- 이유: client가 drive별 object dictionary scale과 user-unit 설정을 알지 않아도 일관된 값을 사용해야 한다.
- 영향: 실제 drive 단위와 API 단위 사이의 변환은 Motion Server가 CMMT user position unit과
  converting unit exponent를 SDO로 읽어 축별로 수행한다.

## DEC-004 명령 제어권은 TCP 연결 단위로 관리

- 상태: `accepted`
- 결정일: 2026-07-09
- 결정: 상태와 feedback은 여러 client에 제공하지만 상태 변경 및 motion command는
  command authority를 획득한 TCP 연결만 실행할 수 있다.
- 이유: 별도 token 전달 없이 여러 GUI, ROS Bridge와 도구가 동시에 연결된 상황의 충돌을 방지한다.
- 영향: 소유 연결이 종료되거나 명시적으로 release하면 authority를 해제한다.
  authority가 없는 연결은 `authority_required`, 다른 연결이 소유 중이면 현재 소유자 정보와 함께
  `authority_busy`로 거부한다.

## DEC-005 실시간 EtherCAT 접근과 상위 client 실행 환경 분리

- 상태: `accepted`
- 결정일: 2026-06-26
- 결정: 실제 EtherCAT NIC에 연결된 호스트에서 Motion Server와 PySOEM을 실행하고,
  ROS2, MoveIt 및 원격 GUI는 TCP client로 연결할 수 있게 한다.
- 이유: raw Ethernet 접근이 필요한 실행 환경을 상위 애플리케이션의 Docker 및 GUI 의존성과 분리한다.
- 영향: Linux 배포는 Motion Server, ROS Bridge, Control Panel과 MoveIt 이미지를 역할별로 유지한다.
  Windows 직접 실행은 장치가 Windows 호스트에 연결된 경우의 별도 경로로 지원한다.

## DEC-006 ROS Bridge와 Trajectory API 후속 개발 보류

- 상태: `accepted`
- 결정일: 2026-08-20
- 결정: 별도 재개 결정 전까지 ROS Bridge 이관과 Motion Server Trajectory API 개발을 보류하고,
  Motion Server API와 device/runtime 구조 안정화에 우선순위를 둔다.
- 이유: 하위 API와 설정 구조가 계속 바뀌는 동안 상위 연동을 동시에 수정하면 중복 작업과 검증 범위가 커진다.
- 영향: 관련 작업은 `RF-008`, `RF-009`로 추적한다. 하위 계약 변경 시 후속 이관에 필요한 내용을
  해당 항목에 남긴다.

## DEC-007 공식 프로젝트명은 Motion Server로 사용

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정: 프로젝트의 공식 사용자 노출 명칭은 `Motion Server`로 사용한다.
- 이유: 프로젝트 범위가 ROS2/CiA402 실험을 넘어 EtherCAT motion axis와 remote I/O를
  공통 API로 제공하는 서버로 확장되었다.
- 영향: 새 문서와 사용자 노출 명칭은 Motion Server를 사용한다. 기존 ROS package,
  환경변수, 설치 경로와 service identifier는 호환성 영향을 검토한 뒤 별도 작업으로 변경한다.

## DEC-008 RF/TD 단위의 단기 작업 브랜치 사용

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정: `main`을 유일한 기준 브랜치로 사용하고, 미완료 기능은
  `rf/<번호>-<설명>`, 기술 부채는 `td/<번호>-<설명>` 브랜치에서 각각 하나씩 처리한다.
- 이유: 요구사항과 기술 부채의 문서 식별자를 코드 변경, 검증과 병합 이력에 직접 연결한다.
- 영향: 각 작업 브랜치는 최신 `main`에서 만들고 한 개의 RF 또는 TD만 포함한다.
  완료와 검증 후 `main`에 병합하며 병합된 단기 브랜치는 삭제한다.

## DEC-009 주기 Feedback과 Full Status Snapshot 분리

- 상태: `accepted`
- 결정일: 2026-08-20
- 결정: `system/feedback`은 주기 송신에 적합한 lightweight feedback으로 유지하고,
  전체 상태 snapshot은 `system/axis/status`, `system/axes/status`, `system/io/status` 계열에서 제공한다.
- 이유: 고주기 feedback payload에 변경 빈도가 낮은 설정과 상세 진단을 모두 포함하면
  network 및 client 처리 부하가 증가하고 API 책임이 불명확해진다.
- 영향: client는 실시간 표시에는 `system/feedback`, 초기 동기화와 상세 조회에는 status API를 사용한다.
  새로운 상태 필드는 갱신 주기와 사용 목적에 따라 두 경계 중 하나에 배치한다.

## DEC-010 Motion Axis와 Remote I/O를 Device Profile로 분리

- 상태: `accepted`
- 결정일: 2026-07-20
- 결정: CMMT motion drive와 CPX-AP-I-EC remote I/O를 독립적인 device profile로 표현하고,
  하나의 EtherCAT bus layout에서 motion axis와 I/O station을 함께 선언한다.
- 이유: motion과 I/O는 PDO, parameter access 및 lifecycle 요구가 다르지만 동일한 EtherCAT master와
  Motion Server API 경계 안에서 함께 구성되어야 한다.
- 영향: device별 catalog, PDO codec과 parameter access는 profile 아래에 유지한다.
  runtime은 bus layout의 axis/I/O binding을 통해 profile을 선택하고 상위 client에 공통 식별 방식을 제공한다.

## DEC-011 ESI/IODD를 Device Metadata의 기준 Source로 사용

- 상태: `accepted`
- 결정일: 2026-08-20
- 결정:
  - CMMT는 ESI로 identity, OD catalog와 PDO support를 확인하고 별도 PDO configuration에 따라 drive를 remap한다.
  - CPX-AP-I-EC는 ESI로 module ident, EtherCAT OD와 PDO size를 검증한다.
  - IO-Link device는 IODD로 port별 parameter catalog를 제공하며 catalog가 지원하지 않는 ISDU parameter를 거부한다.
  - 2026-08-31 확정: `MOTION_SERVER_IO_<io>_IOL_PORTS`는 `<port>:<iodd_key>`와
    `<port>:<iodd_key>:<process_data_profile>`을 지원한다. 생략 시 IODD 문서 순서의 첫
    `ProcessData`를 선택하고 명시값은 IODD `Condition value`의 0 이상 십진 정수로 검증한다.
    이름 또는 배열 순번으로 선택하지 않는다. 미정의/중복 번호는 거부하며 Condition이 없는
    profile은 첫 항목일 때 생략 방식으로만 선택할 수 있다.
    선택은 포트 binding에 보관하여 같은 IODD를 사용하는 포트끼리 서로 영향을 주지 않는다.
    크기 산정과 catalog는 선택한 profile을 사용하며 기존 `.env` 값의 일괄 변경은 하지 않는다.
    실제 장치 mode/ISDU 자동 설정과 runtime profile 전환은 이 변경의 범위가 아니다.
- 이유: device/firmware별 metadata를 코드에 중복 기입하거나 추측하지 않고 vendor artifact에 근거해
  startup validation과 사용자 parameter access를 제공해야 한다.
- 영향: ESI/IODD version 선택, parsing failure와 unsupported metadata는 명시적인 startup/API 오류로 처리한다.
  AP parameter catalog처럼 ESI/IODD가 제공하지 않는 정보는 다른 source가 확보되기 전까지 추정하지 않는다.

## DEC-012 필수 Backend Lifecycle과 선택 Device Capability 분리

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정: 모든 EtherCAT master backend는 staged startup lifecycle을 필수 계약으로 구현한다.
  구현체별로 실제 지원 여부가 다른 device 동작만 명시적인 capability로 표현한다.
- 이유: MockMaster와 PySOEMMaster 모두 `connect(target_state="preop")`과 `enter_operational()`을 지원하므로
  staged startup은 선택 기능이 아니다. `AxisRuntime`에 항상 존재하는 method를 `hasattr()`로 검사하는 방식은
  backend 지원 여부를 검증하지 못하고 필수 구현 누락의 발견만 실제 호출 시점까지 늦춘다.
- 영향:
  - startup은 항상 `connect(PRE-OP) -> device 설정 -> enter OP -> process data exchange` 순서를 사용한다.
  - master 필수 method는 명시적인 interface/protocol과 startup validation으로 검사한다.
  - 필수 lifecycle을 지원하지 않는 backend는 fallback 경로로 실행하지 않고 startup 전에 거부한다.
  - axis restart처럼 profile별 지원 여부가 다른 기능만 `DeviceCapability`로 선언한다.
  - platform 호환성, 선택적 진단 metadata와 PDO field 검사는 device capability로 분류하지 않는다.

## DEC-013 Profile/ESI 기반 Virtual OD Model을 가상 장치의 단일 상태 경계로 사용

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정: 가상 장치는 선택된 device profile과 ESI를 기반으로 전체 Object Dictionary를 구성하고,
  OD 정의와 runtime value를 함께 가진 `OD Model`을 SDO, PDO와 device behavior의 단일 상태 경계로 사용한다.
- 이유: 실제 EtherCAT 장치에서 SDO와 PDO는 동일한 Object Dictionary를 서로 다른 방식으로 접근한다.
  PDO 일부만 Virtual Servo에 연결하고 나머지 OD를 MockMaster에서 개별 처리하면 실제 장치 구조와 달라지고
  device type이 추가될 때 EtherCAT transport가 device-specific object 의미를 계속 알게 된다.
- 영향:
  - `od_model.py`는 profile/ESI 기반 OD entry 정의, runtime value, access rule과 mapping metadata를 관리한다.
  - `od_bridge.py`는 SDO read/write, RxPDO-to-OD와 OD-to-TxPDO 접근을 하나의 OD Model에 연결한다.
  - `servo_model.py`는 OD Model을 읽고 쓰며 CiA402 state와 motion behavior를 모사한다.
  - `MockSlave`는 cycle 순서와 OD Bridge 위임을 담당하고 device-specific object 의미를 알지 않는다.
  - `MockMaster`는 slave routing과 generic EtherCAT transport만 담당한다.
  - 공통 역할이 없는 `Axis` wrapper와 `ServoInterface`는 제거한다.

```text
Device Profile + ESI
        -> OD Model <-> Servo Model
             <-> OD Bridge (SDO, RxPDO, TxPDO)
             -> MockSlave -> MockMaster -> DeviceManager -> AxisRuntime
```

## DEC-014 공개 계약과 내부 구현 Helper의 경계 명시

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - interface, protocol과 capability는 외부 호출자가 의존하는 공개 계약과 필수 구현 항목을 명시적으로 열거한다.
  - 선택 기능과 내부 helper는 공개 계약과 분리하여 문서화한다.
  - 호출 계층에 포함된다는 이유만으로 내부 helper를 필수 method나 capability validation 대상으로 확대하지 않는다.
  - 합의된 공개 계약을 확대해야 하면 구현 전에 별도 설계 결정을 확정한다.
- 이유: TD-004 구현 과정에서 `AXIS_RESTART`의 내부 OD write helper가 request/clear-request 공개 계약과
  같은 계층도에 있다는 이유로 capability 필수 method에 잘못 포함되었다. 기존 구현체만 검증하는 테스트는
  구현체가 우연히 가진 추가 method 때문에 이 범위 확대를 발견하지 못했다.
- 검토한 대안: method 명명 규칙만으로 공개·내부 경계를 추론하는 방식은 Python의 접근 제한이 강제되지 않고
  호출 관계와 계약 관계를 다시 혼동할 수 있어 채택하지 않는다.
- 영향:
  - 관련 TD는 공개 계약, 필수 구현, 선택 기능, 내부 helper와 제외 범위를 계약표로 구분한다.
  - capability/interface 테스트는 최소 구현체 통과, 필수 항목 누락 실패와 내부 helper 부재 통과를 포함한다.
  - 완료 증거는 명세 항목, 구현 위치와 테스트를 대조하여 합의되지 않은 범위 확대가 없음을 확인한다.
  - 저장소 작업 지침은 계약 확대가 필요할 경우 구현을 중단하고 설계 결정을 먼저 갱신하도록 요구한다.

## DEC-015 API 결과와 Diagnostic 상태를 분리

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - API 요청 결과는 `Success` 또는 `Fail`로 표현하며 Diagnostic에 포함하지 않는다.
  - `Fail`은 개별 요청의 실패 결과이며 지속 상태, acknowledge 또는 clear 대상으로 관리하지 않는다.
  - Diagnostic은 Motion Server 또는 장치의 현재 운전 상태를 나타낸다.
  - `DiagnosticLevel`은 `NORMAL`, `ALARM`, `FAULT`만 정의한다.
  - `NORMAL`은 활성 Alarm이나 Fault 없이 정상 운전 가능한 상태다.
  - `Alarm`은 이상이 발생하여 사용자의 확인이나 대응이 필요하지만 정상 운전을 계속할 수 있는 경우다.
  - `Fault`는 Motion Server 또는 장치의 정상 운전 상태가 제한, 중단, degraded 또는 unavailable로 변경되는 경우다.
  - Python `Exception`은 내부 계층 사이에서 실패를 전달하는 구현 수단이다. API 경계에서는 `Fail`로
    변환하고, 운전 상태에도 영향이 있으면 별도로 `Alarm` 또는 `Fault` Diagnostic을 생성한다.
- 이유: 요청의 성공·실패와 지속되는 운전 상태는 수명 주기와 소비자가 다르다. 두 개념을 같은 level로
  묶으면 정상 상태 표현, clear 정책과 API 응답 의미가 불명확해진다.
- 검토한 대안:
  - `NORMAL`, `ERROR`, `ALARM`, `FAULT`를 하나의 `DiagnosticLevel`로 두는 방식은 요청 실패를
    시스템 활성 상태처럼 오해하게 하므로 채택하지 않는다.
  - transport/protocol/device 원인 taxonomy를 사용자 API에 직접 노출하는 방식은 내부 구조와 API를 과도하게 결합한다.
- 영향:
  - API의 Success/Fail 계약은 `docs/api/`에서 관리한다. `Error`는 API 결과 상태의 명칭으로 사용하지 않는다.
  - Diagnostic 상태와 Alarm/Fault 정책은 `docs/diagnostic/`에서 관리한다.
  - 기존 exception 발생·catch inventory는 분류 전 중립 자료로 `docs/diagnostic/error_point_inventory.md`에 둔다.
  - 각 exception 지점은 후속 설계에서 `API Fail`, `Alarm`, `Fault`, `Internal only` 중 하나로 분류한다.

```text
개별 API 요청의 처리 결과인가? -> Success / Fail
현재 운전 상태에 영향이 없는가? -> Diagnostic 변경 없음
이상이 있지만 정상 운전을 계속할 수 있는가? -> Alarm
운전이 제한·중단되거나 상태가 변경되는가? -> Fault
```

## DEC-016 Diagnostic Status를 Definition·Source·History 조합으로 구성

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - `DiagnosticStatus`는 고유 `diagnostic_id`, `DiagnosticDefinition`, `DiagnosticSource`,
    `DiagnosticHistory`와 예약된 optional `detail/context`를 조합한 최상위 객체다.
  - Definition은 `code`, `level`, `title`, `description`, `latching`을 정의하며 recovery policy는 포함하지 않는다.
  - Source는 `SERVER`, `BUS`, `AXIS`, `IO` type과 장치 종류별 설정 index의 조합으로 식별한다.
  - History는 `occurred_at`, `acknowledged_at`, `resolved_at`을 기록한다. 반복 시각과 횟수 및
    별도의 `cleared_at`은 저장하지 않는다.
  - non-latching Diagnostic은 resolve 시 자동 clear되고, latching Diagnostic은 resolve와
    acknowledge가 모두 완료되었을 때 clear된다.
  - clear 전 재검출은 동일 발생 건으로, clear 후 재발은 새 ID를 가진 발생 건으로 처리한다.
  - `NORMAL`은 개별 Status로 생성하지 않고 관리 대상 Diagnostic이 없을 때의 계산된 상태로만 사용한다.
- 이유: 고정 정의, 발생 위치, 발생 건의 시간 정보와 현재 표시 정보를 분리하면 중복 필드 없이 동일
  Diagnostic의 수명 주기와 재발을 일관되게 판정할 수 있다.
- 검토한 대안:
  - Status에 code, level과 acknowledge/clear 값을 중복 저장하는 방식은 구성 객체와 상태가 어긋날 수 있어 채택하지 않는다.
  - 포괄적인 `DEVICE` Source와 index만 사용하는 방식은 Axis와 IO의 index 공간이 충돌하므로 채택하지 않는다.
  - Definition의 고정 recovery enum은 RF-005에서 정할 실제 복구 동작을 미리 제한하므로 보류한다.
- 영향:
  - 상세 데이터 계약은 [Diagnostic 데이터 모델](diagnostic/diagnostic_model.md)을 따른다.
  - 현재 `runtime.last_diagnostics`의 장치 원시 readback은 이 모델의 `DiagnosticStatus`와 다른 개념으로 유지하고
    후속 구현에서 이름과 책임을 분리한다.
  - recovery handler, 보존 정책과 API serialization은 각각의 후속 설계에서 확정한다.

## DEC-017 API 요청 응답을 Success/Fail Envelope로 통일

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - 모든 요청 응답은 요청과 같은 `type`, `result` 및 `data` 또는 `failure`를 갖는 공통 envelope를 사용한다.
  - `result` 값은 `success`와 `fail`이며 Success에는 `data`만, Fail에는 `failure`만 포함한다.
  - 요청에 optional `request_id`가 있으면 응답에 그대로 반환한다.
  - Fail의 `failure`는 안정적인 `code`, 사용자용 `message`와 optional `details`로 구성한다.
  - 비동기 명령의 Success는 작업 승인·시작을 뜻하며 완료는 후속 status/notification으로 전달한다.
  - 주기적 feedback과 자발적 notification에는 요청 결과인 `result`를 넣지 않는다.
- 이유: 현재 `ok`, `accepted`, `reason`, `error`와 `command_rejected`가 혼재하여 client가 command별로
  성공과 실패를 다르게 판정한다. 공통 envelope는 요청 상관관계와 실패 처리를 일관되게 만든다.
- 검토한 대안:
  - 기존 flat payload에 `ok`만 공통 추가하는 방식은 성공 데이터와 실패 정보의 경계가 계속 불명확하여 채택하지 않는다.
  - 실패 시 `type`을 `command_rejected`로 바꾸는 방식은 원래 요청과의 상관관계를 약화하므로 채택하지 않는다.
- 영향:
  - 목표 계약은 [API Success/Fail 응답 계약](api/response_contract.md)을 따른다.
  - 기존 응답 형식은 현재 동작으로 유지되며 TD-005 구현에서 새 envelope로 migration한다.
  - failure code taxonomy는 DEC-018을 따르고, 내부 Exception mapper와 호환 기간은 후속 설계에서 확정한다.

## DEC-018 API Failure Code를 Client 대응 기준으로 정의

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - failure code는 Python Exception이나 command 이름이 아니라 client의 대응이 달라지는 실패 의미를 나타낸다.
  - code는 `UPPER_SNAKE_CASE`를 사용하며 `API_` prefix를 붙이지 않는다.
  - 요청, 권한, 상태, 통신·장치 접근과 복합·내부 실패를 포괄하는 초기 20개 code를 사용한다.
  - 구체적인 대상과 입력값은 code를 추가하지 않고 optional `failure.details`에 기록한다.
  - 예상하지 못한 Exception은 `INTERNAL_FAILURE`와 안전한 message로 변환하고 내부 상세는 log에만 기록한다.
  - 운전 상태에 영향이 있으면 API Fail과 별도로 Diagnostic을 생성한다.
- 이유: Exception 이름이나 command별 code를 외부 계약으로 노출하면 내부 구현 변경에 따라 API가 불안정해지고
  client가 동일한 복구 행동을 중복 구현하게 된다.
- 검토한 대안:
  - Axis, IO와 OD별로 not-found code를 나누는 방식은 client 대응이 같아 `RESOURCE_NOT_FOUND`로 통합한다.
  - `ValueError`, `RuntimeError` 같은 Python 이름을 code로 사용하는 방식은 구현 언어와 API를 결합하므로 채택하지 않는다.
- 영향:
  - 초기 catalog와 매핑 원칙은 [API Failure Code](api/failure_codes.md)를 따른다.
  - 내부 Exception 계층과 mapper 계약을 확정한 뒤 inventory의 각 발생·catch 지점을 분류한다.
  - 새 code는 client 대응이 기존 code와 실제로 다를 때만 추가한다.

## DEC-019 Exception과 API Failure를 중앙 Mapping Table로 연결

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - 내부 예외는 `MotionServerException`을 기준으로 `Exception` suffix를 사용한다.
  - 내부 계층은 API failure code 문자열을 직접 포함하지 않고 중앙 `EXCEPTION_FAILURE_MAPPINGS`가
    Exception type을 `FailureCode`와 안전한 기본 message에 연결한다.
  - mapper는 정확한 type, 가장 가까운 등록 상위 type, `INTERNAL_FAILURE` 순서로 mapping한다.
  - 별도의 `FailureDefinitionRegistry`는 두지 않고 유효 code는 `FailureCode` Enum이 보장한다.
  - 예상 가능한 실패만 MotionServerException 계층을 사용하고 programming error는 최상위 API
    boundary까지 전달하여 log 후 `INTERNAL_FAILURE`로 변환한다.
  - 상위 계층은 Request, Authority, State, Communication, Device와 Operation Exception으로 구분하고
    client 대응이 달라지는 예상 가능한 실패에만 구체 Exception을 정의한다.
  - 공통 base에 자유 형식 public details를 두지 않고 구체 Exception의 명시적 속성만 mapper가 허용한다.
  - 저수준 원인은 Python exception chaining으로 보존하며 API에 직접 노출하지 않는다.
  - partial failure는 Exception이 아니라 대상별 성공과 실패를 가진 집계 객체로 표현한다.
  - inventory 분류에서 확인된 startup 설정 실패와 OD 부재를 위해 `ConfigurationException`과
    `SdoObjectNotFoundException`을 계층에 추가한다.
- 이유: mapping을 발생 지점에 하드코딩하면 동일 Exception의 API 표현이 달라질 수 있다. 반대로 별도
  Definition Registry까지 두면 Enum과 mapping table의 책임을 중복한다.
- 검토한 대안:
  - Exception이 failure code를 직접 보유하는 방식은 내부 계층과 외부 API 계약을 결합하므로 채택하지 않는다.
  - 별도 Failure Definition Registry는 현재 필요한 code 검증과 기본 message 관리가 기존 두 구성요소로
    충족되므로 도입하지 않는다.
- 영향:
  - 상세 mapper 계약은 [Exception과 API Failure Mapping](api/exception_mapping.md)을 따른다.
  - handler별 broad catch와 Exception별 details allowlist는 inventory 분류 후 최상위 boundary 중심으로 migration한다.
  - 전체 지점의 목표 분류와 migration 순서는
    [Exception 발생·Catch 지점 목표 분류](diagnostic/exception_point_classification.md)를 따른다.

## DEC-020 I/O Diagnostic은 구성에서 보장되는 Health Source만 사용

- 상태: `accepted`
- 결정일: 2026-08-21
- 결정:
  - I/O Diagnostic은 활성 PDO configuration 또는 별도로 확정된 접근 계약에서 health source가 보장될
    때만 생성한다.
  - 현재 CPX-AP 구성에서는 station, module 및 channel 단위 Diagnostic을 생성하지 않는다.
  - Bus WKC 불일치로 특정 I/O source를 추정하거나 단발 AP/ISDU API Fail을 Diagnostic으로 승격하지 않는다.
- 이유: CPX-AP의 `0x1AF1 Diag PDO`는 ESI에 정의되어 있지만 기본 Sync Manager assignment에는 포함되지
  않는다. 이를 전제로 한 module 진단은 PDO 구성에 따라 가능 여부가 달라지고 기존 process-image 계약도
  변경한다.
- 검토한 대안:
  - `0x6102`를 주기적으로 SDO polling하는 방식은 polling 주기, bus 부하, timeout과 동시 접근 정책이
    먼저 필요하여 현재 범위에 포함하지 않는다.
  - 선택형 PDO를 자동 추가하는 방식은 명시적인 설정 없이 process-image 크기와 offset을 변경하므로
    채택하지 않는다.
- 영향: TD-005-S08C2는 구현 없이 조사와 범위 확정으로 완료한다. 선택형 TxPDO 기반 station 진단과
  module 상세정보는 Optional Item `RF-012`에서 별도로 설계·검증한다.

## DEC-021 공통 Configuration 문법과 단일 Bus Model 사용

- 상태: `accepted`
- 결정일: 2026-08-24
- 결정:
  - 프로젝트 공통 설정과 장치별 설정은 동일한 file parser 문법을 사용한다.
  - 프로젝트 공통 설정은 실행 경로별로 다시 해석하지 않고 공통 loader가 읽는다.
  - Bus는 공통 parser가 `BusConfig`와 `BusDevice`로 한 번 해석하며 Motion Server와
    packaging은 같은 model을 사용한다.
  - 공통 loader는 Bus에 포함된 profile의 장치 설정 파일만 추가로 읽고, 장치 코드는
    독자적인 file parser를 갖지 않는다.
- 이유: continuation, indexed entry와 axis/I/O 혼합 Bus를 실행 경로마다 다르게
  해석하거나 새 장치 추가 시 여러 parser를 함께 수정하는 문제를 제거해야 한다.
- 검토한 대안: 장치와 실행 경로별 parser를 유지하고 fixture만 공유하는 방식은 parser
  구현이 다시 달라질 가능성을 제거하지 못하므로 채택하지 않는다.
- 영향: 설정 우선순위는 장치 기본값, 프로젝트 공통 설정, 프로세스 환경 변수 순으로
  적용한다. ROS의 공통 model 연동 및 ROS 전용 설정 분리는 RF-008에서 후속 처리한다.

## DEC-022 Typed Configuration과 명시적 Dependency 전달

- 상태: `accepted`
- 결정일: 2026-08-24
- 결정:
  - 공통 loader 결과를 immutable `MotionServerConfig`와 server, EtherCAT/cycle/DC,
    motion, logging 및 Bus device instance별 typed config로 변환한다.
  - `MotionServerApplication`은 전체 설정을 보유하는 composition root로 사용하되,
    하위 component에는 Application이나 최상위 config 전체가 아니라 실제 필요한
    typed projection과 runtime dependency만 전달한다.
  - 가상/실제 장치는 동일한 device instance config를 사용하고 backend는 master
    구현만 선택한다. simulation 전용 config는 현재 도입하지 않는다.
  - 설정의 numeric Bus label은 최종 model에 보존하지 않고 실제 순서의
    `slave_index`만 사용한다.
  - logging은 공통 optional pre-history를 지원하며 command log는 대상에서 제외한다.
- 이유: 전역 환경 변수와 Application 전체를 전달하는 service-locator 구조는 실제
  dependency를 숨기고 import side effect, 테스트 결합과 서로 다른 runtime 구성의
  간섭을 만든다.
- 검토한 대안:
  - 모든 component에 `MotionServerApplication` 또는 `MotionServerConfig` 전체를
    전달하는 방식은 접근 범위와 결합도가 과도하므로 채택하지 않는다.
  - 실제/가상 장치 config를 분리하는 방식은 동일 profile/OD 구조 원칙과 맞지 않아
    채택하지 않는다.
- 영향: TD-014에서 import-time loading, 전역 config/profile과 active model을 제거하고
  typed dependency injection으로 전환한다. derived velocity는 필수 actual velocity와
  중복되어 제거하고, CMMT interpolation mode는 device config의 Enum으로 관리한다.

## DEC-023 Virtual CMMT 초기 상태를 이름 있는 Non-PDO Configuration으로 구성

- 상태: `accepted`
- 결정일: 2026-08-24
- 결정:
  - `required_non_pdo_od`는 Motion Server가 요구하는 OD의 주소, 자료형, access와 역할
    계약만 정의하며 초기값을 소유하지 않는다.
  - `device/cmmt/non_pdo_configuration.py`에 `linear_mm`, `rotary_deg` 이름의 완전한
    Non-PDO configuration catalog를 정의하고 `.env`에서는 Mock CMMT slave가 하나를
    명시적으로 선택한다. 사용자 정의 preset, 공통 default와 slave별 부분 override는
    사용하지 않는다.
  - Non-PDO configuration은 지원하는 PDO mapping과 겹치지 않는 commissioning parameter
    20개만 포함한다. `0x6081`은 PDO schema가 소유한다. CSP/sync OD는
    startup operational configuration, reset/save/error OD는 Virtual Servo behavior가 관리한다.
  - 같은 configuration의 축은 공통값으로 초기화하고 writable OD만 SDO/API로 축별 변경한다.
    read-only unit/converting-unit OD 변경은 다른 configuration 선택과 runtime reset으로 적용한다.
  - Mock은 Non-PDO configuration으로 Virtual OD를 초기화하고 실축은 이를 무시하며 write하지
    않는다. runtime reset/process restart/device reset과 bus reconnect의 Mock runtime
    재생성은 공통값으로 복원한다.
  - device motion limit와 PP jerk는 OD readback을 사용한다. CSP jerk는 device OD와 분리하여
    메인 `MOTION_SERVER_CSP_PROFILE` 다음의 `MOTION_SERVER_CSP_JERK`로 관리한다.
  - CSP interpolation mode와 velocity offset은 현재 모든 축에 공통 적용하며 축별 설정
    계획이 없으므로 메인 `.env`와 `MotionConfig`가 소유한다. interpolation mode의 CMMT OD
    write는 장치 profile이 수행하고 velocity offset command 생성은 MotionController가 수행한다.
  - 2026-10-27 적용 범위 명확화: 공통 interpolation 설정값은 Advanced mode의 CSP 사용 가능
    축에만 적용한다. Basic 시작/복구에서는 쓰지 않으며, Advanced는 초기 PP/PV mode에서도
    설정한다. 축별 대상 판정은 기존 profile `MOTION_MODES`와 CSP 필수 RxPDO 필드를 사용한다.
    새로운 capability, SDO 지원 조회 계약이나 축별 설정 옵션은 추가하지 않는다.
- 이유: OD 존재 계약, 실제 commissioning 상태와 runtime command/status 초기값을 분리하고,
  가상축이 실축과 동일한 access 및 readback 경계를 사용하면서도 반복 가능한 공통 초기
  상태를 갖게 하기 위함이다.
- 검토한 대안:
  - `required_non_pdo_od.default`에 초기값을 계속 두는 방식은 계약과 장치 상태를 혼합하므로
    채택하지 않는다.
  - 축별 초기값 override는 설정 조합을 복잡하게 하므로 채택하지 않고 writable parameter는
    명시적인 SDO/API write로 변경한다.
  - 실축 startup에서 configuration 값을 write하는 방식은 commissioning 상태를 덮어쓰므로
    채택하지 않는다.
- 영향: TD-023에서 Non-PDO configuration parser/model/validation과 Virtual OD 초기화를
  구현하고 startup motion-limit fallback 및 `startup_parameters`를 제거한다. 정확한 20개
  OD와 `linear_mm`/`rotary_deg` 값은 TD-023 기술 명세를 따른다.

## DEC-024 Device OD 기반 단일 Axis Parameter Runtime Cache 사용

- 상태: `accepted`
- 결정일: 2026-08-25
- 결정: Device OD를 최종 원본으로 두고 서버 제어에 필요한 CMMT 축 parameter는
  `AxisParameterRuntimeCache` 한 곳에 보관한다. startup, 설정 변경과 reset lifecycle에서
  OD readback이 성공한 뒤 cache를 갱신하며 주기 제어와 status API는 SDO를 반복 조회하지
  않고 cache를 사용한다.
- 이유: mutable server state와 MotionController 주변에 같은 값을 중복 보관하면 장치 reset
  이후 서로 다른 값이 남는다. 반대로 실시간 cycle에서 SDO를 조회하는 것은 부적절하다.
- 영향: TD-023은 필수 CMMT 축 parameter와 reset 동기화를 구현한다. 범용 validity,
  refresh API, 일반 parameter write, PySOEM Axis restart 완료 후 refresh와 다른 장치
  확장은 TD-025에서 처리한다. 실제 restart 완료 감지와 EtherCAT recovery는 RF-005가
  책임진다.

## DEC-025 Bootstrap 이후 초기화 실패에서 Degraded Server 유지

- 상태: `superseded` — runtime recovery 부분은 DEC-026~DEC-029로 대체
- 결정일: 2026-08-25
- 결정:
  - Motion Server 설정은 같은 raw snapshot으로 bootstrap과 전체 typed configuration을
    순서대로 구성한다.
  - bootstrap 설정은 TCP port만 소유하고 bind host는 설정에서 제거하여 항상 `0.0.0.0`을
    사용한다.
  - bootstrap 또는 TCP bind/listen 실패는 process startup failure로 처리하고, 그 이후의
    configuration/profile/catalog/runtime/drive 초기화 실패는 `runtime=None`을 허용하는
    degraded server 상태로 표현한다.
  - 초기화 실패는 stage와 안정적인 cause identifier를 사용하고
    `SERVER_INITIALIZATION_FAILED` Diagnostic과 연결한다.
  - 현재 상태는 `InitializationStatus`, 실패 내용은 `InitializationFailure`, 절차 위치는
    `InitializationStage`, 안정적인 식별자는 `InitializationCause`로 모델링한다. 기존
    `initialization_error` 문자열은 제거한다.
  - device profile, ESI/PDO catalog, module layout과 device instance model 구성 절차의 stage는
    객체 이름처럼 보이는 `DEVICE_PROFILE` 대신 `DEVICE_MODEL_BUILD`를 사용한다. 이 단계의
    분류되지 않은 일반 실패 cause는 `DEVICE_MODEL_BUILD_FAILED`로 맞춘다.
  - `InitializationCause`를 Definition Registry의 key로 사용하고 definition은 `stage`와
    `message`만 소유한다. key와 중복되는 `cause` field 및 override 가능성을 암시하는
    `default_stage`/`default_message` 명칭은 사용하지 않는다.
  - degraded 상태에는 상태·Diagnostic·복구 API만 제공하며 장치 API는
    `SERVER_NOT_READY`를 반환한다.
  - degraded 허용 목록은 authority request/release/status, server/bus status, server
    reset/restart와 bus reconnect로 제한한다. bus rescan과 모든 axis/axes/IO API는
    제외한다.
  - server status는 `initialized`와 typed `initialization_failure`를 사용하고 기존
    `drive_initialized`, `initialization_error`와 `axis_count`를 제거한다. bus status는 runtime이
    없을 때도 응답하되 `available=false`, `connected=false`와 측정 불가능한 field의 `null`을
    사용한다.
  - reset/reconnect는 기존 typed configuration으로 재초기화하고, 설정 재로딩은 process
    restart만 수행한다. 재초기화 중 기존 TCP listener와 client connection은 유지하지 않는다.
  - server reset과 process restart는 Diagnostic 저장소를 초기화한다. bus reconnect는 기존
    `DiagnosticManager`를 유지하고 해결된 Initialization Fault를 resolve까지만 처리하며,
    acknowledge/clear는 RF-005의 공통 Fault API가 담당한다.
  - 초기화 복구는 `BUS_RECONNECT < SERVER_RESET < SERVER_RESTART` 범위 계층으로 정의한다.
    configuration/device-profile은 restart, runtime-creation은 reset, bus-connection과
    device-initialization은 reconnect를 최소 필요 범위로 갖는다. 더 넓은 범위의 명령도
    허용하며 stage별 command 집합을 중복 관리하지 않는다.
  - 생성 함수는 객체를 반환하기 전까지 외부 자원 정리도 소유하고, 반환 후에는 Server
    Session이 AxisRuntime을 소유한다. 실패한 runtime은 idempotent `close()` 후 폐기하여 degraded
    context에는 `runtime=None`만 남긴다.
  - cleanup exception은 원래 Initialization Failure를 대체하지 않고 별도 내부 log로 남긴다.
    `DiagnosticManager`는 Server Session이 소유하며 server reset에서는 교체하고 bus reconnect에서는
    유지한다.
  - exception-to-cause 변환은 전역 exception type이 아니라 명시적인 initialization stage
    boundary를 우선한다. 구체 원인은 검출 지점의 typed `InitializationException(cause)`로
    전달하고 문자열 분석은 사용하지 않는다. Registry message만 API에 노출하며 원본 exception과
    traceback은 최상위 initialization boundary에서 한 번만 기록한다. 예상 가능한 typed
    initialization/communication/device/configuration 실패는 TD-018/TD-026에 따라 traceback
    대신 상세 로그로 기록하며, 예상하지 못한 programming error는 traceback을 유지한다.
- 이유: 전체 runtime 설정이 잘못되어도 사용자가 동일한 API로 실패 원인을 확인하고 복구를
  요청할 수 있어야 하지만, 진단을 위해 불완전한 runtime을 꾸며내거나 설정 snapshot을
  중복 파싱해서는 안 된다.
- 검토한 대안:
  - 모든 설정 실패를 process 종료로 처리하는 방식은 원격 진단과 복구 API를 제공하지 못한다.
  - runtime 재초기화 중 TCP listener와 client connection을 유지하는 hot replacement는
    lifecycle 및 동시성 복잡도를 증가시키므로 채택하지 않는다.
  - bind host를 bootstrap 사용자 설정으로 유지하는 방식은 현재 배포 계약에 불필요하므로
    채택하지 않는다.
- 영향: TD-018에서 bootstrap config, initialization status, degraded context와 오류 주입
  테스트를 구현한다. runtime fault와 연결 유지 복구 정책의 추가 확장은 RF-005가 담당한다.

## DEC-026 공통 Server Runtime 상태와 Initialization 상세 분리

- 상태: `accepted`
- 결정일: 2026-08-25
- 결정:
  - Motion Server의 현재 운전·복구 상태는 `ServerRuntimeState`로 표현한다.
  - 상태 값은 `NORMAL`, `INITIALIZATION_ERROR`, `BUS_DISCONNECTED`, `FAULT` 네 가지로
    고정한다.
  - `ServerSession`이 `ServerRuntimeState`를 소유하고 API 허용 여부와 recovery 경로는 이
    상태를 기준으로 결정한다.
  - `InitializationStatus`는 제거하지 않고 initialization 절차의 성공 여부와
    `InitializationFailure` 상세를 담당한다. 공통 runtime 상태 판정에는 사용하지 않는다.
  - `NORMAL`은 유효한 runtime으로 정상 운전 가능한 상태다.
  - `INITIALIZATION_ERROR`는 초기화 실패로 runtime을 제공하지 않는 degraded 상태다.
  - `BUS_DISCONNECTED`는 운전 중 Bus 연결이 유실되어 cyclic I/O를 중단하고 기존 runtime과
    cache/topology를 유지한 채 reconnect를 기다리는 상태다. runtime 객체의 존재와 EtherCAT
    연결 활성 여부를 동일시하지 않는다.
  - `FAULT`는 runtime은 유지되지만 하나 이상의 Fault 때문에 정상 motion command를
    제한하고 명시적인 recovery가 필요한 상태다.
  - `DiagnosticLevel.FAULT`는 개별 Diagnostic의 심각도이고 `ServerRuntimeState.FAULT`는
    Fault로 운전이 제한된 집계 상태다.
- 이유: `InitializationStatus.initialized`만으로 운전 중 Bus 단절을 표현하면 연결이 끊긴
  runtime에 축 API가 허용될 수 있다. 초기화 결과 상세와 현재 운전 상태를 분리해야 API
  gating, status와 recovery scope를 일관되게 적용할 수 있다. Bus 연결 유실만으로
  cache/topology를 포함한 runtime 객체까지 즉시 폐기할 이유는 없다.
- 검토한 대안:
  - 운전 중 Bus 단절을 `BUS_CONNECTION_FAILED` Initialization Failure로 재사용하는 방식은
    startup 실패와 runtime 장애를 혼합하므로 채택하지 않는다.
  - Bus 단절 즉시 runtime을 `None`으로 만드는 방식은 연결 상태와 runtime 객체 수명을
    불필요하게 결합하고 마지막 topology/cache를 진단에 사용할 수 없으므로 채택하지 않는다.
  - runtime 존재 여부만으로 상태를 추론하는 방식은 recoverable Fault와 정상 상태를 구분하지
    못하므로 채택하지 않는다.
- 영향: RF-005에서 `ServerRuntimeState`와 상태 전이를 구현하고 validator, server/bus status와
  recovery handler가 이를 사용한다. Initialization stage/cause와 TD-018 복구 범위는 그대로
  유지한다.

## DEC-027 WKC Fault와 Bus Transport Disconnect 복구 경계

- 상태: `accepted`
- 결정일: 2026-08-25
- 결정:
  - 연속 WKC mismatch는 EtherCAT cyclic exchange가 가능한 `FAULT`로 분류한다.
    cyclic exchange는 유지하되 정상 motion command를 제한한다. WKC 조건이 정상화되면
    Diagnostic을 resolve하지만 `fault_reset`으로 내부 acknowledge되어 clear되기 전까지
    runtime 상태는 `FAULT`를 유지한다.
  - transport exception 또는 연결 유실로 cyclic exchange가 불가능하면
    `BUS_DISCONNECTED`로 전환한다. AxisRuntime, DeviceManager, parameter cache와
    MotionController는 유지하고 EtherCAT transport 연결만 닫는다.
  - `system/bus/reconnect`는 같은 AxisRuntime에서 transport 연결, device initialization과
    process data를 다시 구성한다. AxisRuntime 전체와 `DiagnosticManager`를 다시 만드는
    복구는 `system/server/restart`만 사용한다.
  - Bus reconnect는 자동 재시도하지 않고 사용자 명령으로 시작하며 `NORMAL` 상태에서는
    거부한다.
  - 연속 WKC mismatch에서는 slave transport 상태를 추가 확인한다. slave가 존재하면 WKC
    Fault, slave가 사라졌으면 `BUS_DISCONNECTED`로 분류한다.
  - Bus 상태 변화는 EtherCAT lifecycle이며 TCP listener/client lifecycle과 연동하지 않는다.
    Bus 상태 변화만으로 TCP listener/client를 종료하지 않는다. 다만 동기 recovery 중
    Heartbeat timeout에 의한 client 연결 단절은 DEC-056에 따라 허용한다.
- 이유: WKC 불일치와 transport 단절은 복구 가능 범위가 다르다. 연결 유실만으로 서버의
  topology/cache/control 객체까지 폐기할 필요가 없으며, 같은 runtime에서 transport만
  복구해야 reconnect와 server restart의 의미가 구분된다. Bus와 TCP는 독립 transport다.
- 검토한 대안:
  - WKC mismatch마다 Bus를 재생성하는 방식은 일시적인 process data 불일치에 비해 복구
    범위가 지나치게 크므로 채택하지 않는다.
  - Bus disconnect에서 AxisRuntime을 즉시 폐기하는 방식은 reconnect를 사실상 server reset과
    같게 만들므로 채택하지 않는다.
  - 무제한 자동 reconnect는 반복 장애와 commissioning 중 상태를 숨길 수 있어 채택하지 않는다.
- 영향: RF-005에서 cyclic boundary가 두 오류를 분류하고 runtime state/API gating을 변경한다.
  reconnect 성공 후 OD parameter refresh와 projection은 TD-025 계약으로 연결한다.

## DEC-028 공개 Fault Reset과 내부 Diagnostic Acknowledge 분리

- 상태: `accepted`
- 결정일: 2026-08-25
- 결정:
  - 공개 API에는 `acknowledge` 명령을 만들지 않고 source별 `fault_reset`을 사용한다.
  - `system/server/reset`은 제거하고 Server 전체 복구는 `system/server/restart`만 사용한다.
  - `system/axis/fault_reset`과 `system/axes/fault_reset`은 선택된 Axis Fault를 내부적으로
    acknowledge하고 CiA 402 Fault Reset을 수행한다.
  - `system/bus/reconnect`는 Bus Fault acknowledge와 transport reconnect를 함께 수행한다.
  - `system/server/restart`는 process와 Diagnostic 저장소를 새로 만들므로 별도 acknowledge를
    수행하지 않는다.
  - recovery 동작 없이 자동 resolve될 수 있는 Fault를 위해 `system/server/fault_reset`과
    `system/bus/fault_reset`을 제공한다. 이 명령은 해당 source의 모든 활성 Fault를 내부적으로
    acknowledge한다.
  - 향후 `system/io/fault_reset`은 IO source Fault acknowledge를 기본으로 하고 실제 장치 복구
    동작은 RF-003에서 확장한다.
  - API는 `diagnostic_id`를 요구하지 않는다. 명령으로 지정한 대상의 모든 활성 `FAULT`가
    대상이며 `ALARM`은 제외한다. 예를 들어 axis 2를 지정하면 axis 2에서 활성화된 여러 Fault
    code를 함께 처리하며 다른 Axis의 Fault는 건드리지 않는다.
  - 내부 Diagnostic 모델의 `acknowledged_at`, resolve와 latching clear 계약은 그대로 유지한다.
- 이유: 사용자가 opaque Diagnostic 발생 ID를 선택해 acknowledge하는 방식은 복잡하다. 산업용
  장치에서 Fault Reset은 사용자의 확인과 복구 요청을 함께 나타내므로 source/device를 지정하는
  API가 더 직관적이다.
- 검토한 대안:
  - `system/diagnostic/acknowledge`와 `diagnostic_id` 단건 계약은 내부 모델을 사용자에게 과도하게
    노출하므로 채택하지 않는다.
  - `reset`과 `acknowledge`를 별도 명령으로 두는 방식은 동일 Fault에 두 번의 사용자 동작을
    요구하므로 채택하지 않는다.
- 영향: RF-005에서 기존 `system/axis/reset`, `system/axes/reset`을 `fault_reset`으로 변경하고
  Server/Bus fault-reset handler와 source 단위 DiagnosticManager 연산을 구현한다. backward
  compatibility는 제공하지 않는다. Initialization recovery scope는 `BUS_RECONNECT <
  SERVER_RESTART` 두 단계로 단순화한다.

## DEC-029 Recovery 실행·완료와 Parameter Refresh 경계

- 상태: `accepted`
- 결정일: 2026-08-25
- 결정:
  - `system/bus/reconnect`와 `system/axis/restart`는 recovery와 후속 검증이 완료된 뒤
    Success/Fail을 반환하는 동기 명령으로 구현한다. `system/server/restart`만 응답 후 process가
    종료되는 비동기 명령으로 유지한다.
  - latching Fault가 실제 조건 해제로 resolve되어도 `fault_reset`을 통해 내부 acknowledge되어
    clear되기 전에는 관련 runtime/device를 정상 운전 상태로 복귀시키지 않는다.
  - recovery 실패는 `BUS_CONNECTION_LOST`, `BUS_RECONNECT_FAILED`, `AXIS_RESTART_FAILED`로
    구분한다. `PARAMETER_REFRESH_FAILED`의 정의와 발생은 TD-025가 소유한다.
  - recovery 후 parameter 동기화는 범용 event bus 없이 명시적인 동기
    `refresh_after_recovery(runtime, recovery_type, affected_axes)` 경계로 연결한다. refresh 성공
    후에만 recovery를 완료하고 실패하면 `FAULT`를 유지한다.
  - Bus reconnect는 모든 Axis, Axis restart는 해당 Axis를 refresh 대상으로 한다.
  - recovery parameter refresh는 PRE-OP에서 수행한 뒤 OP에 진입한다. OP 진입 후 blocking SDO
    refresh로 cyclic PDO watchdog을 발생시키지 않는다.
  - recovery 완료 전 expected WKC와 같은 process data가 3회 연속 수신되는지 검증한다.
    상태 입력만 들어오고 출력 PDO가 승인되지 않는 상태는 recovery 완료로 보지 않는다.
  - timeout은 공통 설정의 양수 초 단위 값으로 두며 기본값은 Bus reconnect 10초, Axis restart
    30초로 한다.
  - startup Bus 연결 실패에서는 runtime을 새로 구성하고, 운전 중 Bus 단절에서는 기존
    AxisRuntime을 유지한 채 transport만 reconnect한다.
  - 별도 recovery worker는 두지 않는다. 동기 recovery 동안 같은 server loop의 다른 API 처리는
    일시 정지한다. TCP listener는 유지하지만 client 연결 및 authority 보존은 보장하지
    않으며, 복구 중 연결 단절에는 DEC-056과 기존 owner 연결 종료 안전 처리를 적용한다.
  - TD-056부터 Axis restart는 대상 축과 같은 Bus의 전축 Servo Off와 공통 정지가
    확인된 경우에만 접수한다. 조건 미충족 요청은 즉시 거부한다. recovery 후 Enable은
    명시적 사용자 명령으로 수행한다.
  - Axis restart가 의도적으로 발생시키는 transport 단절은 성공 경로에서 Bus Fault로 생성하지
    않는다. Axis restart coordinator가 slave 재발견, process image 재구성, OP 및 WKC 검증까지
    같은 요청 안에서 수행하므로 별도 Bus reconnect도 요구하지 않는다. 이 내부 복구가 실패해
    `BUS_DISCONNECTED`가 된 경우에만 후속 `system/bus/reconnect`를 사용한다.
  - timeout의 남은 시간은 connect와 OP 전이에 전달한다. worker 없이 이미 실행 중인 native/SDO
    호출을 강제로 중단하는 hard timeout은 보장하지 않는다.
- 이유: recovery 완료 전 Success를 반환하면 별도 진행 상태와 notification이 필요하고 client가
  실제 복구 결과를 알기 어렵다. 또한 연결 복구 후 장치 OD와 cache가 다르면 즉시 정상 운전을
  허용할 수 없다. latching Fault는 사용자 Fault Reset까지 운전을 막아야 한다.
- 검토한 대안:
  - 조건이 resolve되면 Fault Reset 없이 자동 `NORMAL`로 복귀하는 방식은 latching 안전 계약과
    맞지 않아 채택하지 않는다.
  - 범용 recovery event bus는 현재 단일 process의 명시적 순차 복구에 비해 복잡하므로 채택하지
    않는다.
  - 별도 recovery worker는 recovery 중 status/안전 명령 동시 처리에 유리하지만 lifecycle과
    동기화 복잡도를 늘리므로 현재 범위에서는 채택하지 않는다.
- 영향: RF-005 recovery coordinator와 설정 모델, Diagnostic definition 및 상태 전이 테스트에
  적용한다. TD-025는 동기 refresh 구현과 cache invalid Diagnostic을 제공한다.

## DEC-030 프로젝트 저장소와 설치 경로를 Motion Server 명칭으로 직접 전환

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - GitHub repository는 `IlgonKo/motion-server`를 사용한다.
  - Windows repository root는 `C:\Users\Festo\Documents\motion-server`, Linux repository
    root는 `/home/festo/Documents/motion-server`를 사용한다.
  - 이전 경로 alias나 fallback은 제공하지 않고 script·문서·checkout을 새 경로로 직접 전환한다.
  - Linux checkout은 GitHub clone과 fast-forward pull로 갱신하고 host별 `.env`는 Git에서 제외한다.
    대상 checkout을 삭제하는 Windows archive sync는 사용하지 않는다.
  - Docker/systemd 실행 식별자는 TD-020, ROS 전용 식별자는 RF-008에서 변경한다.
- 이유: 외부 배포 전이므로 두 경로를 병행 지원하는 것보다 프로젝트명과 실제 checkout 경계를
  일치시키는 편이 설치·동기화·장애 대응을 단순하게 유지한다.
- 영향: TD-019는 GitHub rename, remote 갱신, Windows/Linux 경로 migration과 rollback을 함께
  검증한다. rollback은 compatibility layer가 아니라 directory와 repository 이름을 이전 상태로
  되돌리는 절차다.

## DEC-031 Motion Server 실행 식별자를 호환 계층 없이 직접 전환

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - Docker image/container는 `motion-server:dev`와 `motion-server`, Compose project는
    `motion-server`를 사용한다.
  - Axis/IO Panel 공용 image는 `motion-server-control-panel:dev`를 사용한다.
  - systemd unit은 `motion-server.service`를 사용한다.
  - 외부 배포 전이므로 이전 identifier alias, fallback 및 deprecation 기간을 두지 않는다.
  - 이전 resource는 migration 시 한 번 명시적으로 중지·삭제하고 운영 script는 신규 이름만 다룬다.
  - ROS 전용 image/container/environment identifier는 RF-008 범위로 유지한다.
- 이유: 신규·이전 identifier를 함께 지원하면 cleanup과 장애 진단 경로가 계속 이중화된다.
- 영향: TD-020은 Compose, host script, systemd installer, 문서와 legacy naming 검사를 직접
  전환한다. 기존 설치는 문서화된 일회성 cleanup 후 신규 service를 설치해야 한다.

- 후속 결정(2026-12-08): DT Demo의 스크립트 구조를 참조해 Linux Docker 실행 도구를
  `scripts/docker/linux`, Windows Docker Mock 실행 도구를 `scripts/docker/windows`로 구분한다.
  각 환경에 `start/stop/rebuild/common` 진입점·공통 파일을 둔다. Windows native는
  `scripts/windows/start.ps1`, Linux host CPU 설정은 `scripts/linux/isolate_cpu.sh`를 사용한다.
  이전 경로 alias 없이 문서·호출·테스트를 함께 이동한다.
  Windows Docker는 Mock 시험용이며 실제 EtherCAT은 기존 Windows native/Linux Docker에서 실행한다.
  서버 API·서비스 등록 계약·장치 설정 형식은 변경하지 않는다.

## DEC-032 Startup INFO 로그는 적용 중인 Server Runtime 요약만 제공

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - 초기화 성공 로그는 `Motion Server initialized`와 server/runtime 공통 field만 출력한다.
  - DC detail은 DC와 phase lock의 실제 활성 조건에 따라 단계적으로 포함한다.
  - CSP detail은 startup motion mode가 CSP일 때만 포함한다.
  - 축별 scale, OD readback, statusword, software limit와 actual position은 초기화 요약에서 제외한다.
  - 정상 listening 로그는 bind endpoint만 출력하고 초기화 요약의 `backend`와 `axes`를 반복하지 않는다.
  - startup summary formatter는 typed configuration과 axis count만 입력받고 device/runtime 객체에
    의존하지 않는다.
- 이유: 비활성 설정 원본과 장치 상태 배열을 server lifecycle 로그에 함께 표시하면 실제 적용
  상태를 오인하고 핵심 startup 결과를 찾기 어렵다.
- 영향: 상세 축 상태는 feedback/status API, startup validation 실패는 기존 warning/error,
  실행 중 상세 진단은 명시적인 diagnostics/debug log가 계속 담당한다.

- 2026-10-26 보완: 상태 이벤트(`MOTION_SERVER_STATUS_LOGS`)와 주기 축 진단
  (`MOTION_SERVER_AXIS_STATUS_LOGS`, 기본 `0`)을 독립 제어한다.
  `MOTION_SERVER_AXIS_STATUS_LOG_PERIOD`는 주기 축 진단에만 적용한다.

## DEC-033 Control Panel topology와 Server health는 주기 feedback에서 확정

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - `system/feedback`은 process data와 함께 공통 `server_health` 및
    `process_data_valid`를 제공한다.
  - 정상, Bus 단절과 초기화 실패 상태 모두 TCP 연결과 feedback 전송을 유지한다.
  - Bus 단절 feedback은 마지막 process data 배열을 유지하되 유효하지 않다고 표시하고,
    runtime이 없는 초기화 실패 feedback은 빈 배열을 제공한다.
  - Axis Panel은 상시 연결의 첫 비어 있지 않은 feedback 배열로 topology를 한 번만 확정한 뒤
    full status로 단위·설정·metadata를 보완한다.
  - UI 생성 후 topology 변경은 동적 재구성하지 않고 Panel 재시작 대상으로 처리한다.
  - 공통 feedback에는 축별 Diagnostic 목록을 넣지 않는다. 선택 축의 상세 Diagnostic은
    `system/axis/status`로 조회한다.
- 이유: 별도 bootstrap 연결과 Server status polling 없이도 두 Control Panel이 연결 lifecycle,
  process data 유효성 및 Server 상태를 일관되게 판단해야 한다.
- 검토한 대안: `system/server/status` 저주기 polling은 feedback과 상태 전달 경로가 이중화되고,
  endpoint 변경 때 UI를 동적으로 재구성하는 방식은 축별 Tk 상태와 진행 중 제어를 안전하게
  이전하기 어렵기 때문에 선택하지 않았다.
- 영향: feedback payload는 작고 공통적인 health projection만 추가한다. Axis 상세 오류는 선택
  시점과 health/recovery 변화에만 별도 요청하며, stale process data에서는 motion UI와 trace
  갱신을 제한한다.

## DEC-034 Virtual OD Bridge는 장치 명령의 의미를 소유하지 않음

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - Virtual OD Model은 profile/ESI 기반 definition과 runtime value를 소유한다.
  - Virtual OD Bridge는 공통 Virtual Device 영역에서 SDO의 index/sub-index와
    `PDO_Configuration`의 RxPDO/TxPDO mapping을 raw PDO payload와 OD Model 사이에 연결한다.
  - SDO encode/decode와 access 검증, raw RxPDO payload-to-OD 및 OD-to-raw TxPDO payload 변환을
    담당하고 PdoCodec이나 장치별 PDO 객체를 참조하지 않는다.
  - MockMaster와 PySOEMMaster는 공통 `MasterPdoRuntime`에서 RxPDO/TxPDO 객체,
    `DeviceProfile.pdo_codec`과 cycle별 raw snapshot을 소유한다.
  - 두 Master는 `prepare`에서 RxPDO를 encode하고 `send`에서 output snapshot을 확정하며
    `receive`에서 raw input을 TxPDO로 decode한다.
  - `PDO_Configuration`의 생성 시점 주입은 Master/Bridge의 변환 규칙을 제공할 뿐 device
    configuration을 대신하지 않는다. Mock와 PySOEM 모두 PRE-OP에서 같은 DeviceProfile
    process-image 준비 sequence를 실행하고, PDO assignment/mapping SDO write와 readback 검증 후
    Master-side mapping을 확정한다.
  - MockSlave는 raw PDO/SDO endpoint로서 raw RxPDO를 Bridge에 전달하고 Model_Update 이후 raw
    TxPDO를 반환하며 PDO 객체나 codec을 소유하지 않는다.
  - OD 값 codec은 실축 CMMT PDO와 Virtual SDO adapter가 공통으로 사용한다.
  - reset, parameter save, AP parameter와 IO-Link ISDU 같은 command role을 Bridge에서 해석하지 않는다.
  - Motion Server와 DeviceProfile이 Mock/PySOEM 공통 command sequence를 소유한다.
  - Virtual Device는 PDO 객체나 OD write callback을 받지 않는다. Model_Update command 시점에
    현재 OD 상태를 반영하여 실제 장치의 내부 반응과 물리 model을 갱신한다.
  - MockSlave는 OD 반영과 Model_Update 순서만 조정하고 장치별 의미를 알지 않는다.
- 이유: Bridge에 장치별 sequence와 role 분기가 누적되면 CPX 등 새로운 Virtual Device를 추가할
  때 Object Access 계층이 장치 behavior 계층으로 변질되고 실축과 가상 장치의 command sequence가
  이중화된다.
- 영향: RF-001은 Servo 패키지에 의존하지 않는 raw MockSlave와 공통 OD Bridge를 재사용한다.
  기존 `CPXPdoConfiguration`과 `CPXPdoCodec`을 그대로 재사용하고, CPX의 OD mapping은 해당
  configuration이 제공한다. CPX 고유 반응은
  `VirtualCpxApDevice.model_update()`에 구현한다. 새로운 장치 명령은 Bridge 분기가 아니라
  DeviceProfile의 공통 sequence와 Virtual Device Model_Update 반응으로 추가한다.

## DEC-035 Virtual CPX의 OD, Module 및 Process Data 모델

- 상태: `accepted`
- 결정일: 2026-08-26
- 결정:
  - Virtual CPX는 ESI와 기존 `CPXApModule` metadata로 동작하는 공통 `VirtualApModule` 목록을
    소유하며 DI/DO/DIO/AI/AO/AIO마다 장치 class를 만들지 않는다.
  - Analog 값은 PDO raw integer로 유지하고 범위 밖 값은 clamp하지 않고 거부한다.
  - OD Model은 CPX station ESI OD, 설정된 module의 slot-dependent OD와 선택된 process-image
    assignment/mapping만 생성한다. `0x6F00`과 `0x7F00`은 ESI와 같은 16-byte block으로 보관한다.
  - output process image가 module output의 단일 원본이고, 독립된 virtual module input state가
    input의 단일 원본이다. Model_Update에서 두 상태를 반영하며 자동 loopback하지 않는다.
  - IO-Link process data는 port별 raw byte buffer까지만 제공한다. 실제 AP/ISDU parameter 공간은
    RF-013, 외부 input 조작 API는 RF-014에서 구현한다.
  - 신규 Virtual CPX 생성은 모든 process/module state를 초기화한다. I/O reset/restart command는
    RF-003, runtime 상세 Diagnostic과 fault injection은 RF-012에서 구현한다.
- 이유: 실장치의 ESI/OD/process-image 구조를 유지하면서도 module별 반복 class, mock 전용 command와
  후속 parameter·simulation·diagnostic 기능의 책임 누수를 방지하기 위해서다.
- 검토한 대안: 채널별 가상 OD, module type별 class, output-input 자동 loopback과 RF-001의 mock 전용
  reset/fault injection은 실제 장치 의미와 달라지고 기능 범위를 불필요하게 넓히므로 선택하지 않았다.
- 영향: RF-001은 정상 상태의 Virtual CPX station, generic module state, raw process data와 내부 input
  injection 경계까지만 구현한다. RF-003, RF-012, RF-013과 RF-014는 이 모델을 확장하되 Bridge와
  MockSlave의 책임은 변경하지 않는다.

## DEC-036 Virtual I/O Simulation API 경계

- 상태: `accepted`
- 결정일: 2026-08-27
- 결정:
  - `system/simulation/io/input_write`, `input_reset`의 별도 namespace를 사용한다.
  - 입력 상태 읽기는 실장치와 가상장치 모두 일반 `system/io/input_read`를 사용한다.
    `system/simulation/io/input_read`는 일반 input read와 중복되므로 공개 API에서 제거한다.
  - API는 backend가 `mock`일 때만 사용할 수 있다.
  - DI는 JSON boolean, AI는 PDO raw integer, IO-Link는 module 전체 input process-data raw payload로
    설정한다. IO-Link port별 분할은 초기 범위에서 제외한다.
  - Simulation input은 외부 환경 자극이므로 Motion Server command authority를 요구하지 않는다.
    여러 client가 쓰면 서버가 처리한 마지막 값이 적용된다.
  - 입력은 cycle 사이에 유지하고 명시적 reset까지 보존한다. virtual device가 bus reconnect 또는
    server restart로 재생성되면 기본값으로 초기화한다.
  - reset은 I/O id를 필수로 받고 optional slot으로 station 전체 또는 module 하나를 초기화한다.
  - IO Control Panel은 backend/capability를 미리 조회하지 않고 DI checkbox, AI 정수와 IO-Link
    hexadecimal payload 조작 화면을 항상 노출한다. 실제 write/reset 요청이 성공하면 반영하고,
    real backend처럼 미지원 대상이면 서버의 `UNSUPPORTED_OPERATION` 응답을 그대로 표시한다.
  - Node-RED의 `03 I/O Control`과 `04 Virtual I/O Simulation` flow 분리는 Desktop IO Control Panel의
    Virtual Input Simulation 화면을 제거하거나 숨기는 결정으로 해석하지 않는다. Desktop IO Control
    Panel은 Virtual Input Simulation 화면을 항상 노출하며, backend 정보나 simulation availability를
    일반 status/feedback에 추가하지 않는다.
- 이유: 일반 운전 API와 virtual environment 입력 조작을 분리하고 실제 EtherCAT 장치에 simulation
  값이 전달될 가능성을 차단하면서 제어 client와 simulator가 동시에 동작할 수 있게 하기 위해서다.
- 검토한 대안: 일반 I/O output authority 공유는 simulator의 독립 실행을 막고, 별도 simulation
  authority는 초기 범위에 비해 복잡하다. IO-Link port별 API는 IODD layout 의존성이 추가되므로
  module raw payload 이후로 미룬다.
- 영향: RF-014 handler는 MockMaster의 virtual-device 접근과 RF-001 input injection만 사용한다.
  MockSlave, VirtualOdBridge, 일반 I/O feedback 및 실장치 DeviceProfile 계약은 변경하지 않는다.

## DEC-037 Python 통신 모듈과 Node-RED Scenario Flow의 책임 분리

- 상태: `accepted`
- 결정일: 2026-08-27
- 결정: RF-002의 Python reference client는 재사용 가능한 최소 통신 모듈만 제공하고 scenario별
  Python script를 만들지 않는다. 사용자 scenario는 Node-RED의 공통 연결/request/feedback node를
  조합한 flow로 제공한다. Custom Node는 Connection, Connection Control, Request, Feedback,
  Connection Status의 5종으로 제한하고 기능별 API 사용법은 scenario Subflow/Flow로 제공한다.
  Connection은 Config Node로
  구현하여 이를 선택한 모든 node가 하나의 TCP 연결과 authority/correlation 상태를 공유한다. 두
  결과물은 새 `reference_clients` 폴더 아래의 독립 Python 및 Node-RED package로 구성한다.
- 이유: 단일 예제마다 통신 코드를 복제하지 않으면서도 모든 API를 전용 method로 감싸는 대형 SDK와
  application별 업무 로직으로 범위가 확장되는 것을 방지해야 한다.
- 영향: authority, axis motion, I/O, parameter access와 Virtual I/O simulation의 실행 순서는
  Node-RED scenario flow 또는 Python client 외부 application이 소유한다. Python client와 Node-RED
  node는 동일한 JSON API 및 correlation 계약을 따른다. 연결이 끊어지면 미완료 요청을
  모두 실패 처리하고 자동 재전송하지 않으며, 재연결 후 application이 필요한 명령을 새 요청으로
  명시적으로 실행한다. 연결 단절로 해제된 command authority도 자동으로 다시 획득하지 않고
  application이 server 상태를 확인한 뒤 명시적으로 요청한다. 비동기 `system/feedback`은 전용 queue로
  전달하고 TCP 수신 thread에서 사용자 callback을 직접 실행하지 않는다. queue가 가득 차면 가장
  오래된 feedback을 제거하고 최신 값을 보존하며 request response는 별도 correlation 경로에서
  손실 없이 처리한다. queue 기본 크기는 100개로 두고 client 생성 인자로만 조정하며 서버 설정에는
  추가하지 않는다. 공개 요청 API는 동기 `request()`로 유지하되 여러 thread의 동시 호출을 지원한다.
  송신은 lock으로 직렬화하고 각 호출은 고유 `request_id`로 독립 대기하며 `async/await` API는 초기
  범위에서 제외한다. client는 message 복사본에 session prefix와 단조 증가 번호 기반 문자열
  `request_id`를 자동 부여하고 caller의 직접 지정은 거부한다. 같은 client instance는 재연결 후에도
  번호를 계속 증가시킨다. 기본 request timeout은 5초로 하고 client와 개별 요청에서 변경할 수 있게 한다.
  timeout된 pending 요청과 이후 도착한 response는 폐기하지만 TCP 연결은 유지하며, 장시간 명령은
  caller가 더 긴 timeout을 명시한다. `start()`는 background connection thread를 시작하고 고정
  1초 간격으로 최초 연결 및 단절 후 재연결을 시도한다. 미연결 `request()`는 즉시 실패하며 application은
  `wait_connected()`로 연결을 기다릴 수 있다. `stop()`은 재연결을 중단하고 socket을 정리한다.
  연결 단절 시 feedback queue를 비우고 재연결 후 새 feedback만 제공하며 연결 상태는
  `is_connected`와 `last_error`로 별도 노출한다. synthetic feedback은 만들지 않는다. 서버 `Fail`
  envelope는 API response dict로 반환하고 Python exception은 client 자체의 연결, timeout과 사용
  실패에만 적용하며 서버 Failure code별 exception 계층은 만들지 않는다. API command마다 Custom
  Node를 만들지 않으며 반복 사용성이 확인된 Subflow만 후속 검토를 거쳐 기능 Node로 승격한다.
  Request node는 `msg.payload.cmd`만 command 식별자로 사용하고 caller의 `msg.topic` 및 다른 property를
  보존한다. Feedback과 Connection Status만 각각 `system/feedback`, `motion-server/connection` topic을
  설정한다. Request의 첫 번째 출력은 서버 Success/Fail response를 모두 전달하고 두 번째 출력은
  client transport failure만 전달한다. 원본 request payload는 복제하지 않고 caller topic/property만
  보존한다. client error payload는 type, code, message, request id와 command만 제공하며 초기 code는
  `not_connected`, `connection_lost`, `request_timeout`, `invalid_client_request`로 제한한다.
  Connection Status는 시작 시 현재 상태를 한 번 내보내고 이후 connected 값이 바뀔 때만 출력한다.
  payload는 connected와 last_error만 제공하며 반복 retry event나 추가 lifecycle state를 만들지 않는다.
  여러 Motion Server는 각각 별도 Connection Config를 사용하여 socket, authority, request counter와
  재연결 상태를 격리한다. Config UI는 Name, Host(127.0.0.1), Port(15000), Default Request Timeout(5초)을
  제공하며 재연결 주기는 노출하지 않는다. Request Node는 optional timeout override를 설정으로만
  제공하고 Feedback/Connection Status Node는 Name과 Config 선택만 가진다.
  기존 Control Panel용 공통 protocol(현재 `control_panel/common/protocol`, DEC-054), Axis/IO client와 장비 자료용 `Reference` 폴더는
  변경하지 않는다. 기존 client 이관은 새 package 안정화 후 별도 TD에서 검토한다.
  Node-RED example의 connection/status와 authority는 하나의 공통 기반 Flow 및 Dashboard로 제공하고
  Axis, I/O, parameter access, Virtual I/O simulation은 기능 Scenario Flow로 제공한다. 공통 Flow만
  하나의 Connection Config와 Dashboard Base/Theme을 소유하고 나머지 모든 Flow가 이를 참조하여
  중복 socket, Dashboard와 authority 충돌을 방지한다. 공통 Dashboard는 기존 Control Panel 상단과
  유사한 compact 제어 바로 구성하고 Host/Port, connect/disconnect, authority toggle, Bus Reconnect,
  Server Fault Reset, Server Restart와 feedback 기반 Motion Server Status를 한 영역에 표시한다. 수동
  disconnect는 다음 connect까지 자동 재연결을 중지한다. 각 기능 Flow는 별도 파일로 관리하되 공통
  Flow를 먼저 import한다.
  Axis flow는 선택 축의 actual position과 actual velocity만 graph로 표시한다. graph는
  `@flowfuse/node-red-dashboard`의 `ui-chart`를 사용하고 legacy `node-red-dashboard`는 지원하지 않는다.
  모든 feedback을 반영하되 최근 500개 sample만 유지하고 축 선택 변경과 연결 단절 시 graph를
  초기화한다. 첫 feedback으로 축 수를 정하고 status의 axis name 또는 `Axis N` fallback을 사용한다.
  상태 변경 명령은 수동 입력으로만 실행하고 deploy 시 자동 실행하지 않는다.
  I/O flow는 기존 I/O Control Panel에서 Virtual Input Simulation을 제외한 device/module 상태, Raw Image,
  Digital Output과 EC/AP/IO-Link parameter 기능을 Dashboard로 제공한다. Virtual Input Simulation은 별도
  Flow만 소유하고 I/O Control Flow에는 `system/simulation/io/*` 요청을 포함하지 않는다. Axis parameter는
  Axis Control Dashboard가, I/O parameter는 I/O Control Dashboard가 각각 소유하므로 별도 Parameter
  Access Flow는 두지 않는다.
  `05 Sample Motion Sequence`는 새 Sequence custom node나 하나의 통합 상태 머신을 제공하지 않는다.
  `01`~`04`의 기존 Request/Feedback 및 I/O 계약을 표준 Node-RED node로 조합하는 방법을 보여주는
  application example로 유지하고, 명령과 완료 조건은 단계별 node로 노출하여 사용자가 직접 변경한다.

## DEC-038 IO-Link input은 IODD 기반 공통 디코더로 해석

- 상태: `accepted`
- 결정일: 2026-08-31
- 결정:
  - 포트별 `inputs.io_link_channels[]`에 raw `data`, `qualifier`, `decode_status`, `decoded`를 제공한다.
    별도 qualifier 배열은 제거하고 module 전체 raw와 output 응답은 유지한다.
  - IODD의 기본 숫자/Boolean 타입 및 flat Record/DatatypeRef를 공통으로 해석한다.
    센서별 하드코딩은 하지 않으며 미지원 구조는 `unsupported`와 `decoded: null`로 표시한다.
  - 숫자 Condition value/표시 이름, subindex 식별자, 값·단위·inactive 포함 상태 bit를 매 응답에 제공한다.
    알 수 없는 단위는 null, 원시 데이터는 padding까지 보존한다. 표시 반올림은 하지 않는다.
  - IODD metadata는 모델 구성 시 준비하며 주기 경로는 유효 길이의 raw bytes만 처리한다.
    미설정은 `not_configured`, 무효 qualifier/공통 process-data/길이 부족/비정상 float는
    `invalid_data`로 구분한다. 한 포트의 문제로 다른 포트나 Feedback을 중단하지 않는다.
  - status/input-read 등 공통 snapshot에 동일하게 적용한다. 출력 encoding, 장치 profile 자동 변경,
    센서 bit의 Diagnostic 자동 승격, 신규 UI와 AP/ISDU 동작 모델은 포함하지 않는다.
- 이유: Client마다 IODD 해석을 중복하지 않고 실장치/가상장치 모두 같은 raw 해석 경로를 사용하기 위해서다.
- 영향: DEC-011의 unsupported metadata 정책 중 RF-015 input decoding은 startup을 실패시키지 않고
  포트 상태로 보고한다. DEC-009의 lightweight 정책에도 불구하고 초기 RF-015는 이름·단위를 함께
  보내는 계약을 선택하며 payload/처리 시간은 회귀 검사한다. 상세 타입·유효성·단위 계약은
  [RF-015](tasks/rf/RF-015-io-link-feedback-decoding.md)에 기록한다.

## DEC-039 Runtime Parameter Cache와 Persistent Parameter Store 분리

- 상태: `accepted`
- 결정일: 2026-09-04
- 결정:
  - Runtime Parameter Cache는 실행 중 서버 제어, status/API projection과 recovery 후 정합성을 위한
    현재값/validity 모델로 둔다. CMMT Axis뿐 아니라 CPX station/module parameter와 IO-Link ISDU
    parameter까지 표현할 수 있는 device-wide 구조를 사용한다.
  - 2026-11-24 수정: 저장 대상은 장치 profile이 정의하고 저장 시점은 가상장치 모델이 장치별 동작에 따라 결정한다.
    공통 Persistent Store는 모델이 전달한 파라미터 저장·변경 이력·조회를 담당하며 장치 명령을 해석하지 않는다.
  - 가상장치 초기화가 저장값을 OD/AP/ISDU 공간에 복원한다. CPX 저장 동작은 장치 모델 구현에서 다룬다.
    모든 장치를 parameter_save 명령에서만 저장하도록 제한하는 기존 규칙은 대체한다.
  - 서버 재시작 시 virtual device는 기본 OD를 먼저 초기화한 뒤 Persistent Store 값을 적용하고,
    Runtime Cache는 적용된 device state readback으로 다시 구성한다.
  - 2026-11-24 확정: 초기화는 서버 종료 상태에서 CLI의 Factory Reset 하나로 제공한다. 다음 기동 시
    기본값을 사용하고 Reset 이력과 과거 revision을 유지한다. 저장소가 서버에서 사용 중이면 거부한다. 공개 TCP API, 개별 Runtime/Store reset, purge는 제공하지 않는다.
  - RF-017 1차는 공통 저장소·CLI와 가상 CMMT의 기존 Non-PDO 초기 설정 20개 OD로 한정한다.
    Profile velocity 0x6081은 제외한다. CPX는 후속 단계, AP/IOL은 RF-013 재개 시 연결한다.
  - Factory Reset 후 기본값은 현재 선택한 non_pdo_configuration preset이며 새 저장 요청 전 snapshot을 자동 생성하지 않는다.
  - storage_id는 가상장치 설정의 고유 ID로 명시하고 통신 index와 분리한다. 변경 시 새 장치로 취급한다.
    메인 설정 MOTION_SERVER_VIRTUAL_DEVICE_STORAGE_IDS에 slave_index:storage_id 목록으로 지정한다.
    ID는 영문 소문자/숫자/_/-를 허용하며 중복 slave·중복 ID·존재하지 않는 slave는 오류다.
    BUS 문법은 유지하며 AP/IOL 하위 장치 독립 ID는 RF-013 연계 시 결정한다.
  - MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_PATH로 인스턴스별 SQLite 파일을 명시한다. 상대 경로는 메인 설정 파일 기준이다.
  - MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_ENABLED 기본값 0으로 활성화를 별도 제어한다. 비활성화는 파일을 삭제하지 않는다.
    활성화 시 경로/ID를 검증하며 비활성화 중 저장 명령은 성공으로 처리하지 않는다. 실장비 저장에는 영향을 주지 않는다.
  - CLI 1차는 list/history/show/factory-reset, 기본 출력 및 --json이다. 이력 자동 삭제 없음.
    list/history/show는 서버 실행 중에도 commit 완료된 revision만 읽기 전용으로 조회한다.
    과거 revision 복원, diff, export/import, purge는 1차에서 제외한다.
  - 동일 저장 대상·타입·값·정의 정보의 재저장은 revision 없이 성공한다. 변경 시 snapshot 전체를 transaction으로 저장한다.
  - 2026-11-24 추가 확정: 전용 worker 비동기 저장. PDO/Model_Update는 snapshot 전달과 완료 확인만 수행하며 API Success는 commit 이후 반환한다. 실패 시 이전 저장본/현재값 유지, 자동 재시도 없음.
  - 새 가상장치 생성 때 최신 저장본을 전체 검증 후 복원한다. 저장본 없음은 기본값, 손상/불일치/읽기 실패는 초기화 실패다.
  - 2026-11-24 수정: 가상장치는 실장치와 같은 OD 구조로 파라미터를 관리한다.
    가상/실장비 간 이전은 외부 애플리케이션 책임이며 Motion Server에 apply/verify 기능을 추가하지 않는다.
  - 2026-11-24 추가 결정: 실장비 snapshot 저장·백업·변경 이력도 외부 애플리케이션 책임이다.
    RF-017의 영구 저장·이력·복원은 가상장치 파라미터에 한정하며 기존 실장비 접근/cache/save는 유지한다.
  - 실장비 내부 non-volatile save와 서버 Persistent Store 저장은 별도 동작과 별도 결과로 보고한다.
- 이유: 실행 중 제어용 cache와 변경 이력/재시작 복원용 저장소를 섞으면 주기 제어 경로가
  영구 저장 정책에 의존하고, 단순 parameter write가 의도치 않은 commissioning commit이 될 수 있다.
  반대로 둘을 분리하면 cache는 빠른 현재값 projection에 집중하고, 저장소는 사용자가 명시적으로
  확정한 commissioning snapshot만 관리할 수 있다.
- 검토한 대안:
  - 공통 저장소가 장치 정책과 무관하게 모든 parameter write를 자동 저장하는 방식은 채택하지 않는다.
  - Persistent Store 값을 주기 제어에 직접 사용하는 방식은 실제 장치 readback과 cache validity 경계를
    흐리므로 채택하지 않는다.
  - 서버 시작 시 실장비에 저장값을 자동 적용하는 방식은 장치 commissioning 변경 위험이 크므로
    채택하지 않는다.
  - Virtual Device 초기화를 공개 runtime API로 제공하는 방식은 운전 중 reset/restart/fault_reset과
    의미가 섞이고 store 삭제 같은 파괴적 작업이 일반 client에 노출되므로 채택하지 않는다.
- 영향: TD-025는 device-wide Runtime Parameter Cache와 refresh/validity/Diagnostic을 구현한다.
  Persistent Store, 변경 이력, virtual restart restore는
  [RF-017](tasks/rf/RF-017-persistent-parameter-store.md)에서 구현한다.

## DEC-040 Gamepad는 독립 Control Panel로 구현

- 상태: `accepted`
- 결정일: 2026-09-04
- 수정일: 2026-09-22 (Control Panel 위치, Single Jog/Homing, Enable trigger/Stop/Heartbeat 및 입력 목록 표시 구체화)
- 결정:
  - DualSense 같은 gamepad 제어는 Motion Server core가 아니라 Axis/IO Panel과 같은
    `control_panel/gamepad_control_panel`의 독립 Control Panel로 구현한다.
  - Windows gamepad 입력은 `pygame-ce`의 stable `pygame.joystick` API를 사용하고 Tkinter GUI와 입력
    adapter를 분리한다. 장치는 name + GUID로 선택하고 axis/button mapping은 운전용 `config.json`이 아닌
    별도 `device_profiles.json`의 GUID별 profile로 관리한다.
    experimental `pygame._sdl2.controller`, XInput/DS4Windows 의존과 직접 HID 구현은 1차 범위에서 사용하지
    않는다.
  - 주 목적은 X/Y/Z/Rotation role을 동시에 움직이는 multi-axis manual velocity control이며,
    장비 setup과 축별 확인을 위한 single-axis mode도 함께 제공한다.
    `server.axes`의 네 role 중 미사용 축은 JSON `null`로 지정하여 1~4축을 활성화한다. 루트 `axes`와
    `invert`는 네 role을 유지한다. 축 계약 검증과 일반 운전 명령은 활성 축만 대상으로 하며 전체 서버 축
    Standstill 확인과 `all_axes_stop`은 유지한다.
  - 1차 구현은 신규 gamepad 전용 API를 만들지 않는다. Multi mode는 기존 `system/axes/move_vel`,
    Single mode는 `system/axis/jog_start`와 `system/axis/jog_stop`을 사용한다.
  - Left Stick X/Y는 X/Y, Right Stick Y/X는 Z/Rotation velocity로 매핑한다.
  - Single-axis mode에서는 D-pad left/right로 선택 축을 바꾸고 Left Stick Y로 선택 축을 Jog한다.
    모든 선택 축에서 Left Stick Y 원시 입력과 전송 Jog direction을 반대로 매핑하며, Multi mode의
    role별 `invert`를 Single Jog에 다시 적용하지 않는다. 스틱 위쪽은 `positive`, 아래쪽은 `negative`다.
  - DualSense Cross는 Single-axis mode 전용 Homing으로 매핑한다. Armed, stick 중립, 진행 중 Jog 없음과
    모든 Axis Standstill에서만 선택 축 `system/axis/home`을 시작하며 완료까지 Jog 입력을 억제한다.
    Homing 중 Enable trigger release 또는 기존 Armed 안전 조건 상실은 선택 축 Disable/Quick Stop으로 처리한다.
    물리 button 할당은 루트 `actions.homing`에서 변경할 수 있다.
  - 루트 `actions`는 Enable, authority toggle, Fault Reset, Stop, all-Axis Stop, mode toggle,
    Homing, speed up/down과 previous/next Axis의 logical control을 모두 관리하며 중복은 설정 검증에서 거부한다.
    설정은 기능 이름에서 logical control 이름을 참조하는 형식을 유지한다. Gamepad 화면에는 선택한 profile의
    모든 button, trigger, D-pad 입력과 SDL 번호, 할당 기능 또는 미할당 상태를 표시한다. 장치 선택 시 profile의
    모든 입력 번호가 장치가 보고한 범위에 있는지 확인하고, 미할당 입력을 포함해 불일치하면 arm을 막는다.
  - 기본 Touchpad click으로 Multi/Single mode를 전환하고 기본 D-pad left/right로 Single-axis 선택 축을 바꾼다.
    두 전환은 Disarmed, stick 중립과 모든 Axis Standstill에서만 허용한다. Single-axis mode에서는
    Left Stick Y만 사용하고 선택된 Axis만 Enable한다.
  - DualSense profile은 L1/R1/L3/R3 button과 L2/R2 analog trigger를 구분해 물리 입력 영역에 매핑한다.
    Enable/Deadman 기능 할당은 루트의 `actions.enable.control`이 이 이름을 참조하며, 기본값은 L2 axis 4,
    threshold 0.5 이상이다.
  - Enable trigger가 눌린 상태에서만 velocity command를 보낸다.
  - Enable trigger 상승 edge에서는 최신 Feedback 기준 모든 Axis Standstill과 모든 stick 중립을 확인한 뒤 mapped
    axes enable을 요청한다. API Success와 Feedback의 Operation Enabled를 확인한 뒤 Armed로 진입한다.
  - stick 중립에서는 mapped axes를 Stop하고 Enable trigger가 유지되는 동안 Enabled/Armed 상태를 유지한다.
  - Enable trigger release에서는 Stop 명령이나 Standstill 대기를 선행하지 않고 mapped axes를 즉시 Disable하여
    Quick Stop으로 전환하며 client는 즉시 Disarmed 상태로 전환한다.
  - 시작 또는 재연결 시 Enable trigger가 이미 눌려 있으면 release와 stick 중립 이후의 새 상승 edge까지
    Armed로 진입하지 않는다.
  - `server.axes`는 axis role-to-server-index를, 루트 `axes`는 axis role-to-logical-stick을 관리한다.
    max velocity는 중복 설정하지 않고 server `motion_limits`를 사용하며 deadzone, update period와
    speed scale은 client 설정으로 관리한다.
  - deadzone 밖 입력은 남은 구간으로 재정규화하고 linear curve와 role별 invert를 적용한다. 50 ms마다
    최신 command만 유지하며 밀린 중간 command는 queue에 쌓지 않는다.
  - 1차 client는 Windows GUI로 server/Heartbeat, authority, Armed 상태, mode/selected axis, speed scale과
    Axis 오류를 표시한다.
  - 운전 중 command reject, authority/Enabled 상실, Axis Fault 또는 runtime/bus 이상에서는 즉시
    Disarmed로 전환하고 authority가 남아 있으면 대상 Axis Disable을 best effort로 시도한다.
  - server와 gamepad client 사이의 단절은 모든 TCP client에 공통 적용되는 DEC-049의 왕복 Heartbeat로
    감지한다. gamepad client가 timeout을 감지하면 즉시 Disarmed로 전환하고 Disable을 한 번 시도한 뒤
    연결을 종료한다. server의 authority owner 연결 종료 안전 동작은 공통 Heartbeat 계약을 따른다.
  - DualSense와 gamepad client 사이의 USB/Bluetooth 단절 및 input-loop freshness 감시는 1차 범위에서
    제외한다.
  - command authority, enabled/fault 상태, motion limit, software limit와 timeout safety는 기존
    Motion Server API 계약을 따른다.
- 이유: Motion Server core에 OS별 HID/gamepad dependency를 넣으면 core 배포와 실시간 제어 경계가
  불필요하게 오염된다. 별도 Control Panel로 두면 기존 TCP API와 safety 계약을 재사용하면서
  게임패드 입력 장치만 독립적으로 교체할 수 있다.
- 검토한 대안:
  - Motion Server 내부에 gamepad driver를 넣는 방식은 OS별 의존성과 입력 장치 lifecycle을 서버 core에
    끌어들이므로 채택하지 않는다.
  - 단축 jog만 제공하는 방식은 주 사용 목적이 3축 + rotation 동시 수동 조작이므로 채택하지 않는다.
  - 신규 `system/axes/jog` API를 바로 추가하는 방식은 현재 `system/axes/move_vel`로 충분히 표현 가능하므로
    1차 범위에서는 채택하지 않는다.
- 영향: RF-018에서 Gamepad Control Panel을 구현한다. 기존 velocity command가 linear axis에서 막히는
  부분은 [TD-034](tasks/td/TD-034-linear-rotary-velocity-command.md)에서 먼저 정리한다. Enable 상태와
  무관한 Stop 계약은 [TD-036](tasks/td/TD-036-stop-command-enabled-state-independence.md), 공통 TCP
  Heartbeat는 [TD-037](tasks/td/TD-037-tcp-client-heartbeat.md)에서 정리한다.

## DEC-041 I/O reset/restart는 capability 기반, CPX parameter storage는 0x27F1 기반으로 처리

- 상태: `accepted`
- 결정일: 2026-09-07
- 결정:
  - `system/bus/rescan`은 Motion Server API에서 제거한다. 기존 topology 복구는
    `system/bus/reconnect`, process/runtime 전체 재구성은 `system/server/restart`가 담당한다.
  - `system/io/reset`은 I/O Fault acknowledge/clear 또는 device reset sequence 용도로 유지한다.
    선택한 I/O device가 reset sequence를 지원하지 않거나 필요로 하지 않으면
    `UNSUPPORTED_OPERATION`을 반환한다.
  - `system/io/restart`는 I/O device restart sequence 용도로 유지한다. 선택한 I/O device가
    restart sequence를 지원하지 않으면 `UNSUPPORTED_OPERATION`을 반환한다.
  - `system/io/param_storage`는 I/O device의 parameter 저장 대상을 설정하는 명령으로 유지한다.
    CPX-AP-I-EC는 `0x27F1 Stored Parameters NV`를 사용하며, `0x27F1:01 Mode`에
    `0` 또는 `1`을 써서 volatile/non-volatile storage mode로 설정한다.
  - CPX-AP-I-EC `0x27F1:01 Mode` 값은 `0=volatile memory`, `1=non-volatile memory`,
    `2=factory reset`으로 취급한다. `system/io/param_storage`는 `Mode=0/1`만 사용하며 `Mode=2`는
    이 API에서 사용하지 않는다.
  - CPX-AP-I-EC 실장치에서는 storage mode 변경 직후 곧바로 다른 mode를 쓰면
    SDO abort `0x08000000` (`General error`)로 reject될 수 있다. 이는 object/index 오류가 아니라
    장치 내부 storage mode 반영 중의 일시적 거부로 취급하며, 운용 시 mode 변경 간격을 둔다.
  - RF-017은 Motion Server 측 Persistent Parameter Store, 변경 이력과 virtual device 재시작 복원으로
    한정한다. 2026-11-24 수정: 가상/실장비 간 이전은 외부 애플리케이션 범위다.
- 이유: reset/restart/save를 하나의 추상 명령으로 강제하면 CPX처럼 장치별 지원 여부가 다른 경우
  의미가 흐려진다. 반대로 API name은 유지하되 device capability에 따라 명확히 success 또는
  unsupported로 응답하면 client 계약과 실장치 차이를 모두 보존할 수 있다.
- 검토한 대안:
  - `system/io/reset`을 삭제하는 방식은 I/O Fault clear/ack가 필요한 장치가 추가될 때 API를 다시
    만들어야 하므로 채택하지 않는다.
  - CPX parameter storage mode 설정을 RF-017로 미루는 방식은 CPX가 이미 장치 내부 저장 기능을 제공하므로
    RF-003의 I/O management 범위에 맞지 않아 채택하지 않는다.
  - `system/bus/rescan`을 유지하는 방식은 현재 서버의 runtime/topology lifecycle과 중복되므로
    채택하지 않는다.
- 영향: [RF-003](tasks/rf/RF-003-bus-io-management.md)은 I/O reset/restart/param_storage 구현으로
  재정의한다. CPX reset/restart 미지원 경로와 CPX `0x27F1` parameter storage 경로를 테스트한다.

## DEC-042 API Schema와 외부 시퀀스 작성 가이드의 책임 분리

- 상태: `accepted`
- 결정일: 2026-09-09
- 수정일: 2026-09-10 (완료 조건·허용치를 Schema에 넣는 이전 결정을 정정)
- 결정:
  - API 계약은 namespace별 표준 JSON Schema 파일을 단일 원본으로 관리하고 서버 specification은 이를
    읽어서 구성한다. Motion Server 고유 의미는 `x-motion-server` 확장에 기록한다.
  - API 요청 Success는 요청이 정상 처리되었다는 의미이며 물리 동작 완료를 뜻하지 않는다.
  - Motion Server는 명령을 장치에 전달하고 Feedback을 중계하는 현재 책임을 유지한다. 범용 operation
    tracker나 모션 완료 판정 기능을 서버에 추가하지 않는다.
  - 생성된 Python/Node-RED 시퀀스가 작성 가이드의 Feedback 조건을 평가하여 다음 단계 진행과 전체
    시퀀스 완료를 판단한다.
  - 위치/속도 허용치 기본값은 시퀀스 작성 가이드에 두고 사용자 프롬프트 지정값이 이를 덮어쓴다. 초기 기본값은
    position `0.5`와 velocity `1.0`이며 해당 Axis의 API 단위를 따른다.
  - `move_abs`/`move_rel`은 위치 근접, Target reached와 Standstill을 모두 요구한다. 0이 아닌
    `move_vel`은 속도 근접, Target reached와 Moving을 요구하고 속도 0인 Axis는 Standstill을 요구한다.
    `jog_start`는 API Success만 확인하고 stop 계열은 Success 이후 Standstill을 사용한다(DEC-044).
  - `fault_reset`은 Fault 조건 제거를 보장하지 않는 write 성격의 명령이므로 I/O write와 같이 API
    Success로 block을 완료한다. 필요한 복구 확인은 별도의 명시적인 Feedback 대기 단계로 구성한다.
  - 다축 명령은 선택된 모든 Axis가 각 Axis에 해당하는 조건을 만족해야 다음 단계로 진행한다.
  - Schema에는 API 구조, 타입, 단위, 필드 의미와 전제조건만 둔다. `sequence-transition`,
    `completion-condition`, 허용치와 단계 timeout은 넣지 않는다.
  - 단계/입력 timeout과 종료 정책은 프롬프트·시퀀스 설정, 요청 timeout은 기존 client에서 관리한다.
  - 생성 프로그램은 서버의 Homing/Enable/Fault/limit 검증을 중복 인터락으로 구현하지 않는다.
    API Fail 이유를 표시하고 후속 단계를 중단한다. 포인트 파일 누락 등 자체 데이터 검증은 유지한다.
  - AI는 config.txt/.env와 장치 정의로 구성을 파악한다. 별도 구성 snapshot/API는 추가하지 않는다.
  - Teaching은 시퀀스 프롬프트의 선택 기능이며 위치·단위를 teaching_points.json에 저장하고
    속도는 이동 단계, 가감속은 시퀀스 공통 설정에 둔다(DEC-044). Run 시 포인트를 고정한다.
  - GUI 생성 프롬프트는 Tkinter/ttk와 동일 시퀀스 코드 재사용을 기본으로 한다. GUI는 제어권을 명시적으로
    관리하고 실행 후 유지하며, 터미널은 1회 실행 후 반환한다. 상세 조작·종료 계약은 RF-019를 따른다.
- 이유: AI가 API 응답을 물리 동작 완료로 오해하거나 client마다 임의의 완료 조건을 만들지 않게 하면서도,
  Motion Server core의 기존 명령 전달 및 Feedback 중계 책임을 확장하지 않기 위해서다.
- 검토한 대안:
  - Motion Server에 범용 operation ID와 완료 tracker를 추가하는 방식은 서버 책임을 시퀀스 실행까지
    확장하므로 채택하지 않는다.
  - Python helper가 Motion Server API를 다시 wrapping하는 방식은 API와 sequence block이 중복되므로
    채택하지 않는다.
  - 각 생성 시퀀스가 허용치를 임의로 정하는 방식은 생성 결과 간 동작이 달라지므로 채택하지 않는다.
- 영향: [RF-019](tasks/rf/RF-019-ai-motion-io-sequence-platform.md)에서 Schema 구조와 명령별 외부
  시퀀스 전환 조건을 구체화한다. 이 결정 자체로 Motion Server runtime 동작이나 API 응답을 변경하지
  않는다.

## DEC-043 배포 전 하위 호환성 비유지와 API 숫자 타입 통일

- 상태: `accepted`
- 결정일: 2026-09-10
- 대체 관계: RF-019에서 기존 문자열 숫자 입력·변환을 보존하려던 제안을 대체한다.
- 결정:
  - 사용자가 별도로 지시하기 전까지 프로젝트 전반에서 backward compatibility를 요구하지 않는다.
    과거 계약 유지를 위한 fallback, alias, compatibility shim을 추가하지 않는다.
  - 합의한 계약을 직접 적용하고 영향을 받는 공식 client, 예제, 문서와 테스트를 함께 수정한다.
  - RF-019 숫자 API 필드는 JSON number/integer로 통일한다. 문자열 숫자는 서버에서 거부하며
    UI 입력 문자열은 공식 client에서 전송 전에 변환한다. Boolean을 숫자로 허용하지 않는다.
  - OD index 등 숫자 필드도 동일 원칙을 적용한다. 화면에서 16진수 입력을 지원하더라도 JSON에는
    숫자로 전송한다. Hex payload, 식별자 등 본래 문자열인 필드는 해당 계약을 유지한다.
  - 별도 합의된 장치 접근 실패 등의 운영상 fallback은 이 호환성 정책으로 일괄 제거하지 않는다.
    이 결정은 관련 없는 계약 변경을 허가하지 않는다.
- 이유: 배포 전 계약을 명확히 정리하고 기존 입력을 보존하기 위한 복잡성을 피한다.
- 영향: RF-019 Schema 전환과 공식 client 수정에 적용하며 향후 작업도 같은 원칙을 따른다.

## DEC-044 RF-019 구현 경계 및 일괄 전환 단위 확정

- 상태: `accepted`
- 결정일: 2026-09-10
- 대체 관계: DEC-042의 Jog 목표 속도 도달 대기와 단계별 가감속 제안을 정정한다.
- 결정:
  - Jog Start는 API Success만 확인하고 Jog Stop은 Success 이후 Standstill을 확인한다.
  - 가감속은 전체 시퀀스 공통 설정으로 시작 시 적용한다. 단계별 변경은 허용하지 않으며 속도는
    이동 API 파라미터로 전달한다. 종료·실패·Stop에서 자동 Disable하지 않는다.
  - 기존 Python client를 재사용하고 조건·timeout·취소는 시퀀스에서 처리한다. 반복될 때만 일반 대기
    utility를 추출한다. GUI는 동일 시퀀스를 worker에서 실행하고 UI thread로 상태를 전달한다.
  - Schema는 motion_server/api/schema의 common/system/axis/io/bus/simulation.json으로 분리한다.
    시작 시 로딩·참조·중복 검사를 수행하고 기존 specification·validator·encoder 경로가 계약을 사용한다.
  - 요청만 기존 validator에서 검사한다. 별도 응답 조립 계층과 runtime 응답/Feedback·client 검증을
    추가하지 않는다. Python의 장치 값 취득·변환·handler 연결 책임은 유지한다.
  - 서버, Python client, Control Panel, Node-RED, 예제·문서·테스트·패키지를 한 완료 단위로 전환한다.
    이후 AI 지식/프롬프트와 대표 예제를 구현한다.
- 이유: 기존 API 책임을 유지하면서 계약 원본을 통일하고 client가 깨진 중간 상태를 완료로 취급하지 않는다.
- 영향: RF-019 S01~S04 계획에 따라 구현한다. 이번 기록은 구현 착수를 의미하지 않는다.
- 2026-09-10 후속 결정: 실제 패키지 빌드/실행 검증은 나중에 일괄 진행한다. S01에서는 패키지 포함
  설정을 반영하고 요청/공식 client/응답·Feedback 계약 전환을 수행하며 실제 패키지 검증은 S04에 둔다.

## DEC-045 AI 생성 검증은 신규 세션과 여러 모델의 반복 평가로 수행

- 상태: `accepted`
- 결정일: 2026-09-10
- 결정:
  - RF-019 S04는 공식 예제 시험과 별도로 프로젝트 대화 이력이 없는 AI가 제공 자료와 사용자
    프롬프트만으로 요구 프로그램을 생성·실행할 수 있는지 검증한다.
  - 성능 중심과 비용·속도 중심의 최소 2개 모델로 기본/Teaching/GUI/변형 시나리오를 각 3회 시험한다.
  - 자료·프롬프트·도구·실행 환경을 맞추고 정확한 모델 ID와 추론 설정, 자료 버전, 코드와 시험 결과,
    추가 설명·수동 수정 여부를 기록한다. 실패 회차를 보존하고 무보조 결과와 보조 후 결과를 구분한다.
  - 제공 자료의 문제를 개선한 뒤 새 세션에서 재검증한다. 기존 대화 내용을 평가 중 보충하여 성공한
    결과를 최초 무보조 성공으로 간주하지 않는다.
  - 특정 모델의 최소 버전 이상을 보장하지 않고 실제 검증된 조합과 시나리오별 결과를 안내한다.
    모델 또는 제공 자료가 변경되면 관련 평가를 재수행한다.
- 이유: 한 모델의 추론 능력이나 우연한 생성 성공에 의존하지 않고 자료의 충분성과 재현성을 확인한다.
- 영향: RF-019 S04 완료 조건과 사용자용 검증 목록에 반영한다. 이번 결정은 평가 실행 결과가 아니다.

## DEC-046 S04 독립 실행 평가와 사전 합격 기준

- 상태: `accepted`
- 결정일: 2026-09-10
- 대체 관계: DEC-045를 보완하여 평가 환경·판정·보고 기준을 구체화한다.
- 결정:
  - 모델과 Agent/도구/환경 조합을 평가하고 매회 세션·작업 폴더·Mock 상태를 초기화한다.
  - 생성 전에 요구사항별 시험·합격 기준·자원 예산을 고정한다. 공개 예제와 별도로 문서 개선에
    쓰지 않은 변형을 포함하고 평가 도구·서버는 생성 AI가 수정할 수 없도록 한다.
  - Agent 자체 시험·수정은 예산 내 허용하되 최종 판정은 독립 실행 시험으로 수행한다.
    최초/최종 무보조/사람 보조 결과와 환경 오류를 분리하고 실패 기록을 보존한다.
  - 모든 적용 필수 항목이 통과해야 회차 합격이다. 코드 미관·생성 비용으로 동작 실패를 상쇄하지 않는다.
  - 3회 반복은 초기 관측이며 일반 신뢰성 보장이 아니다. 3/3 통과 범위를 명시하고 부분 성공을 구분한다.
    전체 모델이 실패한 필수 시나리오는 해결 전 S04를 완료하지 않는다.
- 이유: 제공 자료의 충분성과 생성 결과의 실제 동작을 평가하고 테스트 오염·자기 판정·작은 표본의
  과도한 해석을 피한다.
- 영향: 상세 시험표, 수행 절차, 참고 자료와 보고 기준은 RF-019 S04를 따른다.

## DEC-047 사용자 commissioning과 시퀀스 생성 Agent의 책임 분리

- 상태: `accepted`
- 결정일: 2026-09-10
- 결정: 사용자가 하드웨어 설치·배선·commissioning, config.txt/.env 설정과 Motion Server 정상 구동을
  담당한다. 시퀀스 생성 Agent는 정상 구동된 서버의 기존 API로 요구 프로그램을 생성·시험한다.
  설정은 읽기 전용 구성 자료로 사용하고 정상 구동 문제는 사용자에게 보고한다.
- 이유: 장치/서버 준비와 애플리케이션 생성의 책임을 명확히 한다.
- 영향: RF-019 프롬프트와 S04 환경은 정상 구동 서버가 준비된 전제다. 개발 Agent의 S01 서버 코드
  구현과 사용자용 시퀀스 생성 Agent의 역할을 혼동하지 않는다.

## DEC-048 Stop 명령은 Axis Enabled 상태와 독립적으로 motion target을 제거

- 상태: `accepted`
- 결정일: 2026-09-21
- 결정:
  - `system/axis/stop`과 `system/axes/stop`은 대상 Axis의 Operation Enabled 여부와 관계없이 허용한다.
  - Stop은 선택된 모든 Axis의 pending motion target을 안전한 정지 상태로 초기화한다.
  - PV Axis는 Enabled 여부와 관계없이 target velocity와 서버 내부 velocity command 상태를 0으로 만든다.
  - Enabled Axis에는 mode별 controlled stop을 적용하고 Disabled Axis는 자동 enable하지 않은 채 Disabled
    상태를 유지한다.
  - 혼합 Enabled/Disabled 대상 때문에 Stop 전체를 거부하지 않는다. 실제 장치 접근 실패가 일부 Axis에
    발생한 경우에만 기존 PartialFailure 계약을 적용한다.
  - Stop API Success 이후 물리적인 정지는 Feedback의 Standstill로 확인한다.
- 이유: Stop은 운전 전제조건을 검사하는 이동 명령이 아니라 현재 motion target을 제거하는 안전 경로다.
  Disabled Axis의 이전 velocity target도 제거해야 재Enable 시 의도하지 않은 속도 재개를 방지할 수 있다.
- 검토한 대안:
  - Disabled Axis가 하나라도 있으면 다축 Stop 전체를 거부하는 현재 방식은 함께 선택된 이동 중 Axis까지
    정지하지 못할 수 있어 채택하지 않는다.
  - Stop에서 모든 Axis를 자동 enable하는 방식은 Disabled 상태를 변경하므로 채택하지 않는다.
- 영향: [TD-036](tasks/td/TD-036-stop-command-enabled-state-independence.md)에서 handler, mode별 target
  초기화, PartialFailure, API 문서와 테스트를 정리한다. TCP/network 단절 감지는 DEC-049와
  [TD-037](tasks/td/TD-037-tcp-client-heartbeat.md)이 담당한다.

## DEC-049 모든 TCP client의 연결 생존은 왕복 Heartbeat로 감시

- 상태: `accepted`
- 결정일: 2026-09-21
- 결정:
  - Motion Server는 client 종류를 구분하지 않고 연결된 모든 TCP client에 같은 Heartbeat 계약을
    적용한다.
  - server는 기본 50 ms 주기로 client별 단조 증가 sequence `N`을 challenge로 보내고, client는 새
    challenge를 처리한 뒤 `N + 1`을 응답한다. client별로 한 번에 하나의 challenge만 유효하다.
  - server는 현재 기다리는 값과 일치하는 응답만 유효하게 인정한다. 오래되었거나 중복되거나 예상
    sequence와 다른 응답은 Heartbeat deadline을 갱신하지 않는다.
  - server와 client는 단조 시계를 사용하며 기본 200 ms 안에 유효한 Heartbeat 진행이 없으면 해당
    연결을 timeout으로 판단한다. 주기와 timeout은 양수 설정값으로 제공한다.
  - Heartbeat timeout은 해당 TCP 연결을 종료시키는 조건이다. 모든 client 연결은 같은 Heartbeat와 종료
    처리를 사용하지만 motion 안전 대응 여부는 연결 종료 직전의 command authority 소유 여부로 결정한다.
  - 종료되는 연결이 command authority owner가 아니면 해당 연결과 pending request만 정리하며 Axis의
    target, Enabled 상태와 현재 command authority owner에는 영향을 주지 않는다.
  - 종료되는 연결이 command authority owner이면 종료 원인이 Heartbeat timeout, 정상 EOF, TCP reset 또는
    송수신 오류인지와 관계없이 DEC-050의 공통 authority relinquishment 안전 종료를 수행한 뒤 TCP 연결을
    종료한다.
  - timeout으로 종료된 연결의 늦은 Heartbeat와 command는 새 연결에 승계하지 않는다. 재연결 client는
    command authority를 자동으로 다시 획득하지 않는다.
  - Heartbeat는 TCP session과 client 통신 처리의 생존을 확인한다. client와 그 client가 사용하는 외부
    입력 장치 사이의 연결 및 application input freshness는 확인하지 않는다.
- 이유: TCP FIN/RST는 정상 종료를 빠르게 알릴 수 있지만 cable 단선, 방향별 packet 유실과 network
  blackhole의 감지 시간을 보장하지 않는다. server 송신과 client 응답이 모두 필요한 순차 challenge로
  양방향 경로를 확인한다. 모든 연결의 생존은 동일하게 확인하되 motion 상태를 변경하는 안전 대응은
  authority owner 연결 종료에만 적용하여 관찰용 client의 장애가 운전에 영향을 주지 않게 한다.
- 검토한 대안:
  - feedback 수신 여부만 client가 확인하는 방식은 client-to-server 방향 단절과 client process 정지를
    server가 판별할 수 없어 채택하지 않는다.
  - 고정 sequence를 반복하는 방식은 이전 응답의 반복과 새 처리 결과를 구분할 수 없어 채택하지 않는다.
  - gamepad client에만 Heartbeat를 적용하는 방식은 server가 client 종류를 알지 못하고 transport 안전
    계약이 client별로 달라지므로 채택하지 않는다.
  - TCP keepalive만 사용하는 방식은 기본 감지 시간이 길고 application 수준 timeout을 보장하지 않아
    주 감시 수단으로 채택하지 않는다.
- 영향: [TD-037](tasks/td/TD-037-tcp-client-heartbeat.md)에서 server transport와 모든 공식 client를
  일괄 전환한다. 공통 client library, Axis Control Panel, IO Control Panel, reference client와 ROS/기타
  공식 adapter가 Heartbeat에 응답하지 않으면 새 server와 연결을 유지할 수 없다. 현재 `close_client()`가
  owner 연결 종료 시 authority만 해제하는 동작은 TD-038의 공통 authority relinquishment 경로를 호출하도록
  교체한다.

## DEC-050 Command Authority 해제 원인에 따라 Stop과 Quick Stop을 구분

- 상태: `accepted`
- 결정일: 2026-09-21
- 결정:
  - command authority owner가 `system/authority/release`를 명시적으로 호출하는 정상 해제에서는 모든
    구성 Axis에 mode별 Stop을 적용하고 Enabled 상태는 유지한다. PV target velocity와 내부 velocity
    command를 0으로 만들고 PP/CSP target, trajectory, Jog와 Homing을 안전한 정지 상태로 정리한다.
  - owner TCP 연결이 Heartbeat timeout, EOF, TCP reset 또는 송수신 오류로 종료되는 비정상 해제에서는
    모든 구성 Axis의 motion target을 정리하고 즉시 Disable하여 Quick Stop으로 전환한다.
  - 정상 release의 Stop과 비정상 연결 종료의 Disable 모두 Axis Enabled/Disabled 혼합 상태 때문에 전체
    처리를 건너뛰지 않고 모든 구성 Axis에 적용을 시도한다.
  - 버스 연결 중 명시적 release는 Stop 적용 후 authority를 `releasing` 상태로 유지하며, Feedback에서 모든 구성 Axis의
    Standstill을 확인한 뒤에만 authority를 해제하고 release를 완료한다. 대기 중에는 새 motion command를
    거부한다.
  - Standstill 대기 timeout은 2초다. 일부 Axis의 Stop 적용 실패 또는 2초 안에 모든 Axis Standstill을
    확인하지 못하면 전체 구성 Axis를 Disable하여 Quick Stop으로 전환한다.
  - fallback Disable/Quick Stop이 모든 Axis에 적용되면 authority를 해제하되 정상 controlled Stop으로
    완료되지 않았음을 release response와 Diagnostic에 보고한다. fallback도 일부 실패하면 authority를
    유지하고 실패 대상과 단계를 보고하여 새 client의 authority 획득을 막는다.
  - Standstill 대기는 server cyclic/feedback 처리를 막지 않는 비동기 상태 전이로 구현한다. 대기 중 owner
    연결이 종료되면 정상 release를 중단하고 비정상 연결 종료의 전체 Axis Disable/Quick Stop으로 전환한다.
  - [TD-063](tasks/td/TD-063-bus-disconnected-authority-release.md)에서 EtherCAT 단절 시의 예외를 추가했다.
    반납을 요청할 때 이미 `bus_disconnected`이거나 정지 확인 중 이 상태가 되면 서버의 축 지령과 예약을
    정리하고 제어권을 반납한다. `release_mode=bus_disconnected`는 실제 정지를 확인할 수 없음을 알린다.
    버스 단절만으로 연결 중인 owner의 제어권을 회수하지 않는다.
  - owner 연결 종료에서는 client가 더 이상 복구 조치를 수행할 수 없으므로 Axis별 target 정리 또는
    Disable 일부가 실패해도 나머지 Axis 처리를 계속하고 authority와 connection을 반드시 정리하며 실패를
    Diagnostic에 남긴다.
  - command authority가 없는 client의 연결 종료와 실패한 release 요청은 Axis motion에 영향을 주지 않는다.
- 이유: motion command를 발행할 수 있는 주체가 사라진 뒤 이전 target이 계속 실행되면 새 owner가 없는
  상태에서 장비가 움직이고, 다음 client가 움직이는 장비의 authority를 획득할 수 있다. authority 수명과
  motion target 수명을 같은 경계에서 종료해야 한다. 정상적인 명시적 release는 controlled Stop과 실제
  Standstill을 확인하면서 Enabled 상태를 보존하고, 통신이 사라진 비정상 종료는 즉시 Quick Stop을 사용한다.
- 검토한 대안:
  - authority만 해제하고 기존 motion을 유지하는 현재 방식은 owner 없는 motion을 허용하므로 채택하지
    않는다.
  - active velocity axes만 정리하는 방식은 PP/CSP, trajectory, Jog 또는 Homing motion을 남길 수 있어
    채택하지 않는다.
  - 정상 release에서도 모든 Axis를 Disable하는 방식은 정상적인 제어권 인계에서 Enabled 상태를 불필요하게
    변경하므로 채택하지 않는다.
- 영향: [TD-038](tasks/td/TD-038-authority-release-motion-shutdown.md)에서 모든 motion mode의 target 정리와
  명시적 release의 전체 Axis Stop, owner disconnect의 전체 Axis Disable/Quick Stop, PartialFailure와
  Diagnostic을 구현한다. TD-037은 owner connection 종료를 감지한 뒤 비정상 종료 경로를 호출한다.

## DEC-051 운전 중 Jog 모드 전환은 RxPDO만 사용

- 상태: `accepted`
- 결정일: 2026-10-28
- 결정:
  - `system/axis/jog_start`의 Jog 진입과 `system/axis/jog_stop`의 이전 모드 복원은
    RxPDO `mode_of_operation`(0x6060:00) 변경과 PDO 교환으로 처리한다. 같은 OD에 SDO를 쓰지 않는다.
  - 모드별 필수 PDO 필드 검증, Jog 제어워드와 기존 PDO 5회 교환 순서는 유지한다.
    PDO 매핑이 없을 때 SDO로 대체하지 않는다.
  - Jog 전환 처리는 handler 내부 helper로 두며 새 API나 device capability를 추가하지 않는다.
  - OP 진입 전 서버 초기화/Bus 복구와 Jog 외 기존 공통 모드 전환의 SDO 동작은 이번 범위에서 변경하지 않는다.
  - 0x6061 확인 대기나 새 timeout은 추가하지 않는다. PDO 5회 교환을 모드 전환 완료 확인으로 간주하지 않는다.
- 이유: Jog는 이미 0x6060 RxPDO 매핑을 요구하므로 동일 값을 SDO로 중복 쓰는 것은 필요하지 않다.
- 검토한 대안: 공통 mode 설정 함수의 SDO를 일괄 삭제하면 OP 이전 초기화/복구까지 변경되므로 채택하지 않는다.
- 영향: Jog handler, Jog API 설명과 회귀 테스트에 반영한다. 실제 드라이브 전환은 별도 실축 시험으로 확인한다.

### 후속 합의 — 2026-12-08

- Jog 대기는 축별 상태 전이로 관리하고 메인 루프의 PDO/TCP/Heartbeat/Feedback을 계속 처리한다.
  기존 고정 5회 동기 교환으로 메인 루프를 점유하는 방식을 대체한다.
- 0x6060 RxPDO 전환과 SDO 중복 쓰기 제거는 유지한다.
- jog_start는 0x6061로 Jog 모드 전환을 확인하고 운전 지령을 전송한 뒤 Success를 반환한다.
  jog_stop은 정지 지령 이후의 유효한 새 Feedback으로 정지를 확인하고 이전 모드를 복원한 뒤,
  0x6061의 복원 일치를 확인하여 Success를 반환한다.
  이 후속 합의는 최초 결정의 고정 5회 교환 유지 및 0x6061 확인 제외 조건을 대체한다.
- Start 준비 중 Stop은 미전송 운전 지령을 취소하며, 취소된 Start가 뒤늦게 움직임을 만들지 않는다.
  client도 Start 응답 대기와 무관하게 해제 시 Stop을 보낸다. Python 참조 GUI의 해당 경로를 함께 보완한다.
- 정지·모드 복원 중 새 jog_start는 실행·보관하지 않고 기존 OPERATION_CONFLICT Fail로 미접수를 알린다.
  진행 중 Stop/복원과 PDO를 변경하지 않는다. 입력을 계속 유지해도 자동 시작하지 않으며,
  사용자가 정지·복원 완료 후 버튼을 놓았다 다시 눌러야 새 Start가 접수된다.
  최신 입력 저장·명령 큐·자동 재전송은 만들지 않는다.
- Stop/복원 중이 아닌 기존 Jog 운전에서는 방향/속도 갱신 허용을 유지한다.
- Jog 모드 진입/이전 모드 복원 확인 상한은 각각 100 ms다. 확인 즉시 진행하며 고정 대기하지 않는다.
  Stop 접수 직후 다음 PDO에 정지 지령을 반영한다. 실제 정지 확인 상한은 정상 Jog 감속 시간에
  짧은 여유를 더해 별도로 다룬다. 후속 구현의 관측 방식은 아래 구현 기록에 구분한다.
  앞서 제안한 Jog 모드/정지 각 2초는 채택하지 않는다.
- 2026-12-08 구현 기록: 중복 Stop은 같은 작업·deadline·결과를 공유하고, 진입 준비 중 추가 Start는 거부한다.
  실제 속도 감소를 관측하는 정지 대기에는 마지막 감속 진행 이후 100 ms의 무진행 여유를 적용했다.
  timeout만으로 새 자동 Disable을 추가하지 않고 정지 지령을 유지하며 기존 Fail을 반환한다.
  초기 구현 당시에는 실장비 감속·Jerk·속도 분해능과 Sync Jog의 수동 확인이 남아 있었다.
- 2026-12-08 정지 판정 확정: 새롭고 유효한 PDO에서 bMoving=0을 축별로 연속 3사이클
  확인한다. Jog 진입, Stop 후 모드 복원, 복원 완료 및 제어권 해제의 정상 종료에 적용한다.
  복원 중 Moving이 다시 켜지면 정지 확인을 초기화한다. 이전 모드 확인과 정지 무진행 제한은
  분리한다. 구체 상태·전이 및 명령은 TD-046에 기록한다.
- 2026-12-08 실축 실측 후 이전 모드 확인 상한을 250 ms로 확정했다. 이전 모드 확인에만
  적용하며 Jog 진입과 유효 PDO·정지 무진행 확인의 100 ms는 유지한다. 실축 응답 12회에서
  첫 복원 PDO 이후 PP 확인까지 120.3~130.6 ms가 측정됐다.
- [TD-046](tasks/td/TD-046-motion-command-standstill-admission.md)에 TCP 단절 근거,
  종료 사유 로그·구현·검증을 추적한다. 저속 Sync X/Y/Z 및 실축 Y 재입력 인수를 완료했고,
  PP/PV·Homing·명시적 모드 변경의 접수 제한은 TD-046에 남긴다.

## DEC-052 개별 축 Drive Fault 공통 대응

- 상태: `accepted`
- 결정일: 2026-10-28
- 결정:
  - 유효한 축 Statusword의 Drive Fault bit 최초 검출 시 해당 축의 운전 지령을 취소한다.
    Fault 유지 중에는 반복 초기화하지 않고, Fault bit 해제를 관측한 뒤 재발하면 다시 처리한다.
  - Controlword를 0x0007로 설정하여 Enable Operation 및 모드별 동작 지령을 제거한다.
    위치 목표와 위치 생성기를 현재 위치로 초기화하고 내부 속도 지령을 0으로 만든다.
    RxPDO에 있는 target_velocity와 velocity_offset도 0으로 정리한다.
  - PP/PV/CSP는 모드를 유지한다. Jog/Homing은 저장된 진입 이전 모드로 복원하며,
    Homing 이전이 Jog라면 저장된 Jog 이전 모드까지 복원한다. 초기 설정부터 Jog였던 경우처럼
    저장된 이전 모드가 없으면 현재 모드를 유지하되 운전 지령은 제거한다.
  - 복원은 RxPDO로만 수행하며 SDO 쓰기, 별도 blocking PDO 교환, 자동 Fault Reset/Enable은 하지 않는다.
    Fault 해제나 Enable만으로 취소된 동작을 재개하지 않는다.
  - 취소된 축은 기존 Homing/trajectory의 후속 완료 처리에서 제외하여 이전 지령이 재적용되지 않게 한다.
    다른 참여 축은 정지·취소하지 않는다. 다축 연계 처리는 추후 Trajectory Controller 범위다.
  - Diagnostic 기록/acknowledge 계약, API 형식과 장치 capability는 변경하지 않는다.
    Warning, 일반 API Fail 및 Bus 통신 장애는 이 Drive Fault 규칙의 신규 트리거가 아니다.
- 이유: 위치 hold만으로는 PV/Jog/Homing의 잔여 지령과 Enable 요청이 남아 복구 후 의도하지 않은 동작이 가능하다.
- 영향: Fault 축 공통 처리, 개별 동작 취소 기록과 상태 표시, 자동 테스트에 반영한다.
  기존 정상 Jog/Homing 종료 및 초기화/Bus recovery 계약은 유지한다.

## DEC-053 ROS/ROS2 및 MoveIt 범위 제외

- 상태: `accepted`
- 결정일: 2026-11-24
- 대체 관계: DEC-005/006의 ROS·MoveIt 배포/후속 개발, RF-008 재개 계획 및 과거 결정의 ROS 후속 이관 요구를 대체한다.
- 결정: ROS/ROS2, ROS Bridge/Control Panel과 MoveIt 관련 개발, 설정 이관, 배포 및 검증을
  Motion Server 프로젝트 범위에서 제외한다. API 변경 시 ROS adapter/client 동반 수정 의무도 제외한다.
  RF-008은 `out_of_scope`로 관리하고 완료로 표시하지 않는다.
- 이유: 사용자 결정에 따라 Motion Server의 개발 범위를 명확히 한다.
- 영향: ROS/MoveIt 자료는 과거 이력으로 유지한다. 기존 소스 삭제나 패키지 구성 변경은 이번에 수행하지 않는다.
  Motion Server 자체 Trajectory API/Controller, Python·Node-RED reference client 및 Axis/IO Control Panel은 범위에 유지한다.
- 후속 결정(2026-11-24): 사용자 요청으로 ROS/MoveIt 소스·전용 Docker·실행 스크립트를 삭제한다.
  전용 환경변수, 활성 문서의 실행 안내와 정적 검사 참조도 제거하며 과거 RF/TD 이력은 보존한다.

## DEC-054 Control Panel 공통 protocol 모듈 위치 정리

- 상태: `accepted`
- 결정일: 2026-11-24
- 결정: 최상위 `motion_server_client`의 response decoder와 Heartbeat helper를
  `control_panel/common/protocol`로 이동한다. Axis/IO Panel, 테스트와 패키징은 새 경로를 사용한다.
  기존 폴더와 호환 import는 남기지 않는다.
- 이유: 실제 사용처는 Control Panel이며 TCP 연결을 제공하는 범용 client가 아니므로 책임에 맞는 위치와 이름을 사용한다.
- 영향: 통신 동작과 API 형식은 유지한다. 독립 Python reference client의 경계와 구현은 변경하지 않는다.

## DEC-055 TCP listener 기동 실패와 EtherCAT 연결 실패의 종료 경계

- 상태: `accepted`
- 결정일: 2026-11-24
- 결정: listener 생성/옵션/bind/listen의 OS 오류는 endpoint·단계·OS 오류 원문을 기록하고
  획득한 자원을 정리한 뒤 종료 코드 1로 종료한다. Python과 Windows package에서 동일하게 적용한다.
  서버 loop와 예상하지 못한 내부 예외는 listener 시작 오류로 분류하지 않는다.
- 이유: listener를 열 수 없으면 degraded TCP 서비스도 제공할 수 없다.
- 영향: TD-035에서 공통 내부 listener helper를 도입한다. TCP가 가능한 EtherCAT 초기화 실패는
  TD-039의 기존 degraded/recovery 계약을 유지한다. 공개 API나 initialization cause를 확장하지 않는다.
  자동 포트 변경, 자동 재시도 및 OS 설정 변경은 하지 않는다.

- Windows 보완(2026-11-24): listener는 SO_EXCLUSIVEADDRUSE로 포트를 독점한다.
  Windows의 SO_REUSEADDR가 중복 bind를 허용하는 것을 실제 시험으로 확인했으므로 사용하지 않는다.
  다른 플랫폼의 SO_REUSEADDR는 유지한다. 여러 서버는 서로 다른 TCP port로 실행한다.

## DEC-056 동기 복구 중 TCP 연결 단절 허용

- 상태: `accepted`
- 결정일: 2026-11-24
- 대체 관계: DEC-027 및 후속 recovery 결정의 TCP client/authority 유지 보장을 이 결정으로 한정한다.
- 결정: 별도 recovery worker 없이 동기 복구를 유지한다. 복구 중 Heartbeat 처리가 지연되어
  TCP client 연결이 끊기는 것을 허용한다. 서버 process와 TCP listener는 유지하지만,
  복구 중 다른 API 응답이나 개별 client 연결 유지를 보장하지 않는다.
- 연결 종료에는 기존 Heartbeat 및 authority owner 연결 종료 안전 처리를 그대로 적용한다.
  재연결 후 authority를 자동 획득하거나 이전 motion/실패한 요청을 자동 재실행하지 않는다.
- reconnect 응답을 받기 전에 연결이 끊겼다는 사실만으로 Bus 복구 실패를 판정하지 않는다.
  새 연결에서 server/bus status를 조회하여 실제 결과를 확인한 뒤 필요한 후속 명령을 결정한다.
- 이유: 동기 recovery가 같은 server loop의 Heartbeat/API 처리를 지연시키는 것은 허용된 동작이다.
- 영향: RF-005와 API 사용 안내 및 실장비 시험 판정 기준을 정합화한다. worker 추가,
  Heartbeat timeout 변경, 연결 종료 안전 처리 우회 또는 새로운 API는 추가하지 않는다.

## DEC-057 Windows 공식 지원 및 검증 범위

- 상태: `accepted`
- 결정일: 2026-11-24
- 결정: Windows에서는 CSP를 포함한 동기 제어 기능을 공식 지원하지 않는다.
  Windows의 EtherCAT cycle 주기 성능, jitter 및 실시간 동기 제어 성능은 검증 대상에서 제외한다.
- Windows CI는 API, PP 기반 시퀀스, I/O, GUI, 연결/제어권 및 실패 대응의 기능 회귀를 검증한다.
  공통 알고리즘의 단위 테스트 실행은 Windows 동기 제어 지원이나 성능 보증을 의미하지 않는다.
- Mock integration의 cycle 설정은 기능 시험을 위한 값이다. 실제 Windows 장치의 달성 가능한
  주기나 권장 운전 주기로 제시하지 않는다. Linux CI 성공도 실제 하드웨어 동기 성능 보증은 아니다.
- 영향: TD-010과 RF-006, 사용자 매뉴얼 및 시험 절차에 반영한다. 이번 결정만으로 API나
  runtime 기능을 삭제하거나 Windows 설정을 자동 거부하는 코드는 추가하지 않는다.

## DEC-058 최초 기동·복구의 준비 전이와 사용자 운전 허가 분리

- 상태: `accepted`
- 결정일: 2026-12-01
- 결정: 최초 기동과 재연결에서 정상 축은 `0x0006 → 0x0007`로 Switched On까지
  준비한다. Enable(`0x000F`)과 Drive Fault Reset은 명시적 사용자 명령으로만 수행한다.
- Fault 축은 자동 Reset하지 않고 사용자 복구 대상으로 유지한다. Bus 복구와 축 Fault
  복구를 구분하며, OP/WKC 정상 확인을 Servo On 확인으로 대신하지 않는다.
- 초기화 실패 후 reconnect 및 공유 Server/Axis Restart 경로도 자동 Enable/Fault Reset을
  수행하지 않는다. 이전 motion은 자동 재개하지 않는다.
- 기존 reconnect의 Bus Diagnostic acknowledge 계약은 변경하지 않는다.
- 이유: 최초 기동의 자동 Enable/Fault Reset과 일반 reconnect의 준비 누락을 해소하고,
  Soft ESC와 실장치 모두 명령 기반 CiA402 전이를 유지한다.
- 영향: TD-047에서 기동·복구 절차, 테스트와 사용자 안내를 수정한다. 새로운 API/설정은 추가하지 않는다.

## DEC-059 명시적 PV 모드 전환과 속도 지령 분리

- 상태: `accepted`
- 결정일: 2026-12-10
- 대체 관계: TD-046·053의 `move_vel` 자동 PV 전환을 대체한다. TD-034의 선형·회전축 지원은 유지한다.
- 결정: PV 운전 모드는 `system/axis/mode`로 선택한다. `move_vel`은 실제 PV 확인이 끝난 축에만
  속도를 적용한다. 다축에서 한 축이라도 확인되지 않으면 전체 벡터를 거부한다.
- 이유: 클라이언트가 모드 변경과 속도 적용의 결과를 각각 확인할 수 있어야 한다.
- 영향: TD-057에서 단축·다축 속도 지령, 공식 클라이언트, API 문서 및 테스트를 갱신한다.

## 새 결정 작성 양식

```text

## DEC-### 제목

- 상태: proposed | accepted | superseded | deprecated
- 결정일: YYYY-MM-DD
- 대체 관계: 해당하는 경우 DEC-###을 대체함
- 결정: 선택한 방향
- 이유: 이 결정이 필요한 배경과 제약
- 검토한 대안: 선택하지 않은 주요 대안과 이유
- 영향: 코드, 설정, API, 배포 및 시험에 미치는 결과
```
