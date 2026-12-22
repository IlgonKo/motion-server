# Remaining Tasks

이 문서는 앞으로 구현할 기능과 현재 코드에 남아 있는 기술 부채를 관리한다.
완료된 작업 이력은 [Work Log](worklog.md)에 기록한다.

마지막 전체 점검: 2026-08-27

점검 범위는 Python source, shell/PowerShell script, Docker Compose, 설정 예제와 Markdown 문서다.
외부 제공 ESI/IODD, PDF/packet capture, build/install/dist 산출물은 구조 분석 대상에서 제외했다.

관리 규칙:

- 기능은 `RF-*`, 기술 부채는 `TD-*` 식별자를 사용한다.
- 임시 fallback 또는 legacy 경로를 코드에 추가할 때는
  `TECH_DEBT[TD-xxx]` 주석과 이 문서의 항목을 같은 변경에서 함께 추가한다.
- 기술 부채에는 남겨 둔 이유와 제거 조건을 반드시 기록한다.
- 항목을 해결하면 코드 표식은 제거하되 문서 항목은 삭제하지 않고 `상태: complete`로 변경한다.
  완료 이력은 Work Log에도 함께 남긴다.
- 단순한 예외 처리나 방어 코드에는 표식을 붙이지 않는다. 교체 또는 제거 계획이 있는
  임시 호환 로직에만 사용한다.

기능 상태 값은 `planned`, `reserved`, `pending`, `blocked`, `in_progress`, `complete`, `out_of_scope`를 사용한다.
`pending`은 사용자 결정에 따른 대기 상태이며 완료를 의미하지 않는다. 재개 시점은 항목별로 기록한다.
2026-11-24 DEC-053에 따라 ROS/ROS2 및 MoveIt 개발·이관·배포·검증은 범위에서 제외한다.
과거 완료 기록의 ROS 언급은 이력이며 후속 작업 요구가 아니다.
Tech Debt 상태 값은 `open`, `in_progress`, `complete`를 사용한다.
완료된 Tech Debt도 추적 이력을 위해 이 문서에 유지한다.

## Remaining Feature

### RF-001 CPX-AP-I-EC Virtual I/O

- 상태: `complete`
- 우선순위: 높음
- 요약: 실장치와 동일한 설정 및 API로 시험할 수 있는 CPX-AP-I-EC Virtual I/O를 제공한다.
- 선행 작업: `TD-030`
- 완료 조건:
  - DI/DO/AI/AO/IO-Link process image와 AP module layout이 설정대로 생성된다.
  - ESI 기반 station/module OD, slot-dependent object와 선택된 `0x6F00`/`0x7F00` PDO block이
    설정대로 구성된다.
  - metadata 기반 공통 Virtual AP Module이 output process image와 독립 input state를
    Model_Update 시점에 처리한다.
  - station SDO와 AP parameter request/response 전달 경계가 동작한다.
  - IO-Link ISDU gateway는 TD-032에서 확정한 module slot/index stride 규칙으로 dispatch된다.
  - Motion Server와 IO Control Panel의 virtual I/O 회귀 테스트가 통과한다.
  - 실장치 profile과 virtual profile의 지원 범위 및 차이가 문서화된다.
- 상세: [RF-001 기능 명세](tasks/rf/RF-001-cpx-virtual-io.md)

### RF-002 Low-code Reference Client

- 상태: `complete`
- 우선순위: 높음
- 요약: 패널 없이 Motion Server API를 사용할 수 있는 Node-RED 및 Python reference client를 제공한다.
- 완료 조건:
  - JSON-lines 연결, 재연결과 request/response correlation이 구현된다.
  - authority, feedback, axis motion, I/O output과 parameter access 예제가 제공된다.
  - Node-RED 공통/Scenario Flow와 Python client smoke test가 동일한 공개 API 및 correlation 계약을
    검증한다.
  - clean environment에서 설치·실행 절차가 재현되고 자동 또는 scripted smoke test가 통과한다.
- 상세: [RF-002 기능 명세](tasks/rf/RF-002-low-code-client.md)

### RF-003 I/O Reset, Restart 및 Parameter Storage API

- 상태: `complete`
- 우선순위: 보통
- 요약: I/O reset/restart/parameter-storage API의 장치별 지원 정책과 CPX parameter storage mode 설정을 구현한다.
- 완료 조건:
  - `system/bus/rescan`은 현재 API 계약에서 제거된다.
  - `system/io/reset`과 `system/io/restart`는 장치 미지원 시 `UNSUPPORTED_OPERATION`으로 응답한다.
  - CPX-AP-I-EC `system/io/param_storage`는 `0x27F1 Stored Parameters NV` 기준으로 구현된다.
  - API specification, validation, handler와 응답 형식이 구현된다.
  - 성공, 지원하지 않는 device, 실행 중 충돌과 복구 실패 경로가 자동 테스트된다.
  - 지원 장치의 virtual 또는 실장치 smoke test와 API 문서가 제공된다.
- 상세: [RF-003 기능 명세](tasks/rf/RF-003-bus-io-management.md)

### RF-004 AP Parameter Catalog

- 상태: `blocked`
- 우선순위: 낮음
- 요약: APDD 기반 AP module parameter catalog 조회와 write 사전 validation을 제공한다.
- 완료 조건:
  - 지원 module의 APDD source, version 식별과 cache 정책이 확정된다.
  - parameter metadata 조회 API와 type/range/access validation이 구현된다.
  - APDD 누락, version mismatch와 unsupported parameter 오류가 구분된다.
  - 대표 module catalog fixture와 실장치 parameter read/write 검증이 통과한다.
- 상세: [RF-004 기능 명세](tasks/rf/RF-004-ap-parameter-catalog.md)

### RF-005 Runtime Fault 및 Recovery 모델 완성

- 상태: `complete`
- 우선순위: 보통
- 요약: runtime Fault 상태와 fault-reset/reconnect/restart 복구 모델을 완성한다.
- 완료 조건:
  - normal, initialization-error, bus-disconnected와 fault 상태 및 전이가 명세된다.
  - source별 fault-reset, bus reconnect와 process restart의 책임 및 허용 조건이 구현된다.
  - Bus disconnect/reconnect 중 runtime 유지와 복구 중 TCP 단절 허용, 연결 종료 시 authority 처리 정책이 일관되게 적용된다.
  - PySOEM Axis restart 완료·timeout·재연결 결과가 TD-025 cache refresh 호출 경계에 전달된다.
  - mock 오류 주입과 대표 실장치 복구 시나리오가 모두 통과한다.
- 상세: [RF-005 기능 명세](tasks/rf/RF-005-runtime-recovery.md)

### RF-006 배포 구성 최종 검증

- 상태: `complete`
- 완료: 2026-11-27 사용자 신규 환경 설정 검증 확인으로 내부용 1.0/DT Demo 범위에서 종료.
- 검증 한계: 이번 신규 환경은 Linux/Soft ESC 대상이다. 새 Windows PC·실제 Festo 장비 인수 완료를 의미하지 않는다.
- 우선순위: 보통
- 요약: Windows package와 Linux Docker 배포 구성을 clean system에서 최종 검증한다.
- 기존 검증 기준 (아래 모든 항목을 신규 실증한 것은 아니며, 내부용 종료 범위는 상세 문서 참조):
  - Windows package의 server, panel, tools, manual과 catalog 구성이 정의대로 포함된다.
  - 사용자 IODD 저장 및 검색 폴더 `device/io_link/iodd`와 Node-RED reference client/sample flow가
    Windows package에 포함된다.
  - Linux `.env`와 Windows `config.txt`의 지원 설정 및 기본값 차이가 문서화된다.
  - ESI/IODD 포함, 검색과 version 선택 규칙이 두 환경에서 검증된다.
  - 새 Windows/Linux PC에서 Basic mode 설치 및 smoke-test 절차가 그대로 재현된다.
- 상세: [RF-006 기능 명세](tasks/rf/RF-006-deployment-validation.md)

### RF-007 CMMT ESI/PDO 실장치 검증 확대

- 상태: `complete`
- 우선순위: 높음
- 요약: CMMT-AS/ST ESI catalog와 PDO configuration을 다양한 실장치 구성에서 검증한다.
- 완료 조건:
  - 지원 AS/ST model 및 ESI revision별 catalog parsing 결과가 기록된다.
  - required OD와 축별 PDO assignment/mapping readback이 기대값과 일치한다.
  - 6축 및 AS/ST 혼합 구성의 startup, enable과 motion smoke test가 통과한다.
  - 실패 fixture와 실장치 시험 절차가 회귀 가능한 형태로 보존된다.
- 상세: [RF-007 기능 명세](tasks/rf/RF-007-cmmt-hardware-validation.md)

### RF-008 ROS Bridge 후속 이관 및 테스트

- 상태: `out_of_scope`
- 우선순위: 해당 없음
- 요약: DEC-053에 따라 ROS/ROS2 및 MoveIt 연동을 프로젝트 범위에서 제외한다.
- 종료 기준: 구현 완료가 아닌 범위 제외. 기존 계획은 이력으로 보존하며 API 안정화 후 자동 재개하지 않는다.
- 상세: [RF-008 기능 명세](tasks/rf/RF-008-ros-bridge-migration.md)

### RF-009 Motion Server Trajectory API 정리

- 상태: `reserved`
- 우선순위: 보통
- 요약: 다축 trajectory command의 API 계약, mode별 동작과 책임 경계를 정리한다.
- 완료 조건:
  - trajectory/stop payload, 단위, validation과 완료·중단 응답이 명세된다.
  - PP/PV/CSP별 지원 범위와 반복 동작, 단축 move의 책임 경계가 확정된다. ROS/MoveIt 연동은 제외한다.
  - handler, feedback와 cancel/error path가 구현되고 virtual backend 자동 테스트가 통과한다.
  - 지원 mode의 실장치 smoke test 및 안전 제한 조건이 문서화된다.
- 상세: [RF-009 기능 명세](tasks/rf/RF-009-trajectory-api.md)

### RF-010 사용자 문서 최신화

- 상태: `complete`
- 완료: 2026-11-27 사용자 신규 환경 설정 검증 확인으로 내부용 1.0/DT Demo 범위에서 종료.
- 검증 한계: 이번 신규 환경은 Linux/Soft ESC 대상이다. 새 Windows PC·실제 Festo 장비 인수 완료를 의미하지 않는다.
- 우선순위: 보통
- 요약: 사용자 및 설치 매뉴얼을 최신 Motion Server 기능과 배포 구성에 맞춘다.
- 증거: 기존 Rev. 2.0 DOCX/PDF 렌더 검증과 DT Demo Linux 설정·기동 및 사용자 확인.
- 후속: 이후 Markdown 변경의 DOCX/PDF 재생성은 최종 패키지 준비에서 관리한다.
- 기존 검증 기준 (아래 모든 항목을 신규 실증한 것은 아니며, 내부용 종료 범위는 상세 문서 참조):
  - User Manual이 최신 API, authority, feedback, parameter access와 Basic mode를 설명한다.
  - Installation Manual이 Windows/Linux 설치, 설정과 ESI/IODD 규칙을 설명한다.
  - 문서 파일명, 내부 링크와 packaging 포함 검사가 통과한다.
  - 신규 사용자가 문서만으로 두 환경의 Basic mode 설치와 smoke test를 재현한다.
- 상세: [RF-010 기능 명세](tasks/rf/RF-010-user-documentation.md)

### RF-011 Windows Service 등록 및 파일 로그 옵션

- 상태: `complete`
- 진행: 비동기 로그·교체 등록·WinSW 패키징 완료. 실제 SCM/LocalSystem 기본 13개 및 장애 복구·Npcap 접근·저장 복원·강제 종료 추가 12개 검사 통과. 재부팅 시험은 사용자 지시로 제외. 실장비 동작 인수와 TD-042 API Restart는 별도 범위.
- 우선순위: 보통
- 요약: 서비스 등록 스크립트를 제공하고 이후 운영은 사용자가 Windows 기본 도구로 수행한다. 파일 로그는 실행 모드와 독립된 선택 기능이다.
- 완료 조건:
  - 중지된 동명 서비스를 기본값으로 교체 등록하며 실행 중이면 수동 중지를 안내한다. 스크립트는 자동 Start/Stop을 하지 않는다.
  - 서버 변경 없이 서비스 실행 및 Windows에서 중지 시 서버 종료가 가능한 기존 도구를 검토·선정한다. 보조 도구의 패키지 포함 여부를 검토 결과로 확정하고 사용자 운영 절차를 문서화한다.
  - 콘솔/서비스가 동일 서버 설정을 사용하며 공통 파일 로그의 활성화·경로·크기·보존 개수를 설정할 수 있다.
  - 초기 열기/운전 중 쓰기 실패에도 서버 실행을 유지하고 비동기 재시도·대기열·유실 집계 정책을 적용한다.
  - 별도 Windows 시험 환경에서 등록/교체·수동 운영·기본 복구 및 로그 보존을 검증한다.
- 상세: [RF-011 기능 명세](tasks/rf/RF-011-windows-service-logging.md)

### RF-012 CPX-AP 선택형 상세 Diagnostic

- 상태: `reserved`
- 우선순위: 낮음 (Optional Item)
- 요약: CPX-AP의 선택형 Diagnosis TxPDO를 사용하여 I/O station의 상세 Diagnostic을 제공한다.
- 완료 조건:
  - `0x1AF1` TxPDO의 활성화 여부, PDO assignment와 process-image 배치가 설정 계약으로 확정된다.
  - `0x6102` Category Status, active count, module number와 diagnosis code의 해석 기준이 문서화된다.
  - station 단위 Alarm/Fault 변환과 상세 module 정보의 표현 방식이 실제 장치 동작을 기준으로 검증된다.
  - 선택형 PDO를 사용하지 않는 구성의 기존 I/O 동작과 real/mock parity가 유지된다.
- 상세: [RF-012 기능 명세](tasks/rf/RF-012-cpx-ap-optional-diagnostic.md)

### RF-013 Virtual AP Module 및 IO-Link Parameter Device

- 상태: `pending`
- 재개 시점: 미정. 사용자 요청 시 재개한다.
- 우선순위: 보통
- 요약: Virtual CPX gateway 뒤에 AP module parameter와 IO-Link ISDU runtime 공간을 가진 가상 장치를 제공한다.
- 완료 조건:
  - 설정된 AP module별 parameter/instance runtime 공간과 IO-Link module/port별 ISDU runtime 공간이 생성된다.
  - gateway OD 요청이 Model_Update 시점에 대상 virtual device로 전달되고 data/status 응답에 반영된다.
  - 기존 Motion Server AP parameter 및 IO-Link ISDU API의 read/write와 Failure 계약이 그대로 동작한다.
  - 초기값, access, reset 정책과 지원 장치 범위가 문서화되고 자동 테스트가 통과한다.
- 상세: [RF-013 기능 명세](tasks/rf/RF-013-virtual-ap-iol-parameter-devices.md)

### RF-014 Virtual Device Simulation API

- 상태: `complete`
- 우선순위: 보통
- 요약: Control Panel과 외부 simulator에서 Virtual CPX의 DI/AI/IO-Link input을 조작하는 별도 API를 제공한다.
- 완료 조건:
  - virtual I/O id, module, channel/port 기준 input 설정·초기화와 공통 I/O input 조회 계약이 확정된다.
  - 주입한 DI/AI/IO-Link input이 다음 Model_Update cycle의 기존 I/O feedback에 반영된다.
  - mock backend에서만 사용할 수 있고 real backend에서는 안전하게 거부된다.
  - Control Panel과 외부 reference client 시나리오 및 자동 테스트가 통과한다.
- 상세: [RF-014 기능 명세](tasks/rf/RF-014-virtual-device-simulation-api.md)

### RF-015 IO-Link IODD 기반 Feedback 디코딩

- 상태: `complete`
- 우선순위: 보통
- 요약: IO-Link 포트별 raw 데이터와 qualifier를 유지하면서 선택된 IODD profile의 측정값·단위·상태 bit 해석 결과를 Feedback에 제공한다.
- 검증: 디코딩 16개 포함 전체 unittest 374개 통과. 4-port snapshot/JSON 약 0.15ms·14KB. 실센서 대조와 EXE 재빌드는 미수행.
- 완료 조건:
  - 포트별 raw/qualifier/decoded 응답 구조, 필드 식별자와 데이터 유효성 정책이 확정되고 API 문서에 반영된다.
  - 숫자로 선택한 profile 및 생략 시 첫 profile의 IODD metadata로 측정값과 상태 bit를 정확히 해석한다.
  - 미설정 IODD, 미지원 형식과 무효 입력을 정상 측정값과 구분하며 raw 데이터와 나머지 Feedback은 유지한다.
  - 독립 raw fixture, 다중 포트 격리, real/mock parity와 주기 Feedback 성능 회귀 검증이 통과한다.
- 상세: [RF-015 기능 명세](tasks/rf/RF-015-io-link-feedback-decoding.md)

### RF-016 Hidden Expert Mode

- 상태: `complete`
- 우선순위: 보통
- 요약: 개발자 전용 숨김 모드에서 Motion Server의 일부 raw access guard를 우회하여 실장치 진단과 commissioning 조사를 쉽게 한다.
- 검증: 전체 unittest 382개 통과.
- 완료 조건:
  - `MOTION_SERVER_EXPERT_MODE` 단일 숨김 설정이 추가되고 기본값은 off다.
  - 공개 README, 공개 API 문서, `.env.example`, Control Panel과 Node-RED Dashboard에는 일반 사용자 기능으로 노출하지 않는다.
  - normal mode에서는 CPX 내부 조사 후보 OD 등 Motion Server가 보호하던 raw access 차단을 유지한다.
  - expert mode에서는 command authority, runtime 상태 확인, transport 연결 확인, 장치 reject와 fault 처리는 유지한 채 API abstraction guard만 선택적으로 우회한다.
  - expert mode raw write는 로그에 명확히 남기고, read/write 실패는 기존 Success/Fail 및 typed Exception 계약으로 반환한다.
  - TD-032 같은 실장치 IO-Link ISDU 조사 절차에서 임시 probe script 없이 필요한 raw SDO 접근을 수행할 수 있다.
- 상세: [RF-016 기능 명세](tasks/rf/RF-016-hidden-expert-mode.md)

### RF-017 Persistent Device Parameter Store

- 상태: `complete`
- 완료: 2026-11-24 사용자 CLI history/revision 및 Factory Reset 수동 확인 후 1차 범위 완료 처리. RF-017 반영 패키지 실행 검증은 RF-006에서 추적한다.
- 우선순위: 보통
- 요약: 가상장치의 parameter snapshot을 영구 저장하고 변경 이력을 관리하여,
  서버 재시작 후 가상장치 파라미터를 복원한다. 장비 간 이전은 외부 애플리케이션 범위다.
- 확정 범위: 1차는 공통 저장소·CLI와 가상 CMMT 20개 Non-PDO 설정 OD. Profile velocity 0x6081 제외.
  CPX 연결은 후속 단계, AP/IOL 연결은 RF-013 재개 시 진행한다.
- 저장 방식: 전용 worker 비동기 저장. PDO/Model_Update는 DB commit을 기다리지 않으며 API Success는 commit 완료 후 반환한다.
- 완료 조건:
  - CMMT Axis, CPX station/module parameter와 IO-Link ISDU parameter를 공통 address model로
    식별하는 persistent parameter record가 정의된다.
  - 가상장치의 명시적 save 시 parameter snapshot을 Persistent Store에
    저장하고 변경 이력을 남긴다.
  - 서버 재시작 시 Virtual Device는 기본 OD 초기화 후 Persistent Store 값을 읽어 OD에 적용하고,
    Runtime Cache는 적용된 OD readback으로 다시 구성된다.
  - Factory Reset은 서버 종료 상태에서 CLI로 실행하고 다음 기동에 현재 선택한 non_pdo_configuration 기본값을 적용한다. 과거 이력은 유지한다.
  - CLI는 list/history/show/factory-reset 및 --json을 제공한다. 이력 자동 삭제와 export/import 등은 1차에서 제외한다.
  - MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_ENABLED(기본 0)로 활성화를 별도 제어한다.
  - 메인 설정 MOTION_SERVER_VIRTUAL_DEVICE_STORAGE_IDS의 slave_index:storage_id 목록으로 가상장치와 저장 ID를 연결한다.
  - storage_id와 MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_PATH를 명시하고 동일 값 재저장 시 새 revision을 만들지 않는다.
  - 저장 실패 시 이전 저장본/현재값을 유지하고 복원 데이터 오류는 초기화 실패로 처리한다.
  - 저장 대상은 장치 profile이 정의하고 저장 시점은 가상장치 모델이 결정한다.
  - 공통 Persistent Store는 전달된 데이터의 저장·이력·조회를 담당하며 가상장치 초기화가 복원한다.
  - 실장비 내부 non-volatile parameter save와 서버 Persistent Store 저장 결과 및 실패가 분리되어
    보고된다.
  - 가상장치는 실장치와 같은 OD 구조로 파라미터를 관리한다.
  - 실장비 snapshot 저장과 가상/실장비 간 이전은 외부 애플리케이션 범위로 제외한다.
  - 변경 이력, revision, timestamp와 저장/복원 실패 처리가 자동 테스트와 수동 검증으로 확인된다.
- 상세: [RF-017 기능 명세](tasks/rf/RF-017-persistent-parameter-store.md)

### RF-018 Gamepad Manual Multi-Axis Velocity Control

- 상태: `out_of_scope`
- 범위 변경일: 2026-11-24
- 우선순위: Motion Server 내 해당 없음
- 요약: Gamepad는 DT Demo 상위 애플리케이션에 연결하고, 상위 애플리케이션이 기존 Motion Server API 형식으로 명령을 전송한다.
- 후속 담당: DT Demo 애플리케이션/프로젝트. 관련 설계·구현·검증은 추후 해당 프로젝트에서 진행한다.
- 보존 정책: 기존 코드·설정·테스트·패키징·문서는 현재 저장소에 유지한다. 삭제·이동·비활성화하지 않는다.
- 상태 의미: 구현 완료가 아닌 향후 개발 범위 변경. 기존 설계와 미결 사항은 상세 문서에 참고 이력으로 보존한다.
- 상세: [RF-018 기능 명세](../control_panel/gamepad_control_panel/doc/RF-018-gamepad-manual-velocity-control.md)

### RF-019 AI 기반 Motion/I/O 시퀀스 생성 플랫폼

- 상태: `in_progress`
- 우선순위: 높음
- 요약: 사용자가 예제 프롬프트를 수정하여 자연어로 Motion/I/O 요구사항을 정의하면, AI가
  Motion Server의 정적 지식과 현재 시스템 정보를 바탕으로 검증 가능한 Python 시퀀스를 생성하는
  개발 경험을 제공한다.
- 1차 출력 형식: Python
- 책임 경계: 사용자 설치·commissioning·서버 설정/정상 구동 후, Agent가 설정을 읽어 시퀀스 프로그램을 생성한다.
- 구현 진행: `S01` 코드·자동 테스트 반영. Python 443개 / Node-RED 8개 통과. 실제 패키지 검증은 사용자 결정으로 S04에 이관.
- 단계 계획:
  - S01 `implemented`: Schema·서버·공식 client·예제·테스트·패키지 설정 전환
  - S02 `implemented`: [AI 안내](ai/README.md)·설정/시퀀스 가이드·사용자 프롬프트 4종, 문서/Schema 정합성 검사
  - S03 `implemented`: [Python AI 레퍼런스 프로그램](../reference_clients/python/examples/pick_place/README.md) — Pick & Place, 선택적 Teaching, 공통 CLI/Tkinter 실행 코드. 기본 자동 검증 완료
  - S04 `in_progress`: 통합/패키지 검증 완료. 기본 Pick & Place r2 독립 시험 8/8 및 사용자 수동 테스트 완료, 유효 평가 1/24. GUI r1 새 독립 생성물의 실제 Tk/Mock 기능 시험 9/9 통과, GUI 수동 확인 후 최종 승인 예정. 케이스별 토큰과 결과는 [RF-019 검증 기록](tasks/rf/RF-019-ai-motion-io-sequence-platform.md)에 통합 관리.
- S01은 공식 client까지 함께 전환하며 실제 패키지 빌드/실행 검증만 S04에서 일괄 진행한다.
- 완료 조건:
  - 사용자가 목적, 장치 역할, 초기 조건, 동작 순서, 완료 조건, timeout과 정지/Fault 정책을 수정할
    수 있는 대표 예제 프롬프트를 제공한다.
  - AI가 Motion Server의 개념, API 의미, 전제조건, 단위, 완료 판정, Failure와 복구 규칙을 추측 없이
    이해할 수 있는 정적 지식 패키지를 제공한다.
  - namespace별 표준 JSON Schema를 API 계약의 단일 원본으로 사용하고 서버 specification이 이를
    읽도록 한다. Motion Server 고유 의미는 `x-motion-server` 확장으로 표현한다.
  - API Success와 외부 시퀀스의 Feedback 기반 다음 단계 전환 조건을 분리하며, Motion Server core에는
    범용 동작 완료 판정이나 operation tracker를 추가하지 않는다.
  - 완료 조건·위치/속도 기본 허용치와 다축/속도 0 예외는 시퀀스 작성 가이드에 정의한다.
    API Schema에 시퀀스 정책을 넣지 않고 서버의 전제조건 검증을 client 인터락으로 중복하지 않는다.
  - config.txt/.env 기반 구성 파악, docs/ai 안내·가이드·프롬프트, 3축 Pick & Place 예제를 제공한다.
  - 선택적 Teaching과 Tkinter GUI 프롬프트를 제공하고 터미널/GUI는 동일 시퀀스 코드를 사용한다.
  - 현재 Axis/I/O 구성, 단위, limit와 지원 기능을 AI가 확인할 수 있는 runtime 정보 경계를 확정한다.
  - Motion Server API를 시퀀스 구성 block의 단일 계약으로 유지하고 AI 생성 코드는 기존 Python
    client로 API block을 직접 조합한다. Motion/I/O 명령을 중복 포장하는 helper는 만들지 않는다.
  - 기존 Python client에는 예제에서 반복이 확인된 Feedback 조건 대기, timeout과 cancellation 같은
    비도메인 실행 기능만 보완한다.
  - 생성 코드는 preflight, command authority, timeout, feedback 기반 단계 전환, Stop/Fault 처리와
    `finally` 안전 정리 구조를 따른다.
  - 대표 단일축/다축, I/O handshake와 Motion/I/O 복합 시퀀스를 Mock 환경에서 자동 검증한다.
  - 신규 AI 세션에서 최소 2개 모델 × 4개 시나리오 × 3회 생성·시험하며 제공 자료만으로 요구를
    구현하는지 확인한다. 추가 설명/수동 수정 여부와 실패 회차를 포함하여 기록한다.
  - 최소 모델 버전 제한 대신 실제 검증 모델·설정·자료 버전·환경·시나리오별 결과를 안내한다.
  - S04는 초기화된 환경과 독립 시험으로 평가한다. 문서 개선에 사용하지 않은 변형 시나리오를 포함하고
    생성 전 합격 항목·예산을 고정한다. 필수 동작 실패는 미관/품질 점수로 상쇄하지 않는다.
  - 자체 수정은 예산 내 무보조 수행에 포함하되 최초/최종/사람 보조 결과를 분리한다.
    3/3 관측 성공을 일반 신뢰도 보장으로 표현하지 않으며 전 모델 실패 시나리오는 미완료로 남긴다.
  - Node-RED flow 생성은 Python 시퀀스 패턴이 안정화된 이후의 후속 출력 형식으로 둔다.
- 상세: [RF-019 기능 명세](tasks/rf/RF-019-ai-motion-io-sequence-platform.md)

### RF-020 DualSense Haptic and Lightbar Feedback

- 상태: `out_of_scope`
- 범위 변경일: 2026-11-24
- 우선순위: Motion Server 내 해당 없음
- 요약: DualSense 진동·라이트바 및 외부 알람 연동은 DT Demo 상위 애플리케이션의 책임으로 둔다.
- 후속 담당: DT Demo 애플리케이션/프로젝트. 관련 설계·구현·검증은 추후 해당 프로젝트에서 진행한다.
- 보존 정책: 기존 코드·설정·테스트·패키징·문서는 현재 저장소에 유지한다. 삭제·이동·비활성화하지 않는다.
- 상태 의미: 구현 완료가 아닌 향후 개발 범위 변경. 기존 설계와 미결 사항은 상세 문서에 참고 이력으로 보존한다.
- 상세: [RF-020 기능 명세](../control_panel/gamepad_control_panel/doc/RF-020-dualsense-haptic-feedback.md)

### RF-021 Android Axis Control Panel

- 상태: `planned`
- 우선순위: 미정
- 진행: Android 지원 요구 등록. 구현 방식·초기 기능 범위 확정 전.
- 요약: 기존 Motion Server TCP/JSON API와 Python 통신·데이터 처리 코드를 활용해 Android용 축 제어 Panel을 제공한다.
- 완료 조건:
  - 지원 Android 기기에서 APK 설치·연결 및 확정된 초기 축 제어·상태 표시 기능이 동작한다.
  - Heartbeat·제어권·연결 단절과 Jog/앱 생명주기 정책을 실기기에서 검증한다.
  - 공통 코드 변경 시 기존 Windows/Linux Panel 회귀가 통과하고 배포·사용 안내를 제공한다.
- 상세: [RF-021 기능 명세](tasks/rf/RF-021-android-axis-control-panel.md)

## Tech Debt

### TD-003 Axis Server 과거 명칭 잔존

- 상태: `complete`
- 우선순위: 보통
- 요약: 서버를 가리키는 과거 `Axis Server` 명칭을 `Motion Server`로 통일한다.
- 완료 조건:
  - 사용자 노출 로그, 문서, script와 packaging 명칭이 `Motion Server`로 통일된다.
  - 호환성을 위해 유지하는 식별자는 목록과 제거 정책이 문서화된다.
  - 전체 저장소 명칭 검사가 허용 목록 외의 과거 명칭을 발견하지 않는다.
- 상세: [TD-003 기술 명세](tasks/td/TD-003-axis-server-naming.md)

### TD-004 Backend Capability Fallback과 오래된 Servo Interface

- 상태: `complete`
- 우선순위: 보통
- 요약: backend와 device profile의 선택 기능을 명시적인 capability 계약으로 표현한다.
- 완료 조건:
  - 지원 capability와 필수 method가 명시적인 interface 또는 object로 정의된다.
  - MockMaster와 PySOEMMaster가 동일한 staged startup 필수 lifecycle 계약을 구현한다.
  - capability 판단을 위한 `hasattr()` fallback이 제거된다.
  - axis restart는 `AXIS_RESTART` capability와 request/clear-request 계약으로 일관되게 표현된다.
  - mock 전용 `Axis` wrapper와 실제 공통 계약이 아닌 `ServoInterface`가 제거된다.
  - 필수 capability 누락은 startup 단계에서 구체적인 오류로 검증된다.
  - mock과 PySOEM backend의 capability 계약 자동 테스트가 통과한다.
- 상세: [TD-004 기술 명세](tasks/td/TD-004-backend-capability.md)

### TD-005 예외 경계와 오류 형식 불균일

- 상태: `complete`
- 우선순위: 높음
- 요약: 계층별 오류 유형과 Motion Server API 오류 응답 형식을 통일한다.
- 완료 조건:
  - transport, protocol, validation과 runtime 오류 유형이 구분된다.
  - 오류 유형별 API failure code와 Fail 응답 형식이 문서화된다.
  - broad exception은 승인된 최상위 경계로 제한되고 허용 위치가 검사된다.
  - 대표 오류와 복구 가능 여부를 검증하는 자동 테스트가 통과한다.
- 상세: [TD-005 기술 명세](tasks/td/TD-005-error-boundary.md)

### TD-006 설정 로더와 Bus Parser 중복

- 상태: `complete`
- 우선순위: 보통
- 요약: 모든 실행 경로가 공통 설정 loader와 동일한 bus model을 사용하게 한다.
- 완료 조건:
  - Motion Server와 packaging이 공통 parser 및 bus model을 사용한다.
  - ROS의 독자적인 프로젝트 설정 및 bus parser가 제거되고, 공통 model 연동은 후속 작업으로 분리된다.
  - continuation, indexed entry와 `axis:`/`io:` bus 형식의 해석 결과가 적용 경로에서 같다.
  - 중복 `.env`/bus parser가 제거된다.
  - 정상·오류 설정 fixture 기반 자동 테스트가 통과한다.
- 상세: [TD-006 기술 명세](tasks/td/TD-006-config-loader.md)

### TD-007 Control Panel 중복 및 대형 모듈

- 상태: `complete`
- 우선순위: 보통
- 요약: Control Panel의 중복 변환 로직과 대형 GUI 모듈을 책임별로 분리한다.
- 완료 조건:
  - catalog 변환은 하나의 공통 utility와 테스트로 관리된다.
  - IO/ROS Panel이 connection, state, parameter tab과 view builder 책임으로 분리된다.
  - 기존 사용자 동작을 검증하는 panel smoke test 또는 동등한 자동 검증이 통과한다.
  - 공개 entrypoint와 packaging 실행 방식이 유지된다.
- 상세: [TD-007 기술 명세](tasks/td/TD-007-control-panel-modules.md)

### TD-008 Device 및 Runtime 책임이 큰 모듈

- 상태: `complete`
- 우선순위: 보통
- 요약: device와 runtime 대형 모듈을 lifecycle 책임별 컴포넌트로 분리한다.
- 완료 조건:
  - catalog/configuration, PRE_OP setup, runtime PDO, diagnostics와 recovery 책임 경계가 문서화된다.
  - 각 책임이 독립적인 interface와 모듈로 분리된다.
  - 기존 public 동작을 고정하는 mock 회귀 테스트가 통과한다.
  - CMMT와 CPX 실장치 smoke test 절차 및 결과가 기록된다.
- 상세: [TD-008 기술 명세](tasks/td/TD-008-device-runtime-responsibility.md)

### TD-009 API 문서와 구현 불일치

- 상태: `complete`
- 우선순위: 높음
- 요약: 공개 API와 동작 설명이 구현에서 자동 검증되도록 한다.
- 완료 조건:
  - API specification, handler registry와 공개 문서의 command 목록이 일치한다.
  - 문서의 지원 여부, PDO 정책와 단위 설명이 현재 구현과 일치한다.
  - 문서 예제의 parse 또는 smoke test가 자동으로 실행된다.
  - CI가 API specification/handler/documentation 불일치를 실패로 검출한다.
- 상세: [TD-009 기술 명세](tasks/td/TD-009-api-documentation.md)

### TD-010 회귀 검증 실행 및 보고 체계

- 상태: `complete`
- 우선순위: 높음
- 요약: 기존 회귀를 profile·CI·JSON 보고로 통합하고 실장치 인수 절차를 분리한다.
- 검증: CI 45327417682에서 Windows/Ubuntu × Python 3.12/3.14 모두 성공.
  Windows는 기능 회귀이며 CSP/동기 제어 및 주기 성능 검증은 제외한다(DEC-057).
- 완료 조건:
  - 설정, ESI/IODD, PDO codec, API와 virtual servo 핵심 경로의 자동 테스트가 제공된다.
  - mock 회귀 테스트가 clean environment의 CI에서 통과한다.
  - 실장치 시험은 별도 marker/profile과 실행 절차를 가진다.
  - 실패 시 대상 기능과 원인을 식별할 수 있는 테스트 보고가 생성된다.
- 상세: [TD-010 기술 명세](tasks/td/TD-010-automated-tests.md)

### TD-014 Import 시점 전역 설정 로딩

- 상태: `complete`
- 우선순위: 보통
- 요약: import side effect를 제거하고 immutable configuration을 runtime에 주입한다.
- 완료 조건:
  - project module import가 파일이나 환경변수를 읽거나 변경하지 않는다.
  - 명시적인 loader가 server, EtherCAT/cycle/DC, motion, logging 및 device instance의
    immutable typed configuration을 생성하고 검증한다.
  - `MotionServerApplication`은 composition root로만 사용되고 하위 component는 필요한
    typed projection만 명시적으로 주입받는다.
  - 실제/가상 backend가 동일한 device instance config를 사용하며 전역 device profile,
    active configuration과 장치 코드의 환경 변수 접근이 제거된다.
  - 공통 pre-logging on/off와 length, command log 제외 계약이 검증된다.
  - derived velocity와 설명용 configured index가 설정, state와 공개 API에서 제거된다.
  - 서로 다른 configuration 두 개가 같은 process에서 격리되고 Windows/Linux entrypoint
    smoke test 및 전체 회귀 테스트가 통과한다.
  - 서로 다른 설정을 같은 process에서 격리하는 자동 테스트가 통과한다.
- 상세: [TD-014 기술 명세](tasks/td/TD-014-import-time-config.md)

### TD-015 Virtual Servo Device Profile 기반 OD/PDO 구성 정리

- 상태: `complete`
- 우선순위: 보통
- 요약: Virtual Servo의 OD/PDO 구성을 선택된 device profile 계약에 연결한다.
- 완료 조건:
  - device profile이 required OD role과 PDO configuration registry를 제공한다.
  - Virtual Servo에서 CMMT 모듈에 대한 직접 의존이 제거된다.
  - 축별 PDO configuration의 명시적 선택, 기본값과 잘못된 설정 오류가 지원된다.
  - mock과 실축 profile의 OD/PDO 선택 정책을 비교하는 자동 테스트가 통과한다.
  - SDO와 PDO가 동일한 profile/ESI 기반 OD Model의 runtime value를 사용한다.
- 상세: [TD-015 기술 명세](tasks/td/TD-015-virtual-servo-profile.md)

### TD-016 MockMaster의 Device-specific SDO 처리

- 상태: `complete`
- 우선순위: 높음
- 요약: MockMaster에서 device-specific SDO 의미를 제거하고 virtual device에 위임한다.
- 완료 조건:
  - MockMaster는 generic SDO transport만 담당한다.
  - 각 virtual device가 object access interface를 구현한다.
  - device-specific OD/PDO mapping이 해당 device package에서 관리된다.
  - MockSlave가 OD Bridge를 통해 SDO와 PDO 접근을 동일한 OD Model에 위임한다.
  - 기존 virtual servo SDO/PDO 동작과 신규 virtual device 확장 테스트가 통과한다.
- 상세: [TD-016 기술 명세](tasks/td/TD-016-mock-master-sdo.md)

### TD-017 Motion Server API Layer 구조 정리

- 상태: `complete`
- 우선순위: 보통
- 요약: API protocol boundary와 기능별 handler의 책임을 분리한다.
- 완료 조건:
  - API 처리 흐름이 `decoder -> validator -> router -> handler -> encoder`로 정리된다.
  - `api`에는 protocol boundary만 남고 기능별 handler가 별도 package에 배치된다.
  - registry와 API specification mismatch가 startup 전에 검출된다.
  - 구조 변경 후 syntax 및 registry import 검증이 통과한다.
- 상세: [TD-017 완료 기록](tasks/td/TD-017-api-layer.md)

### TD-018 Runtime 생성 단계 Initialization Error 처리

- 상태: `complete`
- 우선순위: 높음
- 요약: runtime 생성 오류에서도 진단과 복구 API를 제공하는 degraded server를 유지한다.
- 완료 조건:
  - configuration/profile/catalog 검증 실패가 initialization-error 상태로 표현된다.
  - runtime 생성 실패 후에도 TCP server와 진단·reset·reconnect API가 응답한다.
  - API와 server log가 동일한 원인 식별자와 오류 메시지를 제공한다.
  - mock 단계별 오류 주입, reconnect/reset lifecycle과 대표 CPX 설정 오류 테스트가 통과한다.
- 상세: [TD-018 기술 명세](tasks/td/TD-018-runtime-initialization-error.md)

### TD-019 프로젝트·저장소 및 설치 경로 변경

- 상태: `complete`
- 우선순위: 보통
- 요약: `ROS2_CIA402/virtual_ethercat` 기반 프로젝트·저장소·설치 경로를 Motion Server 명칭으로 이관한다.
- 완료 조건:
  - GitHub repository, 로컬 workspace와 Linux 설치 경로의 목표 명칭이 결정 문서에 확정된다.
  - Windows/Linux script와 문서가 새 경로를 기본값으로 사용한다.
  - 기존 경로에서 새 경로로 이전하는 절차와 rollback 방법이 제공된다.
  - Windows와 Linux clean checkout 및 Linux Basic mode startup 검증이 새 경로에서 통과한다.
- 상세: [TD-019 기술 명세](tasks/td/TD-019-project-path-migration.md)

### TD-020 Legacy 실행 식별자 Migration

- 상태: `complete`
- 우선순위: 보통
- 요약: 과거 프로젝트명을 포함한 container, image와 service 식별자를 직접 변경한다.
- 완료 조건:
  - legacy 실행 식별자와 신규 식별자의 mapping 및 직접 migration 절차가 문서화된다.
  - Docker/systemd/환경변수에서 신규 식별자만 사용한다.
  - 기존 설치의 일회성 cleanup과 신규 Linux 설치가 검증된다.
  - ROS 전용 legacy 식별자는 RF-008 범위로 명확히 제외된다.
- 상세: [TD-020 기술 명세](tasks/td/TD-020-legacy-runtime-identifiers.md)

### TD-021 Windows 실행 스크립트의 PYTHONPATH 중복 및 진단 출력 정리

- 상태: `complete`
- 우선순위: 낮음
- 요약: Windows 실행 스크립트가 프로젝트 경로를 `PYTHONPATH`에 중복 추가하지 않고 실제 project root만 출력하게 한다.
- 완료 조건:
  - Motion Server, Axis Control Panel과 IO Control Panel script가 project root를 한 번만 추가한다.
  - 같은 PowerShell process에서 반복 실행해도 `PYTHONPATH` 항목이 증가하지 않는다.
  - 정상 실행 로그는 전체 `PYTHONPATH` 대신 `Project root: <path>`만 출력한다.
  - 기존 외부 `PYTHONPATH` 항목의 순서와 값이 보존되고 PowerShell 구문 및 실행 검사가 통과한다.
- 상세: [TD-021 기술 명세](tasks/td/TD-021-windows-pythonpath.md)

### TD-022 Motion Server 초기화 로그의 책임 및 조건부 출력 정리

- 상태: `complete`
- 우선순위: 낮음
- 요약: 서버 초기화 로그에는 실제 적용된 server/runtime 설정만 출력하고 축별 device 상태는 분리한다.
- 완료 조건:
  - 초기화 INFO 로그가 server/runtime 요약 필드만 포함한다.
  - DC와 CSP 세부 parameter는 해당 기능의 실제 활성 조건에서만 출력된다.
  - `statuswords`, software position limits와 actual positions가 서버 초기화 요약에서 제거된다.
  - backend, DC와 motion-mode 조합별 출력 테스트가 실제 적용 상태 및 필드 계약을 검증한다.
- 상세: [TD-022 기술 명세](tasks/td/TD-022-startup-log-boundary.md)

### TD-023 Virtual Servo OD 초기값의 Startup 덮어쓰기

- 상태: `complete`
- 우선순위: 보통
- 요약: 가상축 생성 직후 서버 motion limit 설정이 profile의 OD 초기값을 덮어쓰는 실축과의 비대칭을 제거한다.
- 완료 조건:
  - required non-PDO OD 존재 계약과 이름 있는 Non-PDO configuration이 분리된다.
  - slave별 Non-PDO configuration으로 가상축의 linear/rotary, 단위와 motion limit를 독립적으로 초기화한다.
  - Virtual Servo 생성 및 runtime reset 시 선택된 Non-PDO configuration이 적용된다.
  - 같은 configuration의 축은 공통값으로 초기화되고 writable OD만 SDO를 통해 축별 변경할 수 있다.
  - `MOTION_SERVER_MAX_VELOCITY`, `MOTION_SERVER_ACCELERATION`, `MOTION_SERVER_DECELERATION`과 대응 command-line option 및 fallback이 제거된다.
  - CSP jerk는 메인 설정의 `MOTION_SERVER_CSP_PROFILE` 다음 `MOTION_SERVER_CSP_JERK`와 `MotionConfig.csp_jerk`로 관리된다.
  - MotionController의 velocity, acceleration과 deceleration 제한은 device OD readback으로 구성된다.
  - profile/motion limit readback 실패는 장치 값을 덮어쓰지 않고 0 기반 안전 fallback으로 처리된다.
  - user position unit과 converting unit readback 실패도 잘못된 scale로 계속하지 않고 initialization error로 처리된다.
  - device OD parameter는 명시적인 설정 명령을 실행할 때만 변경된다.
  - mock과 실축 startup이 기존 device parameter를 동일하게 읽어 runtime 상태를 구성한다.
  - 서버 제어용 축 parameter는 단일 typed runtime cache에 보관되고 startup, 설정 변경과 reset 후 OD readback으로 동기화된다.
  - Non-PDO configuration validation, startup/reset 이후 값, readback 실패와 명시적 설정 변경을 검증하는 자동 테스트가 통과한다.
- 상세: [TD-023 기술 명세](tasks/td/TD-023-virtual-od-startup-defaults.md)

### TD-024 Axis Control Panel 초기 임시 연결 제거

- 상태: `complete`
- 우선순위: 높음
- 요약: Axis Control Panel의 일회성 연결을 제거하고 상시 연결의 첫 feedback으로 축 topology를 초기화한다.
- 완료 조건:
  - Control Panel 시작 시 `system/axes/status`를 위한 별도 임시 TCP 연결을 만들지 않는다.
  - 상시 연결의 첫 feedback 배열 길이로 축 수를 확정하고 로컬 설정/default로 축 이름을 만든다.
  - 축 수 확정 전에는 연결과 Server health를 표시하는 bootstrap 화면만 제공한다.
  - UI 생성 후 한 번 요청한 full status로 단위·설정·metadata를 보완한다.
  - 시작 과정에서 동일 status 요청과 client 연결이 중복되지 않는다.
  - 정상적인 Control Panel 시작·종료가 서버에서 connection reset 오류로 기록되지 않는다.
  - 연결 실패와 지연 feedback에서 임의의 1축 fallback을 확정하지 않는다.
  - UI 생성 후 축 수 변경은 동적으로 재구성하지 않고 Panel 재시작 필요 상태와 제어 제한으로 처리한다.
  - 정상·Bus 단절·초기화 실패 feedback과 bootstrap 회귀 자동 테스트가 통과한다.
- 상세: [TD-024 기술 명세](tasks/td/TD-024-axis-panel-bootstrap-connection.md)

### TD-025 Runtime Parameter Cache 관리 체계 확장

- 상태: `complete`
- 우선순위: 보통
- 요약: CMMT와 CPX를 포함한 장치 runtime parameter cache를 공통 refresh·validity·Diagnostic 체계로 확장한다.
- 진행 상황:
  - 공통 `RuntimeParameterAddress`, `RuntimeParameterDefinition`, `RuntimeParameterValue`,
    `RuntimeParameterCache` 모델을 추가했다.
  - 기존 CMMT `AxisParameterRuntimeCache`가 축별 projection field를 유지하면서 공통 cache에
    definition/value를 함께 등록·갱신하도록 했다.
  - RF-005 recovery refresh 실패 시 axis cache invalidation과 `PARAMETER_REFRESH_FAILED`
    Diagnostic detect/resolve 경계를 추가했다.
  - Axis/IO EtherCAT OD, CPX AP parameter, IO-Link ISDU read/write 성공 결과가 공통 cache에
    반영되도록 했다.
  - 공개 refresh API는 만들지 않고 startup/recovery/parameter access 내부 경계에서 cache를 갱신한다.
  - RF-017 Persistent Store의 실제 저장 포맷, 변경 이력, restart restore는 RF-017로
    분리했다.
- 완료 조건:
  - CMMT Axis, CPX station/module parameter와 IO-Link ISDU parameter를 표현할 runtime cache
    definition, source, validity와 갱신 시각 모델이 확정된다.
  - 서버 제어, status/API 응답 또는 recovery 후 정합성에 필요한 parameter만 cache 대상으로 정의된다.
  - 축/장치/항목별 명시적 refresh와 일반 parameter write 후 cache 갱신 또는 invalidation이 구현된다.
  - RF-005의 PySOEM Axis restart 및 Bus reconnect 완료 후 해당 cache refresh와 invalid 처리가 수행된다.
  - readback 실패, 외부 commissioning 변경과 다중 항목 갱신 정책이 정의된다.
  - Persistent Store, 변경 이력, 서버 재시작 후 virtual parameter restore는 RF-017로 분리된다.
  - CMMT/CPX device provider 경계와 Diagnostic 연동 자동 테스트가 통과한다.
- 상세: [TD-025 기술 명세](tasks/td/TD-025-runtime-parameter-cache.md)

### TD-026 실장치 Identity 불일치의 초기화 오류 경계 정리

- 상태: `complete`
- 우선순위: 보통
- 요약: 실제 EtherCAT slave identity와 설정 DeviceProfile의 예상 가능한 불일치를 typed initialization failure로 분류하고 일반 traceback 노출을 제거한다.
- 완료 조건:
  - adapter 연결, topology/layout, CPX AP module layout, device identity와 PDO mapping 불일치의 안정적인 cause 경계가 결정된다.
  - CMMT-AS/ST와 CPX-AP-I-EC station identity mismatch가 `DEVICE_IDENTITY_MISMATCH`로 분류된다.
  - 예상된 identity mismatch는 구조화된 초기화 실패로 보고되고 Python traceback을 출력하지 않는다.
  - 예상하지 못한 내부 exception만 최상위 초기화 경계에서 traceback을 한 번 기록한다.
  - 실패 후 불완전 runtime이나 가상축 없이 degraded server 상태·Diagnostic·복구 계약이 유지된다.
  - CMMT-AS/CMMT-ST mismatch, CPX station mismatch와 정상 startup/reconnect 회귀 테스트가 통과한다.
- 상세: [TD-026 기술 명세](tasks/td/TD-026-device-identity-initialization-boundary.md)

### TD-027 Control Panel의 Motion Server 상태 및 Axis 오류 표시 보완

- 상태: `complete`
- 우선순위: 높음
- 요약: Axis/IO Control Panel에서 Motion Server의 runtime·Diagnostic 상태를 지속적으로 확인하고 Axis Panel Motion Tab에 선택 축의 오류 상세를 표시한다.
- 완료 조건:
  - Axis 및 IO Control Panel이 TCP 연결 상태와 별도로 Server initialized/runtime/Diagnostic 상태를 표시한다.
  - initialization-error, bus-disconnected, fault와 normal 전환이 두 Panel에 지연 없이 일관되게 반영된다.
  - Axis Panel Motion Tab의 `Error` 항목이 선택 축의 활성 Fault/Alarm과 Drive 오류 상세를 표시한다.
  - 오류 해제·fault-reset·reconnect 후 낡은 오류 표시가 남지 않고 정상 상태로 복귀한다.
  - 정상, Axis Fault, Bus 단절, Initialization Error 및 재연결 UI 갱신 자동 테스트가 통과한다.
- 상세: [TD-027 기술 명세](tasks/td/TD-027-control-panel-status-diagnostics.md)

### TD-028 Virtual OD Bridge의 장치 시퀀스 책임 제거

- 상태: `complete`
- 우선순위: 높음
- 요약: Virtual OD Bridge에서 Servo reset/save 의미를 제거하고 실축과 동일한 Motion Server
  시퀀스와 Virtual Device 내부 반응을 분리한다.
- 완료 조건:
  - `VirtualOdBridge`는 OD access, SDO 변환과 PDO 동기화만 담당한다.
  - Bridge에서 device reset, parameter save와 Servo 전용 role 분기가 제거된다.
  - Motion Server와 DeviceProfile의 restart/save 시퀀스는 Mock/PySOEM backend에서 동일하게 유지된다.
  - Virtual Servo는 명령 OD write에 대한 장치 내부 반응만 담당한다.
  - `MockSlave`는 장치 의미를 해석하지 않는다.
  - Bridge 단독 접근에는 side effect가 없고 Model_Update 경로에서는 기존 virtual device 동작이
    유지되는 자동 테스트가 통과한다.
- 상세: [TD-028 기술 명세](tasks/td/TD-028-virtual-od-bridge-boundary.md)

### TD-029 Virtual OD Bridge의 PDO/SDO-OD 연결 복원

- 상태: `complete`
- 우선순위: 높음
- 요약: SDO 직접 주소와 `PDO_Configuration` mapping을 공통 Virtual OD Bridge에서 하나의
  OD Model에 연결하고 Virtual Device를 PDO 객체로부터 분리한다.
- 완료 조건:
  - SDO는 요청의 index/sub-index로 OD Model을 직접 read/write한다.
  - PDO는 선택된 `PDO_Configuration`을 mapping 단일 원본으로 사용한다.
  - Mock/PySOEM Master의 공통 MasterPdoRuntime이 DeviceProfile PdoCodec으로 PDO 객체와 raw
    payload를 변환한다.
  - raw RxPDO payload-to-OD와 OD-to-raw TxPDO payload 연결은 공통 Bridge가 담당한다.
  - Virtual Device는 PDO 객체나 OD write callback이 아니라 Model_Update 시점의 OD 상태에만
    반응한다.
  - MockSlave는 장치별 구현과 role 의미에 의존하지 않는다.
  - SDO/PDO 공유 OD 값, cycle 순서와 reset/save 회귀 자동 테스트가 통과한다.
- 상세: [TD-029 기술 명세](tasks/td/TD-029-virtual-od-bridge-pdo-sdo-routing.md)

### TD-030 Mock/실축 PDO 직렬화 책임 비대칭

- 상태: `complete`
- 우선순위: 높음
- 요약: Mock/PySOEM 모두 Master 측에서 PDO를 직렬화하고 같은 prepare/send/receive cycle 계약을
  사용하도록 책임을 대칭화한다.
- 후속 작업: `RF-001`
- 완료 조건:
  - MockMaster와 PySOEMMaster가 공통 MasterPdoRuntime에서 RxPDO encode와 TxPDO decode를 수행한다.
  - `prepare`에서 output을 생성하고 `send`에서 snapshot을 확정하며 `receive`에서 input을 decode한다.
  - MockSlave는 raw PDO/SDO endpoint만 담당하고 RxPDO/TxPDO 객체와 PdoCodec을 소유하지 않는다.
  - VirtualOdBridge와 Virtual Device의 TD-029 책임 경계가 유지된다.
  - lifecycle, snapshot, 다중 slave, WKC와 timing field의 backend parity test가 통과한다.
  - Mock CMMT도 PRE-OP에서 기존 DeviceProfile sequence로 PDO assignment/mapping을 SDO write하고
    readback을 검증한 뒤 실제 mapping을 MasterPdoRuntime에 적용한다.
  - `DEC-034`, TD-029와 RF-001 문서가 최종 책임 구조와 일치한다.
- 상세: [TD-030 기술 명세](tasks/td/TD-030-mock-pdo-transport-parity.md)

### TD-031 Bus 단절 중 장치 조회 차단 및 요청 오류 격리

- 상태: `complete`
- 우선순위: 높음
- 요약: Bus 단절 중 장치 통신이 필요한 조회를 차단하고 요청 오류가 서버 전체 중단으로 이어지지 않도록 예외 경계를 정리한다.
- 완료 조건:
  - 단절 중 AP/IOL/EtherCAT 장치 접근 조회가 SDO 호출 전에 기존 Fail로 거부되고 상태/Feedback/recovery는 유지된다.
  - 조회 검증 이후 transport가 닫혀도 통신 Fail로 처리되며 일반 RuntimeError로 오분류하지 않는다.
  - malformed request와 client 오류가 listener/다른 client를 종료하지 않고 normal/disconnected/degraded loop 회귀가 통과한다.
  - 동일 TCP의 후속 상태 조회와 reconnect 후 파라미터 조회를 검증하고, 실제 다운 신고와 최초 단절 원인의 확인/미확인 근거를 기록한다.
- 진행 상황:
  - API spec에 transport 의존성 표시를 추가하고 BUS_DISCONNECTED에서 SDO 기반 조회를 사전 차단했다.
  - 닫힌 PySOEM transport 접근은 `RuntimeError` 대신 `CommunicationException("bus_transport_disconnected")`로 분류한다.
  - malformed/non-object JSON 요청은 client 단위 `INVALID_REQUEST` Fail로 응답하고 후속 요청 처리를 유지한다.
  - 자동 회귀: 전체 unittest 402개 통과.
  - 실장치 BUS 단절 상태에서 수정 코드 재시작 후 동일 증상이 해소됨을 확인했다.
- 상세: [TD-031 기술 명세](tasks/td/TD-031-disconnected-request-isolation.md)

### TD-032 CPX IO-Link ISDU Parameter Read/Write 실패

- 상태: `complete`
- 우선순위: 높음
- 요약: CPX-AP-I-EC 펌웨어 업데이트 이후 IO-Link ISDU Access object가
  `0x2001 + module_slot * module_index_stride` 규칙으로 접근 가능함을 확인했다. 예:
  `MOTION_SERVER_IO_io0_MODULE_PDO_INDEX_STRIDE=0x0010`이고 IOL module이 slot 1이면
  `0x2011`.
- 완료 조건:
  - 공개 `system/io/iol/param_read`와 `system/io/iol/param_write`가 configured module stride를
    반영한 ISDU Access object를 사용한다.
  - `system/io/iol/param_catalog`가 같은 object index를 표시한다.
  - IO-Link process data decoding과 CPX module parameter read/write는 계속 사용할 수 있다.
  - 대표 실장치 port에서 read smoke test가 성공하고, write 가능한 parameter 또는 read-only write
    rejection이 확인된다.
- 상세: [TD-032 기술 명세](tasks/td/TD-032-cpx-iol-isdu-parameter-access.md)

### TD-033 CPX EtherCAT Parameter Catalog 응답 일관화

- 상태: `complete`
- 우선순위: 보통
- 요약: CPX EC Parameter catalog가 AP module object 중심으로 응답하여 EtherCAT general object,
  identity, diagnosis history, sync/PDO assignment 같은 CPX-AP-I-EC 본체 OD가 catalog에 표시되지 않는다.
- 완료 조건:
  - `system/io/ethercat/param_catalog`가 설정된 CPX station의 station-level object를 반환한다.
  - `module` 또는 `slot` selector가 들어오면 `INVALID_ARGUMENT`로 거부한다.
  - catalog 응답에서 `station`, `identity`, `diagnosis`, `sync`, `pdo_mapping` 등 사용자가 구분할 수 있는
    `scope`/`group` 정보를 제공한다.
  - `ro p`는 `access: "ro"`로 표시하며 PDO mapping 구성용 `pdo_mapping` 필드는 추가하지 않는다.
  - `0x1000`, `0x1001`, `0x1018`, `0x10F1`, `0x10F3`, `0x10F8`, `0x1600...`,
    `0x1A00...`, `0x1C12...`, `0x1C13`, `0x1C32...` 계열 대표 object가 catalog에 노출된다.
  - IO Control Panel EC Parameter 탭에서 CPX 본체 EtherCAT parameter와 AP module parameter가 섞이지 않는다.
- 상세: [TD-033 기술 명세](tasks/td/TD-033-ec-parameter-catalog-scope.md)

### TD-034 Linear/Rotary Velocity Command 허용 범위 정리

- 상태: `complete`
- 우선순위: 보통
- 요약: RF-018의 다축 velocity control을 위해 기존 `system/axis/move_vel`과 `system/axes/move_vel`의 linear/rotary 허용 범위를 정리한다.
- 후속 작업: `RF-018`
- 진행 상황:
  - `pv_allowed`를 known linear/rotary axis의 velocity mode 사용 가능 조건으로 정리했다.
  - 서버 `move_vel` 경로에서 rotary 전용 gate를 제거했다.
  - target velocity가 axis별 motion limit을 초과하면 `LIMIT_VIOLATION`으로 거부하도록 했다.
  - Axis Control Panel의 PV/velocity 관련 표시도 linear/rotary 모두 허용하는 계약과 맞췄다.
  - Linear + rotary 혼합 다축 velocity command와 velocity limit 회귀 테스트를 추가했다.
- 완료 조건:
  - 기존 command authority, enabled state, fault state, motion limit, software limit와 timeout safety 계약을 유지한다.
  - 현재 `pv_allowed`가 Profile Velocity mode 선택 가능 여부와 API velocity command 허용 여부를 섞고 있는 지점을 정리한다.
  - linear axis와 rotary axis 모두에서 `move_vel`을 허용하도록 필요한 제한을 제거하거나 velocity command 전용 조건으로 전환한다.
  - linear는 mm/s, rotary는 deg/s 기준의 unit conversion과 axis별 velocity limit가 검증된다.
  - `system/axes/move_vel`이 X/Y/Z/Rotation 동시 수동 velocity command에 사용할 수 있음을 자동 테스트로 확인한다.
  - Axis Control Panel의 PV/velocity 관련 표시가 서버 계약과 일치한다.
- 상세: [TD-034 기술 명세](tasks/td/TD-034-linear-rotary-velocity-command.md)

### TD-035 TCP Listener 기동 실패 예외 처리

- 상태: `complete`
- 우선순위: 높음
- 요약: 예약/점유 포트 등으로 TCP listener 기동이 실패하면 traceback 대신 명확한 원인을 기록하고 자원을 정리한 뒤 통제된 실패 종료로 처리한다.
- 완료 조건:
  - 정상/degraded/configuration-error 시작 모두 socket 생성/bind/listen의 예상 가능한 OS 오류를 처리한다.
  - endpoint, 실패 단계, OS 오류 번호와 원인을 보존하고 비정상 종료 코드를 반환한다.
  - 획득한 runtime/bus/socket을 정리하며 임의 포트 변경이나 OS 설정 변경은 하지 않는다.
  - 접근 거부/포트 점유/listen 실패 및 정상 재기동 회귀 시험이 통과한다.
- 상세: [TD-035 기술 명세](tasks/td/TD-035-listener-startup-failure-handling.md)

### TD-036 Stop Command의 Enabled 상태 독립성

- 상태: `complete`
- 우선순위: 높음
- 요약: Stop은 대상 Axis의 Enabled 상태와 관계없이 motion target을 제거하고 Disabled 상태를 유지한다.
- 후속 작업: `RF-018`
- 완료 조건:
  - `system/axis/stop`과 `system/axes/stop`이 Enabled, Disabled와 혼합 대상에서 거부되지 않는다.
  - PV target velocity는 Enabled 여부와 관계없이 0으로 초기화된다.
  - Enabled Axis에는 mode별 controlled stop을 적용하고 Disabled Axis는 자동 enable하지 않는다.
  - 실제 장치 접근 실패만 기존 PartialFailure 계약으로 보고한다.
- 상세: [TD-036 기술 명세](tasks/td/TD-036-stop-command-enabled-state-independence.md)

### TD-037 모든 TCP Client 왕복 Heartbeat와 Authority Owner 연결 종료 감지

- 상태: `complete`
- 우선순위: 높음
- 요약: 모든 TCP client에 순차 challenge/response Heartbeat를 적용하고 authority owner 연결 종료에서
  TD-038의 공통 motion 안전 종료를 호출한 뒤 authority와 session을 정리한다.
- 선행 작업: `TD-038`
- 후속 작업: `RF-018`
- 완료 조건:
  - server가 모든 TCP client에 기본 50 ms 주기로 증가 sequence를 보내고 `N + 1` 응답을 검증한다.
  - server와 client가 기본 200 ms timeout을 단조 시계로 판정하며 stale/duplicate 응답은 deadline을
    갱신하지 않는다.
  - non-owner 연결 종료는 원인과 관계없이 해당 연결만 정리한다. authority owner 연결 종료는 Heartbeat
    timeout, EOF, reset과 송수신 오류 모두에서 TD-038의 전체 Axis motion 안전 종료, authority 회수와
    연결 종료를 수행한다.
  - 공통 client library와 Axis/IO Control Panel을 포함한 모든 공식 client 및 adapter가 동일 Heartbeat
    계약으로 일괄 전환된다.
  - timeout 연결의 pending request와 늦은 frame이 폐기되고 재연결 후 authority를 자동 획득하지 않는다.
  - 정상 왕복, 양방향별 blackhole, client 종료, stale/duplicate sequence와 owner/non-owner timeout이
    자동 테스트로 검증된다.
- 상세: [TD-037 기술 명세](tasks/td/TD-037-tcp-client-heartbeat.md)

### TD-038 Command Authority 정상/비정상 해제의 전체 Axis Motion 종료

- 상태: `complete`
- 우선순위: 높음
- 요약: explicit authority release에서는 모든 Axis를 Stop하고 Enabled를 유지하며, owner 연결 종료에서는
  모든 Axis를 Disable/Quick Stop한 뒤 authority를 해제한다.
- 후속 작업: `TD-037`, `RF-018`
- 완료 조건:
  - `system/authority/release`는 모든 Axis에 Stop을 적용하고 Enabled 상태를 유지하며, Feedback에서 모든 Axis
    Standstill을 확인한 뒤 authority를 해제한다.
  - owner connection close는 모든 Axis motion target을 제거하고 Disable/Quick Stop을 적용한다.
  - PV, PP, CSP, trajectory, Jog와 Homing의 진행 중 동작 및 pending target이 모두 정리된다.
  - release 대기 중에는 새 motion command를 거부하고 server cycle을 막지 않는 비동기 상태로 진행한다.
  - Standstill 대기 timeout은 2초이며 Stop 일부 실패나 timeout에서는 전체 Axis Disable/Quick Stop으로
    전환한다. fallback 성공 시 authority를 해제하고 response/Diagnostic에 원인을 남기며 fallback 일부
    실패 시 authority를 유지한다.
  - connection close는 일부 실패에도 나머지 Axis 처리와 authority 해제를 계속하고 Diagnostic으로 결과를
    남긴다.
  - non-owner 연결 종료와 authority 없는 release 실패는 Axis motion에 영향을 주지 않는다.
- 상세: [TD-038 기술 명세](tasks/td/TD-038-authority-release-motion-shutdown.md)

### TD-039 EtherCAT Slave 탐색 실패 예외 분류 및 로그 정리

- 상태: `complete`
- 우선순위: 높음
- 요약: EtherCAT 탐색 실패/장치 수 부족을 예상 연결 실패로 분류하고 일반 RuntimeError traceback 대신 상세 원인을 안내한다.
- 완료 조건:
  - 음수 탐색 결과와 정상 탐색 후 장치 수 부족을 구분한다.
  - 예상 실패의 기본 로그에서 traceback을 제거하되 기대 수/반환값/원인 정보는 보존한다.
  - 기존 degraded TCP 및 recovery 계약, 실패 자원 정리가 유지된다.
  - 실패 분류/로그와 정상 연결 회귀가 통과하고 예상하지 못한 오류 정보는 유지한다.
- 상세: [TD-039 기술 명세](tasks/td/TD-039-ethercat-discovery-failure-classification.md)

### TD-040 32 bit DC Clock Rollover 연속 시간 보정

- 상태: `complete`
- 우선순위: 높음
- 관련 작업: `TD-018`, `TD-030`, `RF-005`
- 요약: 기준 ESC의 32 bit DC 시각을 연속 누적해 rollover에서 송신 scheduling 위상이
  바뀌는 문제를 수정하고 64 bit 시각은 보존한다.
- 완료 조건:
  - 기준 slave의 실제 DC 폭을 판별하며 수신, 송신 추정과 phase lock이 같은 시각을 사용한다.
  - 1/2/4 ms 다중 rollover에서 위상과 송신 deadline 연속성이 자동 검증된다.
  - startup/cyclic 수신, 반복 조회, timeout, 재연결과 불연속 실패 처리가 검증된다.
  - 관련 PDO/backend/초기화/복구 회귀가 통과한다.
- 후속 확인: 구현 및 자동 검증 완료. 실장비 2 ms CSP 재캡처와 축 소음 해소 여부는 미확인이다.
- 상세: [TD-040 기술 명세](tasks/td/TD-040-dc-clock-rollover-continuity.md)

### TD-041 Axis Control Panel 초기 연결 화면의 Bus Reconnect

- 상태: `complete`
- 우선순위: 보통
- 요약: 축 정보가 없는 초기 연결 화면에서 제어권 요청/해제와 Bus Reconnect를 제공한다.
- 완료 조건:
  - 축 수 0에서도 제어권과 reconnect 버튼을 사용할 수 있으며 요청이 중복 전송되지 않는다.
  - 응답/실패/연결 단절을 표시하고 자동 authority 획득이나 재전송을 하지 않는다.
  - 축 feedback 수신 후 본 화면 전환 및 관련 회귀 검증이 통과한다.
- 상세: [TD-041 기술 명세](tasks/td/TD-041-axis-panel-bootstrap-recovery.md)

### TD-042 Server Restart의 동일 프로세스 내 전체 재초기화

- 상태: `complete`
- 완료: 2026-11-24 단위/Mock 628개, TCP 2개, 실제 LocalSystem 서비스 16개 검사 통과.
- 우선순위: 높음
- 관련 작업: RF-011
- 요약: system/server/restart를 새 프로세스 실행 대신 PID를 유지하는 서버 전체 재초기화로 변경한다.
- 완료 조건:
  - 설정 재로드 및 Diagnostic/runtime/listener 재생성이 같은 PID에서 수행된다.
  - 연결·제어권·장치·worker·잠금을 정리하며 반복 실행 시 자원 누수가 없다.
  - 기존 초기화 실패 정책과 외부 종료 우선 동작을 유지한다.
  - 서비스 실행 상태를 유지하는 API Restart 통합 검증 및 의미 변경 문서화가 완료된다.
- 상세: [TD-042 기술 명세](tasks/td/TD-042-server-restart-in-process-reinitialization.md)

### TD-043 일반 DI/AI 입력 유효성 전달 및 CPX 진단 연계

- 상태: `open`
- 우선순위: 높음
- 재개: Soft ESC 마무리 후 추가 논의·계약 확정. 현재 구현 보류.
- 관련 작업: DEC-020, RF-012
- 요약: 일반 DI/AI의 마지막 수신값과 모듈 단위 유효성을 분리하여 API와 화면에 전달한다.
- 완료 조건:
  - RF-012 진단 수집에 연계한 모듈별 valid/invalid/unknown 판정 근거와 한계가 확정된다.
  - 미지원·미수집·복수 장애에서 근거 없는 정상 판정을 하지 않는다.
  - API Schema·조회/feedback·화면에서 값과 유효성이 구분된다.
  - 정상/장애/복구, 진단 활성/비활성, Bus 단절/reconnect 및 매핑 회귀가 검증된다.
- 상세: [TD-043 기술 명세](tasks/td/TD-043-cpx-module-input-validity.md)

### TD-044 CPX 0x27F1 파라미터 저장 API 의미 정합성

- 상태: `open`
- 우선순위: 높음
- 재개: Soft ESC 마무리 후 추가 논의·계약 확정. 현재 구현 보류.
- 관련 작업: RF-003
- 요약: 제조사의 저장/갱신·저장 데이터 삭제 동작과 다른 volatile/non_volatile API 해석을 정리한다.
- 완료 조건:
  - 제조사 동작과 공개 API 계약의 대응이 확정된다.
  - 코드·Schema·화면·문서에서 저장 대상 선택으로 오해하는 표현이 정리된다.
  - 저장/삭제의 현재값·재기동 영향과 권한·실패 처리를 검증한다.
  - 기본값 복원의 지원/제외 범위 및 실장치/Soft ESC 검증 결과를 기록한다.
- 상세: [TD-044 기술 명세](tasks/td/TD-044-cpx-parameter-storage-semantics.md)

### TD-045 IO Control Panel 아날로그 출력 UI 누락

- 상태: `open`
- 우선순위: 보통
- 요약: 기존 analog output_write API를 IO Control Panel에서 조작할 수 있도록 AO UI를 추가한다.
- 완료 조건:
  - IO·Module·Channel·raw 정수 출력값·Apply로 기존 API를 호출한다.
  - AO 미구성·입력 오류·제어권 없음·요청 실패를 표시한다.
  - Mock AO 값 반영과 타 채널 보존, 명시적 Apply 이외 자동 출력 없음을 검증한다.
  - DO 및 Virtual Input Simulation 회귀와 사용 문서 갱신이 완료된다.
- 상세: [TD-045 기술 명세](tasks/td/TD-045-io-panel-analog-output.md)

### TD-046 운전 중 명령 접수 제한 및 Jog 비동기 상태 전이

- 상태: `open`
- 우선순위: 높음
- 진행: 2026-12-08 Jog 비동기 전이·공통 3사이클 정지 판정 및 실장비 Jog 검증 완료. PP/PV·Homing·명시적 모드 변경 접수 제한은 TD-053에서 구현했다. 수정본 혼합 X축 저속 PP·PV·Jog 인수 결과는 TD-055 참조. 확인된 PV 모드의 연속 속도 갱신은 TD-053에서 후속 검증.
- 관련 작업: TD-037, TD-038, TD-051 / DEC-050, DEC-051, DEC-052 / [TD-053 PP ACK 비동기 전환](tasks/td/TD-053-pp-setpoint-handshake.md)
- 요약: 운전 중 신규 모션·모드 변경의 접수를 제한하고 Jog 진입·정지·복원 대기로 TCP/Heartbeat 처리가 막히지 않도록 한다.
- 완료 조건:
  - 운전 중 제한 대상 요청과 move_vel(0)을 변경 없이 거부하고 다축 사전 검사·Feedback 지연 경계를 검증한다.
  - Jog 모드 전환은 정지 조건을 따르고 이미 Jog 모드의 방향/속도 갱신은 허용한다.
  - Jog를 축별 비동기 상태로 진행하여 두 축 정지 중에도 PDO/TCP/Heartbeat/Feedback과 제어권을 유지한다.
  - 빠른 해제로 미실행 Start를 취소하고, Stop/복원 중 Start를 보관하지 않으며 완료 후 재누름만 접수한다.
  - 종료 사유·지연 기록 및 정상/timeout/중복/재입력/Fault/취소·복구 검증이 완료된다.
  - 기존 Stop·Disable·실제 연결 단절 대응과 CSP 범위를 보존하고 API 문서 및 실장비 확인 결과를 기록한다.
- 상세: [TD-046 기술 명세](tasks/td/TD-046-motion-command-standstill-admission.md)

### TD-047 최초 기동·재연결의 축 준비 전이 및 명시적 Enable/Fault Reset

- 상태: `complete`
- 우선순위: 높음
- 완료: 2026-12-01. 자동 검증 144개 통과 및 DT-Demo 배포 후 사용자의 Soft ESC 정상 동작 확인을 근거로 종료.
- 요약: 최초 기동·재연결은 정상 축을 Switched On까지만 준비하며 Enable과 Drive Fault Reset은 사용자 명령으로만 수행한다.
- 완료 조건:
  - 최초 기동·두 reconnect 경로와 공유 Restart 경로에서 자동 Enable/Fault Reset이 없다.
  - Fault 축을 유지하면서 정상 축만 준비하고 Bus 복구와 축 복구를 구분한다.
  - 이전 Controlword 재전송, 준비 timeout·중간 Fault 및 명시적 사용자 복구/Enable을 검증한다.
  - 관련 테스트와 문서를 갱신하고 수동 검증 범위와 미실시 항목을 기록한다.
- 상세: [TD-047 기술 명세](tasks/td/TD-047-axis-startup-recovery-preparation.md)

### TD-048 CPX PDO 끝 패딩 검증의 Rx/Tx 비대칭 해소

- 진행: 회귀 검증 및 운영 기동/입력 확인 완료. 패딩 포함/미포함 station에서 DI 8개 해석 확인.
- 상태: `complete`
- 우선순위: 높음
- 요약: CPX module mapping 끝의 선택적 8비트 패딩을 Rx/Tx 모두 검증하고 실제 전송 크기와 모듈 입력을 구분한다.
- 완료 조건:
  - 기존 RxPDO 0x71010008 및 TxPDO 0x61010008을 마지막에 한 번만 선택적으로 허용한다.
  - 패딩 포함 실제 버퍼 크기와 DI 8개 해석, 패딩 없는 구성 및 기존 fixed mapping을 검증한다.
  - 잘못된 주소·순서·길이·중복·진단 추가를 거부하고 관련 CPX 회귀가 통과한다.
  - DT Demo Soft ESC에서 mapping mismatch 해소와 입력 동작 확인을 기록한다.
- 상세: [TD-048 기술 명세](tasks/td/TD-048-cpx-pdo-tail-padding-validation.md)

### TD-049 Stop 이후 Homing 시작 시 Halt 해제 누락

- 진행: 회귀 검증·운영 적용 확인 완료. 가상축 3/4/5의 Homing complete 및 PP 복원 로그 확인.
- 상태: `complete`
- 우선순위: 높음
- 요약: Stop의 Halt를 해제하지 않고 Homing Start를 보내는 공통 축 제어 결함을 수정한다.
- 완료 조건:
  - Homing 진입 시 Start를 정리하고 Halt=0/Start=0 주기 후 새 Start 상승 에지를 전송한다.
  - 비대상 축·다른 비트·Disabled 상태 및 기존 완료/Stop/Fault 동작을 보존한다.
  - CMMT-AS/ST 공통 경로와 Stop→Home 회귀 검증 및 도입 이력 기록을 완료한다.
- 상세: [TD-049 기술 명세](tasks/td/TD-049-homing-halt-clear.md)

### TD-050 CMMT 파라미터 저장 완료 대기 및 메서드 초기화 누락

- 상태: `complete`
- 우선순위: 높음
- 진행: 공통 비동기 저장·Mock 상태 정합화 및 관련 회귀 134개 통과. 사용자 파라미터 저장 수동 시험 완료 확인(2026-12-07).
- 관련 작업: DEC-039, RF-017
- 요약: 저장 중 메서드 초기화와 이전 완료 상태의 재호출로 API가 실패하는 CMMT 저장 절차를 수정한다.
- 완료 조건:
  - 준비 확인·저장 시작·비동기 완료 대기·결과 확인·초기화 및 준비 복귀 순서를 검증한다.
  - 느린/연속 저장, 오류·timeout·통신 실패·중복 요청에서 실패 단계와 저장 결과를 보존한다.
  - 대기 중 PDO/Feedback/Heartbeat와 Mock 영구 저장 회귀가 유지된다.
  - 실축 EC의 두 Abort 해소 및 실제 수행한 비교 시험 범위를 기록한다.
- 상세: [TD-050 기술 명세](tasks/td/TD-050-cmmt-parameter-save-lifecycle.md)

### TD-051 Homing 모드 확인 누락 및 중복 요청의 복귀 모드 덮어쓰기

- 상태: `complete`
- 우선순위: 높음
- 진행: 구현·서버 회귀 149개 통과. 사용자 서버 재시작 후 수동 테스트 완료 확인으로 종료(2026-12-07).
- 요약: 실제 Homing 모드 확인 후 Start를 보내고 중복 요청으로 최초 복귀 모드가 바뀌지 않도록 한다.
- 완료 조건:
  - 모드 확인 후 단일 요청으로 시작하고 전환 timeout/실패 시 Start를 보내지 않는다.
  - 준비/실행 중 중복 요청, Stop/Fault/연결 종료가 기존 작업·다른 축에 잘못된 지령을 남기지 않는다.
  - 관련 자동 회귀와 수정본 실축의 시작·완료·원래 모드 복귀 확인을 기록한다.
- 상세: [TD-051 기술 명세](tasks/td/TD-051-homing-mode-confirmation.md)

### TD-052 Servo Off 시 운전 지령 정리 및 재인가 후 이전 동작 방지

- 상태: `complete`
- 우선순위: 높음
- 진행: Python 회귀 147건, 격리 Soft ESC, DT-Demo 실제·가상 Y축 PV Servo Off/On 인수 완료.
- 요약: Disable 및 제어권 안전 종료의 축 제어를 공통화하여 Servo On 시 이전 운전 지령이 다시 적용되지 않도록 한다.
- 완료 조건:
  - 단축/다축 Disable에서 PV `0x60FF`와 서버 속도 지령을 0으로 정리하고 공통 비활성화 경로를 사용한다.
  - 격리 Soft ESC의 PV Stop 없이 Servo Off/On 시험에서 새 지령 없이 축이 움직이지 않는다.
  - Jog·Homing·PP·CSP에서 이전 지령이 재개되지 않는다. Homing의 PV 복귀 전 지령 정리와 부분 실패를 검증한다.
- 상세: [TD-052 기술 명세](tasks/td/TD-052-servo-off-motion-command-clear.md)

### TD-053 PP 핸드셰이크 비동기 전환 및 축별 ACK 진단

- 상태: `in_progress`
- 우선순위: 높음
- 진행: 혼합 실장비 PP ACK·TCP 유지와 PV 재지령 거부 확인. TD-055 수정본에서 Stop 없이 저속 PP 재접수 및 모드 전환을 확인했다. Pendant용 연속 PV 갱신 계약을 개정했다.
- 관련 작업: [TD-046 접수 제한 및 Jog 상태 전이](tasks/td/TD-046-motion-command-standstill-admission.md), TD-051, TD-052
- 요약: PP ACK 대기를 정상 PDO 주기로 옮기고, TD-046의 정지 접수 제한과 PV·모드 변경의 고정 대기 정리를 연계한다.
- 완료 조건:
  - PP 정상·지연·누락 ACK 및 취소의 축별 근거가 남고 요청별 최종 응답을 한 번 반환한다.
  - ACK 대기 중 Stop과 두 TCP 연결의 Heartbeat·조회·제어권을 검증한다.
  - PP·PV 진입·Homing·모드 변경 접수 제한과 PV 연속 갱신, 실제·가상 혼합 Sync 시험을 기록한다.
- 상세: [TD-053 기술 명세](tasks/td/TD-053-pp-setpoint-handshake.md)

### TD-054 Jog 단계 시간 측정 로그 제거

- 상태: `complete`
- 우선순위: 낮음
- 관련 작업: TD-046
- 요약: Jog 전이 시간 측정용 `Jog phase timing` 로그를 제거한다.
- 완료 조건:
  - 일반 Jog와 두 축 Sync Jog Stop에서 해당 로그가 출력되지 않는다.
  - 기존 Jog 상태 전이, 요청 응답, 타임아웃·실패 진단을 검증한다.
- 상세: [TD-054 기술 명세](tasks/td/TD-054-jog-phase-timing-log-cleanup.md)

### TD-055 축 공통 정지 판정 및 모드별 후속 명령 접수

- 상태: `complete`
- 우선순위: 높음
- 관련 작업: TD-046, TD-053
- 요약: 실제 속도·위치에 기반한 공통 정지 증거와 모드별 지령 상태를 조합해 저속 이동과 후속 지령 접수를 구분한다.
- 진행: 격리 Python 회귀 688건 통과(6건 스킵). 수정본 실축·Soft ESC 혼합 시험에서 저속 PP 재접수, PV Stop·모드 전환 및 Jog 복원 확인.
- 완료 조건:
  - 유효 PDO와 실제 송신 경계를 검증하고 순간 속도 0·드리프트로 인한 오판을 방지한다.
  - PP/PV·Jog·Homing·CSP 접수와 기존 취소·복구 경계가 회귀를 통과한다.
  - 실제·가상 혼합 환경에서 저속 PP 재접수, 모드 변경 및 Jog 복원을 검증한다.
- 상세: [TD-055 기술 명세](tasks/td/TD-055-axis-standstill-motion-state.md)

### TD-056 운전 중 PDO 메인 루프의 동기 대기·통신 정리

- 상태: `complete`
- 우선순위: 높음
- 진행: 2026-12-16 Windows Mock 및 Linux 실장비 전이·통신 검증 완료. 실축 Z Warning 단독 Reset 중 TCP 두 연결과 제어권 유지 확인.
- 관련 작업: DEC-028, DEC-050, DEC-056, DEC-057, TD-025, TD-037, TD-038, TD-046, TD-047, TD-051, TD-053, TD-055, TD-058
- 요약: Fault Reset을 포함해 운전 중 PDO 메인 루프의 불필요한 동기 대기와 통신을 정리한다.
- 완료 조건:
  - Fault Reset·Homing·Enable·Disable의 상태 전이를 정상 PDO 주기로 진행한다.
  - Enable·Disable은 새 Statusword에서 전이를 확인하고 다축 미확인은 부분 실패로 처리한다.
    Disable의 Servo Off 확인과 공통 정지 판정을 분리한다.
  - Axis Restart는 전축 Servo Off·정지 확인 시 접수하며 미충족 시 즉시 거부하고 별도 안정화 대기를 제거한다.
  - Fault Reset 펄스·축 준비, 지속 Fault와 준비 timeout의 응답 차이, 축별 내부 ACK를 검증한다.
  - 새 Mode Display 확인이 늦어도 Homing 한 번으로 시작·이전 모드 복원이 완료되는지 검증한다.
  - 같은 축에서 제어권 상실 → Disable → Stop 순으로 정지 출력을 적용하고 취소된 전이의 재개를 막는다.
  - AP/ISDU Busy 대기를 정상 PDO 주기 사이에 진행하고 같은 접근 객체의 요청을 직렬화한다.
  - `axis/mode`와 기동·재연결의 모드 지령은 PDO로 보내고 새 TxPDO Mode Display를 확인한다.
  - 축 설정 쓰기·Readback을 주기별로 나눠 TD-025의 캐시 갱신·부분 실패 계약을 유지한다.
  - 정상 운전 중 Bus 전체 SDO 실행을 PDO 주기당 1건으로 제한하고 코드 한 곳에서 관리한다.
  - 정상 운전 중 중복 `read_state()` 호출을 줄인다.
  - 운전 중 개별 SDO의 지연을 측정한다. SDO 자체의 비동기 전송은 TD-058에서 다룬다.
  - Windows 내장 Mock에서 기능을 먼저 확인하고 CPX·PySOEM·실장비의 통신 동작을 후속 시험으로 검증한다.
- 상세: [TD-056 기술 명세](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-057 명시적 PV 모드 전환과 속도 지령 분리

- 상태: `complete`
- 우선순위: 높음
- 진행: 격리 기능 회귀 147건 통과. API 문서 검사 오류 0건.
- 관련 작업: DEC-059, TD-034, TD-046, TD-053, TD-055
- 요약: 축 모드는 명시적으로 선택하며 속도 지령은 대상 전체의 확인된 PV 모드에서만 접수한다.
- 완료 조건:
  - 비PV 또는 PV 미확인 축이 포함되면 지령 전체를 거부한다.
  - 확인된 PV에서 기존 연속 속도 갱신·송신 확인·정지 보호와 명시적 모드 변경 로그를 검증한다.
  - Axis Control Panel, API 문서·스키마 및 자동 시험을 새 계약과 맞춘다.
- 상세: [TD-057 기술 명세](tasks/td/TD-057-explicit-pv-mode-selection.md)

### TD-058 EtherCAT SDO 자체 비동기화

- 상태: `in_progress`
- 우선순위: 높음
- 관련 작업: TD-056
- 요약: 같은 EtherCAT Master가 운전 중 SDO 송신과 메일박스 응답 확인을 여러 주기로 나눠 PDO와 TCP 처리를 유지한다.
- 진행: 내장 Mock, 양 플랫폼 wheel 및 Linux 격리 검증 완료. Linux 혼합 구성에서 PRE-OP 읽기 66건 일치, OP 단일 SDO 5개 구간, Soft ESC 응답 지연·누락 6개 구간과 실제 CPX 512바이트 분할 SDO 3개 구간 각 10,000주기 통과. Windows 실통신 및 Linux AP·IO-Link 복합 요청 검증이 남았다.
- 완료 조건:
  - 같은 Master에서 PDO를 우선 처리하고 Bus당 SDO 동시 진행 1건, PDO 주기당 메일박스 송신 최대 1프레임을 검증한다.
  - 다음 PDO 송신까지 남은 시간이 주기의 10%와 `spin_wait_time` 중 큰 값 이하이면 SDO 통신을 이월하고 기한 만료·취소 처리를 유지한다.
  - 1·2·4바이트 OD부터 검증하고, 기존 API의 분할 읽기·쓰기와 SDO Abort·타임아웃·취소를 검증한다.
  - 큐 대기 1초, 단일 SDO 500 ms, 분할 SDO 전체 1초, AP·IO-Link Busy 1초를 구분해 검증한다.
  - 읽기 재시도는 최초 기한 내로 제한하고, 전달 여부가 불확실한 쓰기의 중복 전송과 늦은 응답의 오인 처리를 방지한다.
  - Windows PySOEM의 송수신 기능을 확인하고, Linux에서 시나리오별 최소 10,000 PDO 주기를 측정해 주기 오차·WKC·연결 유지 기준을 검증한다.
- 상세: [TD-058 기술 명세](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-059 축별 motion_idle 상태 제공

- 상태: `complete`
- 우선순위: 보통
- 진행: 2026-12-17 Windows 단위·Mock TCP 회귀 330건 통과. 세 응답의 축별 값과 순서 및 기존 명령 접수 규칙을 확인했다.
- 관련 작업: DEC-009, DEC-033, DEC-042, TD-055, TD-057
- 요약: 클라이언트가 서버의 정지·운전 상태 판정을 확인할 수 있도록 `motion_idle`을 제공한다.
- 완료 조건:
  - `system/feedback`과 `system/axes/status`에는 축별 boolean 배열, `system/axis/status`에는 단일 boolean을 제공한다.
  - 정지 확인·운전 예약·PDO 무효 및 복구 상황에서 세 응답과 내부 판정의 일치 여부를 검증한다.
  - 기존 명령 접수 규칙을 유지하고 API Schema와 문서를 갱신한다.
- 상세: [TD-059 기술 명세](tasks/td/TD-059-axis-motion-idle.md)

### TD-060 PP 이동 접수 시 축별 Software Position Limit 사전 검증

- 상태: `complete`
- 우선순위: 높음
- 진행: 2026-12-18 Windows 내장 Mock에서 축별 경계값·설정 변경과 다축 부분 실행 방지를 검증했다.
- 관련 작업: DEC-039, TD-025, TD-053
- 요약: PP 목표 위치가 축별 `0x607D:01/02` 범위를 벗어나면 핸드셰이크 전에 요청 전체를 거부한다.
- 완료 조건:
  - 단축·다축의 절대·상대 이동에서 각 PP 축의 최종 목표를 유효한 캐시 값과 비교한다. 이동마다 SDO를 읽지 않는다.
  - 한 축이라도 범위를 벗어나면 어떤 대상 축에도 새 지령을 적용하지 않고 `LIMIT_VIOLATION`을 반환한다.
  - 설정 변경 후 상태 조회와 접수 판정의 일치, 경계값, 다축 부분 실행 방지를 검증한다.
- 상세: [TD-060 기술 명세](tasks/td/TD-060-pp-software-position-limit.md)

### TD-061 Homing 종료 및 이전 모드 복원 기준을 드라이브 상태로 판단

- 상태: `complete`
- 우선순위: 높음
- 진행: 2026-12-21 Windows Mock, Linux FMU v2 16건, 운영 Soft ESC 가상축 3대 및 실축 3대 검증 통과.
  실축 PDO에서 정상 종료 후 B4 해제와 PP 복귀 순서를 확인했다. Z축 I²t Warning은 상세 문서에 기록했다.
- M3 외부 모델 연동은 Soft ESC 프로젝트에서 검증한다.
- 관련 작업: DEC-042, TD-049, TD-051, TD-056
- 요약: Homing 중 B4를 유지하고 B13=0, B12=1, B10=1 확인 후 B4 해제 송신과 이전 모드 복원을 순서대로 진행한다.
  B15는 원점 참조 유효성에만 사용한다.
- 완료 조건:
  - 중간 B15 OFF 누락과 Start 처리 지연을 각각 검증해 무기한 대기와 조기 복원을 방지한다.
  - 실축·가상축에서 Homing 상태 조합과 오류·취소 처리를 확인하고 기존 API 및 비동기 시작 절차를 유지한다.
- 상세: [TD-061 기술 명세](tasks/td/TD-061-homing-statusword-mode-restore.md)

### TD-062 PP 운전 시작 전 프로파일 유효성 검사

- 상태: `complete`
- 우선순위: 높음
- 관련 작업: TD-025, TD-053, TD-060
- 요약: 절대·상대 이동에서 PP 대상 축의 속도·가속도·감속도를 드라이브 단위로 검사한다.
  한 축이라도 0이거나 미확인 상태이면 B4 전송 전에 요청 전체를 거부하고 축과 원인을 반환한다.
- 검증: 2026-12-22 Windows 내장 Mock 및 TCP에서 다축 거부, 정상 지령 및 기존 정지 정책을 확인했다.
- 상세: [TD-062 기술 명세](tasks/td/TD-062-pp-profile-validation.md)

### TD-063 EtherCAT 단절 시 제어권 반납 대기 해소

- 상태: `complete`
- 우선순위: 높음
- 관련 작업: TD-038, DEC-050, RF-005
- 요약: 버스 단절 전후의 반납 요청이 정지 피드백을 무기한 기다려 재시작·재연결이 막히는 문제를 해결한다.
  제어권 반납 성공과 축 정지 미확인을 구분한다.
- 검증: 2026-12-22 Windows 내장 Mock TCP로 반납 전·대기 중 단절과 제어권 재획득 후 재연결·재시작을 확인했다.
- 상세: [TD-063 기술 명세](tasks/td/TD-063-bus-disconnected-authority-release.md)
