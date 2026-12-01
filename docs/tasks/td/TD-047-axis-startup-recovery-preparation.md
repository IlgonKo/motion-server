# TD-047 최초 기동·재연결의 축 준비 전이 및 명시적 Enable/Fault Reset

## 현재 상태

- 등록일: 2026-12-01
- 상태: `complete`
- 완료일: 2026-12-01
- 우선순위: 높음
- 작업 저장소: DT-Demo `/home/festo/Documents/motion-server`
- 구현·자동 검증·운영 배포 및 사용자 Soft ESC 정상 동작 확인을 근거로 완료 처리했다.
- 관련: DEC-028, DEC-029, DEC-058, RF-005, TD-042.

## 등록 당시 문제와 구현

- `motion_server/app/startup.py::initialize_drive`는 Fault가 감지되면 전체 축에
  `0x0080` Fault Reset을 전송한 뒤 `0x0006 → 0x0007 → 0x000F`를 전송한다.
  최초 기동에서 사용자 요청 없이 Fault Reset과 Enable까지 수행된다.
- `motion_server/app/recovery.py::_restore_process_image`는 설정 복원, OP 진입,
  연속 WKC 확인과 위치 동기화를 수행하지만 축의 준비 전이는 수행하지 않는다.
- 초기화 실패 상태에서 `system/bus/reconnect`는 `initialize_runtime_session`을 다시
  호출하여 최초 기동 경로를 사용한다. 따라서 일반 reconnect와 동작이 다르다.
- `system/server/restart`의 전체 재초기화도 최초 기동 절차의 영향을 받는다.
- 사용자 Enable handler는 `0x000F`를 전송하므로, 재생성 후 Switch On Disabled인
  장치가 준비 전이를 거치지 않았다면 Enable 요청만으로 운전 상태에 도달하지 못할 수 있다.

Soft ESC 측에서 공유된 재생성 정책은 `0x0040` 시작 및 명령 기반 전이이다.
이 TD는 Motion Server 측의 준비 절차를 정리하며 Soft ESC/FMU의 구현을 변경하지 않는다.
OP/WKC 정상 확인은 축의 준비 상태 또는 Servo On 확인과 구분한다.

## 확정한 공개 계약

- 최초 기동과 Bus 재연결은 정상 축에 준비 전이까지만 자동 수행한다.
  - Controlword `0x0006` → Statusword 상태 `0x0021` (Ready to Switch On).
  - Controlword `0x0007` → Statusword 상태 `0x0023` (Switched On).
- 마지막 Enable은 명시적 사용자 Enable 명령으로만 수행한다.
  - Controlword `0x000F` → Statusword 상태 `0x0027` (Operation Enabled).
- Drive Fault Reset은 명시적 사용자 Fault Reset 명령으로만 수행한다.
  최초 기동·재연결이 Fault Reset bit를 자동 출력하지 않는다.
- Fault가 남은 축은 자동 준비 대상에서 제외하고 기존 진단/상태로 사용자에게 전달한다.
  정상 축의 준비를 함께 차단하거나 정상 축까지 Fault Reset하지 않는다.
- Bus 복구와 축 Fault 복구는 별개다. 축 Fault가 남았다는 이유만으로 정상 OP/WKC의
  Bus를 연결 실패로 판정하지 않는다. reconnect Success는 모든 축 Enable을 의미하지 않는다.
- 자동 Enable, 이전 motion 재개 및 사용자 명령 자동 재전송은 하지 않는다.
- Statusword는 추가 상태 bit를 포함할 수 있으므로 전체 값 일치가 아닌 기존 CiA402
  상태 mask 기준으로 준비 상태를 판정한다.

## 수정 범위와 책임 경계

- 최초 기동, 초기화 실패 후 reconnect, 운전 중 reconnect의 준비 절차를 공통화한다.
- 같은 전체 초기화/복구 경로를 사용하는 Server Restart와 Axis Restart에서도
  자동 Enable/Fault Reset이 재유입되지 않도록 확인한다.
- OP 진입 및 최초 PDO 교환 전에 이전 Controlword의 Enable, Fault Reset,
  motion trigger가 재전송되지 않도록 출력 초기화 순서를 점검한다.
- 정상 축만 준비하고, 준비 도중 Fault가 발생하면 해당 축의 준비 진행을 중단한다.
- 준비 timeout과 transport 실패를 구분한다. 준비되지 않은 축의 상태/로그를 남기고,
  통신 예외는 기존 initialization/recovery 실패 경로로 처리한다.
- 사용자 Fault Reset 후 준비 상태 복귀와 사용자 Enable 경로는 기존 API를 사용한다.
  새로운 API, backend capability, 설정 switch 또는 공통 Schema 필드는 추가하지 않는다.
- 기존 Bus/Server Diagnostic acknowledge 정책을 Drive Fault Reset과 혼동하지 않는다.
  이 TD만으로 reconnect의 Bus Diagnostic 처리 계약을 변경하지 않는다.

## 구현 순서

1. 공통 축 준비 절차와 OP 이전 출력 초기화 경계를 정리한다.
2. 최초 기동의 자동 Fault Reset/Enable을 제거하고 공통 준비 절차를 연결한다.
3. 일반 reconnect 및 공유 복구 경로에 같은 준비 절차를 연결한다.
4. 기동·복구·사용자 Fault Reset/Enable 회귀 시험과 사용자 안내를 갱신한다.

## 구현 시 확인할 사항

- 준비 대기는 무한 대기하지 않으며 기존 recovery timeout의 남은 시간을 준수한다.
  준비 timeout이 Bus 장애로 오분류되지 않도록 timeout 경계를 검증한다.
- 단일 축 실패가 정상 축 준비를 막지 않도록 축별 상태를 확인한다.
- 추가 상태 bit, 준비 중 Fault, 준비 불가 축, 축이 없는 IO 전용 구성을 검증한다.
- 기존 테스트/예제가 기동 직후 자동 Enable을 가정한다면 사용자 Enable을 명시하도록 수정한다.

## 제외 범위

- Soft ESC/FMU 상태 머신 수정, 자동 Fault Reset 또는 자동 Enable 옵션.
- 다축 연계 정지·Trajectory Controller 변경, 새 시퀀스 완료 판정 기능.
- 별도 지시 없는 Node-RED 시험, 실행 중 서버 재시작 및 실장비/Soft ESC 조작.

## 완료 조건

- 최초 기동·초기화 실패 후 reconnect·일반 reconnect에서 정상 축이 준비 상태까지
  전이하며 자동 `0x000F` 및 Fault Reset bit 전송이 없다.
- Server Restart/Axis Restart의 공유 경로에서도 자동 Enable/Fault Reset이 없다.
- Fault 축은 그대로 유지되고 정상 축은 준비 가능하다. OP/WKC 정상인 Bus는 유지된다.
- 준비 중 Fault 및 timeout이 무한 대기·자동 복구·Bus 실패 오분류를 일으키지 않는다.
- 사용자 Fault Reset 후 준비 상태, 별도 Enable 후 Operation Enabled를 확인한다.
- 이전 Controlword의 Enable/Fault Reset/motion trigger가 초기 PDO에 재전송되지 않는다.
- 관련 자동 시험이 통과하고 수동 검증 범위·미실시 항목이 기록된다.

## 수동 검증 기준

- Soft ESC 재생성 후 기동: 정상 축 `0x0040 → 0x0021 → 0x0023`, Enable 전 `0x0027` 미진입.
- 사용자 Enable 후 `0x0027` 진입을 확인한다.
- Bus 단절/재연결 후 OP/WKC 정상 여부와 각 축 상태를 별도로 확인한다.
- Fault가 남으면 사용자 Fault Reset으로 해제·준비하고 별도 Enable으로 운전을 허가한다.
- 초기화 실패 후 reconnect와 Server Restart도 동일한 기준으로 확인한다.
- Soft ESC 검증은 사용자가 별도로 수행하여 정상 동작을 확인했다. 아래 자동 검증과 사용자 확인은 구분해 기록한다.

## 2026-12-01 구현 및 자동 검증

- 공통 내부 함수 `app/axis_preparation.py`로 정상 축을 각자 `0x0006 → 0x0007` 준비한다.
  한 축이 준비되지 않아도 다른 축의 전이는 진행된다. 상태 판정은 `0x006F` mask를 사용한다.
- OP 진입 전 모든 축 Controlword를 0으로 초기화하여 이전 Enable/Reset/trigger를 재전송하지 않는다.
- 최초 기동의 자동 Fault Reset과 Enable을 제거했다. 일반 Bus reconnect/Axis Restart,
  전체 Server Restart 및 초기화 실패 후 reconnect에 동일한 준비 계약을 적용했다.
- 준비는 전체 축에 대해 최대 2초이며 recovery에서는 남은 deadline으로 제한한다.
  Fault 또는 준비 timeout은 해당 축만 제외하고 경고/기존 feedback으로 확인한다.
  WKC 불일치 또는 통신 예외는 기존 실패 경로로 전달한다.
- 초기화 실패 후 reconnect도 준비 이전까지의 초기화 deadline과 축 준비 deadline을 구분한다.
  준비 대기 종료를 전체 초기화/Bus 실패로 오분류하지 않는다.
- 시험 중 발견한 Motion Server Mock 전용 `device/cia402/state_machine.py`의
  Controlword 0에 의한 Fault 해제를 수정했다. 이제 Fault Reset bit 없는 0/6/7/15로
  Fault를 해제하지 않는다. 외부 Soft ESC/FMU 코드는 수정하지 않았다.
- 새로운 공개 API, configuration switch, backend capability는 추가하지 않았다.

자동 검증 환경: DT-Demo의 기존 `motion-server:dev` 이미지로 생성한 별도 일회성 컨테이너.
`--network none --cap-drop ALL`, 저장소 read-only mount로 운영 컨테이너 및 실제 EtherCAT과 분리했다.
호스트 Python에는 `referencing`이 없어 최초 시험 수집이 실패했으며, Docker 환경에서 검증을 완료했다.

- 관련 18개 테스트 모듈 **143개 통과**: 준비 전이, Fault 혼합/중간 발생, timeout, 추가 status bit,
  Controlword 초기화, 사용자 Reset 후 별도 Enable, 기존 진단·복구·예외 계약·parameter cache 등.
- 별도 TCP 통합 테스트 **1개 통과**: 격리 Mock 서버에서 최초 기동, 명시적 Enable,
  운전 중 Bus 단절 후 reconnect, 초기화 실패 후 reconnect 및 반복 Server Restart를 검증했다.
  준비 상태 `0x0023`, 사용자 Enable 후 `0x0027`, 같은 프로세스 유지 및 자원 정리를 확인했다.
- 초기화 실패 후 동기 reconnect 중 Heartbeat 단절은 DEC-056대로 허용하고 재접속 후
  상태를 조회했다. 성공을 추정하거나 reconnect 요청을 자동 재전송하지 않았다.
- 신규 준비 테스트의 0축 사례는 내부 helper가 no-op임을 확인한 것으로,
  서버의 IO 전용 구성 지원을 새로 추가했다는 의미는 아니다.
- Node-RED 시험, Soft ESC/실장비 조작, 운영 서버 재기동, 배포 패키지 재생성은 수행하지 않았다.

구현 당시에는 Soft ESC 수동 확인이 남아 있었으며, 아래 사용자 확인으로 종료했다.

## 2026-12-01 DT-Demo 운영 배포 확인

- 코드 commit: `c1fe2d5` (GitHub main 푸쉬 완료). 원격의 기존 소개 PPT 업로드도 유지했다.
- 소스 배포파일: `/home/festo/Documents/motion-server/dist/motion-server-c1fe2d5.tar.gz`.
- Docker 이미지: `motion-server:td047-c1fe2d5` 및 `motion-server:dev`.
- 이미지 ID: `sha256:37b308a813f3a18a6219f612f504f7cf07e867c149b44b9e409c1688906f3c25`.
- 기존 Compose 설계대로 실행 의존성 이미지와 `/workspace`에 bind mount된 해당 소스 commit을 함께 사용한다.
- 새 Ubuntu 기반 이미지에서도 관련 자동 시험 **144개 통과** 후 운영 컨테이너를 재생성했다.
- 사용자 요청으로 2026-12-01 13:37 KST 운영 서버를 시작했다. 기존 `.env`, device 설정 및
  `.runtime/compose.env`는 변경하지 않았고 파일 SHA-256도 재시작 전후 동일하다.
- 운영 API 읽기 결과: `initialized=true`, `runtime_state=normal`, device 4개/axis 3개,
  WKC `12/12`, 3축 모두 Statusword `0x0023`, PP mode display `1`.
- 자동 준비 상태까지 도달했고 Enable되지 않았음을 확인했다. Enable/Fault Reset/이동/I/O 출력
  명령은 보내지 않았다. 축별 Fault Reset·Enable 및 재연결 수동 검증은 사용자 담당으로 남겼다.
- 배포 직후에는 기동 확인만으로 TD를 종료하지 않았으며 아래 사용자 확인 후 완료 처리했다.

## 2026-12-01 사용자 확인 및 완료

- 사용자가 배포된 버전의 Soft ESC 정상 동작을 확인하고 TD-047 완료 처리를 요청했다.
- 자동 시험 144개 통과, 운영 기동 시 WKC 12/12·3축 Switched On 확인,
  후속 사용자 Soft ESC 정상 동작 확인을 근거로 TD-047을 `complete`로 변경했다.
- 사용자 확인은 수동 검증 결과로 기록한다. 별도의 상세 계측 로그나 각 시나리오별 결과를
  새로 수집한 것으로 기록하지 않으며 기존 자동 시험 및 직접 읽기 결과와 구분한다.
- 이번 완료 처리에서는 문서만 수정했다. 서버 재시작·장치 조작·추가 테스트·패키지 재빌드는 하지 않았다.
