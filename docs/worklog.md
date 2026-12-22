# Work Log

이 문서는 현재 Git 이력과 대화 맥락에서 파악 가능한 범위의 작업 기록이다.
날짜는 기본적으로 Git commit 날짜를 기준으로 정리했고, 아직 commit되지 않은 작업은 현재 작업일 기준으로 별도 기록한다.
미완료 기능과 기술 부채는 [Remaining Tasks](remaining_tasks.md)에서 별도로 관리한다.

## 2026-12-22

### TD-063 EtherCAT 단절 시 제어권 반납 대기 해소

- [TD-063](tasks/td/TD-063-bus-disconnected-authority-release.md)에 HMI1에서 재시작이 거부된 경위와
  제어권 반납이 끝나지 않은 원인을 기록했다.
- 버스가 이미 단절됐거나 반납 대기 중 단절되면 새 PDO를 기다리지 않고 서버 내부 지령을 정리한다.
  `release_mode=bus_disconnected`로 제어권 반납과 실제 정지 미확인을 전달한다.
- Windows 내장 Mock TCP에서 두 경우 모두 제어권을 다시 획득한 뒤 각각 재연결과 재시작에 성공했다.
  Python 회귀 시험 856건 통과, Bash 전용 1건 제외. API 문서 검사 및 `git diff --check` 통과.

### TD-062 PP 운전 시작 전 프로파일 유효성 검사

- [TD-062](tasks/td/TD-062-pp-profile-validation.md)에 F-KR CMMT FMU의 속도 0 지령 문제와
  단축·다축 PP 절대/상대 이동 접수 규칙을 기록했다.
- 요청 접수 시점과 B4 설정 직전에 속도·가속도·감속도를 검사한다. 거부 응답에 축·OD와 사유를 담는다.
  직접 가감속 OD 접근과 전용 설정이 같은 캐시를 사용하며 구형 CMMT의 Jerk 부재를 구분한다.
- Windows 내장 Mock 및 TCP를 포함한 전체 회귀 854건 통과, Bash 전용 1건 제외.
  API 문서 검사에서 명령 57개와 JSON 예제 61개를 확인했다.

## 2026-12-21

### TD-061 Homing 종료 및 이전 모드 복원 구현·검증 완료

- Soft ESC M3 비동기 통신과 시간 가속 환경에서 재Homing 중 B15 OFF를 놓칠 가능성을
  [TD-061](tasks/td/TD-061-homing-statusword-mode-restore.md)에 기록했다.
- IEC 61800-7-201 §11.4, CMMT 표 475·476과 사용자 실축 관찰을 대조했다. 정상 종료 조합
  (B13=0, B12=1, B10=1)까지 B4를 유지하고 해제 송신 확인 후 이전 모드로 복원하기로 했다.
- 서버에서 B15 전이 이력을 제거하고 기존 50 ms 관찰 유예와 비동기 복원 절차를 유지했다.
  내장 가상축에서 Homing B12·B13을 PP ACK 및 Drive Fault와 구분했다.
- Windows 내장 Mock TCP에서 PP로 2 mm 이동 후 한 주기 만에 끝나는 재Homing으로
  0 mm 설정과 PP 복귀를 확인했다.
- Windows 전체 회귀 844건 통과, Bash 전용 1건 제외. API 문서 검사에서 오류 0건.
- 로컬 Linux 컨테이너에서 직선축·회전축 FMU v2를 Mock PDO 경로에 연결해 16건을 검증했다.
  PDO 2 ms와 10 ms에서 최초 Homing, B15 OFF를 놓친 가속 재Homing, Start 전달 120 ms 지연,
  진행 중 Stop을 모두 통과했다.
- DT-Demo 운영 서버 `9ac5fe2`에서 Soft ESC 로컬 FMU v2 가상축 3·4·5를 각각 시험했다.
  기존 참조 상태와 미참조 상태의 Home, PP 2 mm 이동 후 0 mm 재설정과 PP 복귀, 진행 중 Stop을 확인했다.
  정상 종료 9건, Stop 3건으로 시험을 마치고 전축 Servo Off와 제어권 반납을 확인했다.
- DT Demo의 기존 실축 0·1·2 Home 완료 로그를 확인하고, B15=1인 실축을 한 축씩 재Homing했다.
  세 축 모두 정상 종료 조합을 확인한 다음 주기에 B4를 내리고 두 주기 뒤 PP를 요청했다.
  Mode Display 1 복귀와 `complete`, 시험 종료 시 전축 Servo Off, 제어권 반납, WKC 24/24를 확인했다.
- 실축 Z는 시험 전 해제한 정지 시 출력단 I²t Warning이 재발했다. Fault 없이 복원을 마쳤고
  Warning은 유지됐다. 진단 ID 16·17과 장치 분류를 TD-061에 기록했다.
- M3 외부 모델(DTC·UDP·Omniverse) 연동 검증은 Soft ESC 프로젝트에서 담당하기로 합의하고
  Motion Server 범위의 TD-061을 `complete`로 변경했다.

## 2026-12-18

### TD-060 PP 이동 접수 시 축별 Software Position Limit 사전 검증 완료

- DT Demo Sync에서 상한 100 mm를 초과한 110 mm PP 요청이 실축과 가상축에 전달된 사례를
  [TD-060](tasks/td/TD-060-pp-software-position-limit.md)에 기록했다.
- 단축·다축 절대·상대 이동의 최종 목표를 검사하고 한 축이라도 초과하면 전체 요청을 거부한다.
  전체 축의 인덱스를 역순으로 지정해도 각 위치와 축의 대응을 유지한다.
- `0x607D:01/02` 개별 캐시를 설정·상태 조회·PP 접수에 공유한다. 기동 시 읽기 실패는 기존
  ±1,000,000 count 범위를 적용한다. 운전 중 쓰기 결과가 불확실하면 확인 전까지 해당 축의 PP를 막는다.
- 기존 초기화 정리 테스트에 누락된 `StandstillConfig` 기본값을 추가했다. Windows 전체 회귀 835건 통과,
  Bash 전용 1건 제외. API 문서 검사 오류 0건. 내장 Mock에서 검증했으며 운영 서버는 변경하지 않았다.

## 2026-12-17

### TD-059 축별 motion_idle 상태 제공 완료

- `system/feedback`과 `system/axes/status`에 축 순서대로 정렬한 boolean 배열을,
  `system/axis/status`에 단일 boolean을 추가했다. TD-055 접수 판정과 공유하며 Enable·Disable 응답은 유지한다.
- [TD-059](tasks/td/TD-059-axis-motion-idle.md)에 축별 상태와 PDO 유효성 검증 결과를 기록했다.
  Windows 단위·Mock TCP 회귀 330건 통과. 주기 Feedback을 포함한 API 문서 검사 오류 0건.

## 2026-12-16

### TD-059 축별 motion_idle 상태 제공 등록

- [TD-059](tasks/td/TD-059-axis-motion-idle.md)에 주기 Feedback과 단축·다축 상태 조회의
  `motion_idle` 형식과 판정 기준을 기록했다. 구현은 추후 진행한다.

### TD-055 전축 공통 정지 판정 설정

- 정지 관측 구간을 100 ms에서 50 ms로 단축한 뒤 관측 시간과 위치·속도 허용치를 메인 설정으로 옮겼다.
  기본값은 50 ms, 위치 변동 폭 5 count, 실제 속도 절댓값 2 이하다.
- PV는 Target Velocity, CSP는 궤적 생성기의 지령 속도와 사용 중인 Velocity Offset이 0이어야 한다.
  PP·Jog·Homing의 정지 판정에서는 속도 지령을 검사하지 않는다.
- 설정·운전 관련 Windows 회귀 182건 통과. 기존 실축 캡처에서 확인한 판정 한계를
  [TD-055](tasks/td/TD-055-axis-standstill-motion-state.md)에 기록했다.

### TD-058 Linux 실제 CPX 분할 SDO 검증

- 실제 CPX `io0`의 `0x27F0:07`에서 512바이트 분할 읽기 654건과 시험값 쓰기·읽기·원복·재조회
  163회를 검증했다. 원본과 복원값이 일치했다. AP 실행, 저장, 출력 변경 및 축 이동은 없었다.
- 기준·분할 읽기·분할 쓰기와 원복을 각 10,000주기 측정했다. 최대 PDO 간격은 11.113 ms였고
  WKC 불일치, TCP 단절, 제어권 상실은 없었다. 격리 환경에서 중간 응답과 마지막 ACK 지연도 검증했다.
- [TD-058 측정 결과](tasks/td/TD-058-nonblocking-ethercat-sdo.md)에 기한 만료와 후속 읽기 결과를 기록했다.
  Windows 실통신과 Linux AP·IO-Link 복합 요청 검증이 남았다.

### TD-058 Soft ESC SDO 응답 지연·누락 통합 시험

- Linux 혼합 버스에서 기준, 100·300·700 ms 지연, 읽기 응답 누락, 쓰기 ACK 누락을
  각 10,000주기 측정했다. 6개 구간 모두 주기·WKC·연결 유지 기준을 통과했다.
- 700 ms 지연 112건 모두 TIMEOUT 후 늦은 응답을 폐기하고 후속 읽기에 성공했다.
  쓰기 ACK 누락 시 실제 적용 1회, 재전송 0회였다. 영구 누락 후 같은 장치의 후속 SDO는
  보류됐고 다른 장치는 정상 통신했다.
- 두 운영 이미지와 저장소를 복원하고 OP, WKC 24/24, 6축 Servo Off, 진단 정상,
  제어권 반납 및 대상 OD 원복을 확인했다. 가상축 위치는 3대 모두 0 mm였다.
- [시험 결과](tasks/td/TD-058-nonblocking-ethercat-sdo.md)에 세부 측정값을 기록했다.
  Windows 실통신과 Linux 분할 전송·AP·IO-Link 시험이 남아 있다.

### TD-058 Linux 혼합 구성 OP 읽기·쓰기 및 PDO 주기 시험

- 10 ms 주기에서 SDO 없음, 연속 읽기, Soft ESC 쓰기·복원, 실축 쓰기·복원 후 읽기,
  두 클라이언트 동시 읽기를 각각 10,000주기 측정했다. 5개 구간 모두 합격했다.
- SDO 6,016건 성공, 최대 PDO 간격 10.899 ms, P99.9 최대 증가 0.022424 ms였다.
  WKC 불일치, Heartbeat timeout, 재접속, 제어권 상실은 없었다.
- 운영 컨테이너를 원복하고 정지·Servo Off인 실축 3대의 `0x8188`을 해제했다.
  4개 시험 OD 원래 값, 진단 정상 및 제어권 반납을 확인했다.
- [측정 결과와 남은 검증](tasks/td/TD-058-nonblocking-ethercat-sdo.md)을 기록했다.
  이후 Soft ESC 응답 지연·누락 시험을 별도로 진행했다.

### TD-058 Linux 실장비·Soft ESC 읽기 검증

- PRE-OP에서 실제 장치 4대와 Soft ESC 4대의 1·2·4바이트 OD를 읽었다.
  실장비 33건과 Soft ESC 33건 모두 동기 조회 기준값과 일치했다.
- 전후 6축 Servo Off, 속도 0, 위치 변동 없음을 확인했다. 시험 중 SDO 쓰기나 축 제어는 하지 않았다.
  기존 운영 이미지를 다시 기동해 OP 및 프로세스 데이터 유효를 확인했다.
- [시험 결과](tasks/td/TD-058-nonblocking-ethercat-sdo.md)에 PRE-OP 측정 조건을 기록했다.

### TD-058 PySOEM 분리 송수신과 Linux 격리 검증

- SOEM 포트에서 메일박스 프레임 한 건을 송신하고 다음 PDO 수신이 보관한 응답을 확인한다.
  운전 중 단일·분할 전송, 응답 유실과 취소, 늦은 응답 폐기를 검증했다.
- Windows·Linux에서 동일한 소스로 PySOEM `1.1.13+motion.1`을 빌드했다.
  격리한 Linux 가상 NIC에서 7가지 크기의 왕복 전송과 지연·누락 시험을 통과했다.
- Windows Python 회귀 817건 통과, Bash 전용 1건 제외. Windows 시험 패키지의
  PySOEM 확장 모듈 SHA-256 일치 및 3,866개 파일 검사 오류 0건을 확인했다.
- 격리 시험 당시에는 외부에서 실축을 조작 중이어서 운영 서버를 유지했다.

### TD-058 Windows 내장 Mock SDO 전송 및 1차 기능 검증

- 운전 중 SDO를 메일박스 송신 준비, 요청 쓰기, 응답 준비, 응답 읽기로 나눴다.
  가상축 설정과 CMMT 저장 절차도 각 전송의 응답을 확인한 뒤 다음 단계로 진행한다.
  가상 OD는 역할별 정의를 재사용하고 값은 매번 현재 OD에서 읽는다.
- 가상 CMMT-AS 6축과 가상 CPX에서 250 ms 지연·무응답을 주입했다. 제어·조회 클라이언트
  모두 기존 TCP 연결과 Feedback을 유지했고 제어권도 유지됐다. AP·IO-Link 파라미터
  읽기·쓰기, Busy와 통신 시간 초과의 구분, 취소와 늦은 응답 폐기를 확인했다.
- Windows 로컬 회귀 시험 337건 통과. 이 중 TD-058 전용은 전송 단위 시험 17건과 TCP 시험 1건이다.
  12월 11일에 확인한 가상 저장소 비활성 시험의 기대값은 TD-050에 따라 저장 오류 직후
  `0x2005:02=3`, 명령 초기화 후 `0`을 각각 검증하도록 수정했다.
- [TD-058 상세 결과](tasks/td/TD-058-nonblocking-ethercat-sdo.md)에 기능 시험 범위와 측정값을 기록했다.
  이 단계에서 실제 포트 송수신은 검증하지 않았다.

### TD-056 Linux 실장비 및 통신 지연 검증 완료

- 실축 3대와 Soft ESC 3축, CPX 2개 스테이션에서 Fault Reset·Enable·Disable·모드 전환을 확인했다.
- CPX AP 읽기 도중 실제·가상 X축 Stop과 Disable이 다음 PDO에 반영됐다. 정상 운전 중 SDO 138건은
  주기당 최대 1건이었고 `read_state()` 중복 호출 및 시험 구간 내 TCP 단절은 없었다.
- 기존 회귀 170건과 시험용 추가 7건 통과. 운영 컨테이너 복원과 제어권 해제를 확인했다.
- 실축 Z Warning 단독 Reset은 129.26 ms에 성공했다. 축 2의 B7과 서버 Warning은 해제됐고
  TCP 두 연결과 제어권이 유지됐다. 시험 후 제어권을 반환했다.
- 별도 전축 속도 검사에서 축 1의 단일 비영속도 표본이 검출됐다. 해당 표본과 한계 밖 위치,
  원본 재검증 결과를 [TD-056 상세 결과](tasks/td/TD-056-axis-fault-reset-heartbeat.md)에 기록했다.

## 2026-12-11

### TD-058 기능 검증 순서 및 Linux 실측 기준 확정

- 1차 기능 검증은 이 PC의 Windows 내장 Mock과 Motion Server 가상축으로 한정했다.
  Windows PySOEM 및 Linux Soft ESC·실장비 시험은 장비 준비까지 보류한다.
- Linux에서는 SDO가 없는 기준 상태와 각 부하 조건을 최소 10,000 PDO 주기씩 측정하고
  송신 간격·주기 오차·WKC·Heartbeat·TCP 연결과 요청 결과를 비교한다.
- 구현 전 기존 Mock·가상축·SDO 스케줄러·TCP 관련 회귀 시험 50건 중 49건이 통과했다.
  가상 저장소 비활성 시 `0x2005:02`의 기대값 0과 실제값 3이 달랐으며 TD-056 기준 시험에서도
  재현된 항목이다. [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md) 전용 검증은 미실시 상태다.

### TD-058 PDO 송신 여유 시간 확정

- 다음 PDO 송신까지 남은 시간이 `max(cycle_time * 0.10, spin_wait_time)` 이하이면
  SDO 통신을 이월하되 기한 만료와 취소는 계속 처리한다. 비율은 코드 상수로 관리하고
  Linux 실측 결과에 따라 조정한다. [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 큐 대기와 SDO 전송 제한 시간 확정

- 큐 대기 1초, 단일 SDO 500 ms, 분할 SDO 전체 1초를 초기값으로 정하고 AP·IO-Link Busy는
  기존 1초를 유지한다. 코드 상수로 관리하고 복합 요청의 전체 응답 시간도 클라이언트별
  제한 시간과 비교하기로 했다. [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 PDO 주기당 SDO 처리량 확정

- Bus당 SDO는 한 건씩 진행하고, 주기당 메일박스 송신 한도는 코드 상수로 기본 1프레임을
  적용한다. 이전 응답을 처리한 주기에 다음 송신을 허용하되, 응답을 기다리거나 다음 PDO
  송신이 임박한 경우에는 이후 주기로 넘긴다. [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 SDO 재시도와 취소 후 응답 처리 확정

- 읽기 통신 실패 시 최초 기한 안에서 20 ms 간격으로 최초 시도 포함 최대 3회까지 허용한다.
  SDO Abort를 받거나 쓰기 전달 여부가 불확실하면 재전송하지 않는다. 시간 초과·취소 후
  이전 응답을 정리하는 동안 해당 slave의 새 SDO 송신을 보류한다.
  [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 SDO 전송 기한 계산 기준 확정

- Master가 첫 메일박스 확인을 시작할 때 SDO 한 건의 완료 기한을 정한다. 분할 전송은
  마지막 구간까지 같은 기한을 적용하고 큐 대기와 AP·IO-Link Busy 대기는 따로 관리한다.
  [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 첫 검증과 분할 전송 범위 확정

- 첫 검증은 1·2·4바이트 OD 읽기·쓰기로 진행한다. 완료 범위에 AP·IO-Link 등 기존 API가
  요구하는 분할 전송을 포함했다. [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 PySOEM/SOEM 패치 관리와 플랫폼별 wheel 빌드 확정

- Motion Server 저장소에서 공통 패치를 관리하고, 같은 소스로 Windows 패키지용
  wheel과 Linux Docker용 wheel을 각각 빌드하기로 했다.
  [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-058 운전 중 SDO 전송 구조 확정

- 단일 EtherCAT Master에서 메일박스 송신, 응답 준비 확인·수신, 완료를 여러 PDO 주기에
  나누기로 했다. Bus당 SDO 한 건과 작은 OD에서 시작하고, 기존 AP·IO-Link에 필요한
  분할 전송까지 검증한다. PySOEM/SOEM 수정 범위와 패키징 방식은 논의 중이다.
  [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)

### TD-056 구현과 Windows 내장 Mock 1차 검증

- Fault Reset·Homing·Enable·Disable을 정상 PDO 주기로 처리하도록 전환했다. Axis Restart는
  접수 전에 전축 Servo Off·정지를 확인하고, 운전 중과 기동·복구의 모드 지령은 PDO로 처리한다.
- AP·IO-Link Busy, 축 설정과 Readback에 Bus 공통 SDO 한도를 적용했다. Windows 내장 Mock
  6축에 TCP 두 연결로 접속해 제어 명령, 모드 복원, 동시 상태 조회와 연결 유지를 확인했다.
- 동기 Axis Restart와 시험용 Bus Reconnect 중 Heartbeat 단절이 있었고, 재접속 후 준비 상태
  및 기존 모드를 확인했다. PySOEM·실장비 검증은 후속 단계다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

- Windows 변경 경로 회귀 116건과 API 문서 검사가 통과했다. 전체 회귀에서 비활성 가상 저장소의 CMMT 저장 상태 시험 1건이 기준 커밋에서도 실패했다.

### TD-056 운전 중 Bus 공통 SDO 실행 한도 확정

- 운전 중 Bus 전체에서 PDO 주기당 SDO를 최대 1건 진행한다. Busy 상태 조회와 통신
  재시도도 같은 한도를 공유하며, 기본값은 코드 한 곳에서 관리한다.
  [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-056 Enable·Disable 전이와 응답 기준 확정

- 실제 송신 이후 새 Statusword에서 축별 전이를 확인한다. 다축의 일부 축만 확인되면
  기존 부분 실패 응답으로 결과를 보낸다.
- Disable은 Servo Off를 확인하고 공통 정지는 별도로 판정한다. Axis Restart는 두 조건을
  모두 요구하며 기존 정지 출력 우선순위를 유지한다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-056 기동·재연결 모드와 축 설정 Readback 기준 확정

- 기동·재연결에서 `0x6060`은 RxPDO로 전달하고 OP 이후 새 TxPDO의 Mode Display를 확인한다.
- 축 설정 쓰기·Readback을 주기별로 나누고 부분 쓰기 실패와 `0x6081` PDO 동기화를 포함한
  TD-025 캐시 계약을 유지하기로 했다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-056 AP·IO-Link Busy 처리와 axis/mode PDO 전용 처리 확정

- Busy 재조회를 정상 PDO 주기 사이에 예약하고 같은 접근 객체는 직렬화한다. 운전 중
  `axis/mode`는 `0x6060` RxPDO 송신과 새 `0x6061` TxPDO 확인으로 처리하기로 했다.
- 기동·복구에서도 같은 OD를 RxPDO와 SDO에 쓰는 경로를 확인했다. OP 전후의 출력 적용과
  모드 확인이 핵심이며, 기동·복구에 대한 변경 여부는 후속 논의로 남겼다.
  [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-056 장치 상태 조회 기준 확정 및 TD-058 등록

- 정상 운전에서는 지연 응답에 유효 PDO·WKC와 Bus 세션 상태를 활용해 중복
  `read_state()` 호출을 줄이기로 했다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)
- Windows PySOEM 1.1.13과 번들 SOEM을 확인했다. SDO 송신·응답 확인 분리를
  [TD-058](tasks/td/TD-058-nonblocking-ethercat-sdo.md)에 별도 등록했다.

### TD-056 Axis Restart 접수 조건 확정

- 대상 축과 같은 Bus의 전축에서 Servo Off·정지가 확인됐을 때만 Axis Restart를 접수한다.
  미충족 요청은 즉시 거부한다. 기존 자동 Disable 준비와 별도 1초 대기 대신 접수 시 상태를
  확인한 뒤 지정 축의 Restart와 기존 Bus 복구를 진행한다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)

### TD-056 Homing 재발 방지 조건 확정

- TD-049·051의 Halt 해제, 새 Mode Display 확인과 중복 Home 거부를 유지하기로 했다.
  Windows 기준 코드에서 관련 단위 및 격리 Mock TCP 시험 27건을 통과했다.
  [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)에 수정본의 재검증 조건을 기록했다.

### TD-056 Fault Reset 상태 전이와 응답·ACK 확정

- 정상 PDO에서 Reset 펄스, Fault 확인, 축 준비를 각각 진행한다. 펄스 전달 뒤 Fault가
  남으면 Feedback에 표시하며, Fault 해제 뒤의 준비 전이 timeout은 Fail로 보고한다.
- 서버 내부 Fault ACK는 펄스 전달을 확인한 축에 적용한다. 드라이브 Warning 표시는
  Statusword B7을 따른다. [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)에 기록했다.

### TD-056 메인 루프 책임과 정지 출력 우선순위 확정

- 명령의 상태 전이는 정상 PDO 주기마다 진행한다. 같은 축에 출력이 겹치면 제어권 상실,
  Disable, Stop 순으로 반영한다. 명시적 제어권 반환은 기존 Stop·정지 확인 절차를 따른다.
- 합의된 범위와 Windows 내장 Mock 1차 검증 계획을 Windows 시험 체크아웃의
  [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)에 반영했다.

## 2026-12-10

### TD-057 명시적 PV 모드 전환과 속도 지령 분리

- `axis/mode`로 PV를 선택하고 Mode Display 확인 이후에만 `move_vel`을 접수하도록 했다.
  비PV 또는 미확인 축이 포함된 다축 속도 벡터는 전체 거부한다.
- 명시적 모드 전환 성공·실패 로그를 복원했고 Axis Control Panel의 Run과 반복에서
  확인된 모드를 사용한다. [TD-057](tasks/td/TD-057-explicit-pv-mode-selection.md)과 API 문서에 계약을 기록했다.
- 격리 기능 회귀 147건 통과, API 문서 검사 오류 0건. 기존 예외 처리 allowlist 불일치 1건을 확인했다.

### TD-056 축 Fault Reset 중 Heartbeat 단절 등록

- 실축 Z의 Warning 해제 시험에서 축 Fault Reset 처리가 170.620 ms 걸렸고, 시험 연결이
  Heartbeat timeout으로 종료되어 제어권이 회수됐다. 재접속 조회에서 Warning B7과 서버 진단 해제를 확인했다.
- Jog/Homing처럼 정상 PDO 주기에서 Reset 펄스와 준비 전이를 진행하는 방향, 취소·timeout 및
  기존 Heartbeat 설정으로 검증할 조건을 [TD-056](tasks/td/TD-056-axis-fault-reset-heartbeat.md)에 기록했다.

### TD-053·055 PV 연속 속도 갱신 계약 수정

- DT Demo Sync의 6축 0속도 벡터 후 약 60 ms 만에 들어온 속도 갱신이 정지 예약에 걸린 것을 확인했다.
- 확인된 PV 모드에서는 0을 포함한 연속 속도 지령을 허용하고, PV 진입과 명시적 Stop 이후에는 공통 정지 판정을 유지했다.
- 다축 벡터 전체를 검증하고 모드 전환 중 기존 PV 축의 속도 지령을 유지한다.
- 6축 Mock TCP에서 0→비영속도, 축별 0 교차, 전축 0 후 재가속 및 Stop 경계를 검증했다.
- 이전 환경·기존 실패 제외 범위에서 격리 Python 회귀 694건 통과, 6건 스킵. API 문서 검사 0건 오류.

### TD-055 DT-Demo 실제·가상 혼합 인수 및 완료

- Docker 이미지 `a84d1eefd614`를 빌드해 모션 서버를 재기동했다. 기동 직후 실축
  통신 Fault는 명시적으로 해제했다. 준비용 Reset 세션은 Heartbeat timeout으로 끊겼고,
  새 세션에서 Fault와 제어권 상태를 확인한 뒤 운전 시험을 시작했다.
- B8이 상승하지 않는 실제 X축의 저속 PP와 Soft ESC X축 PP를 Stop 없이 연속 접수했다.
  속도 0 중 위치가 0.002 mm 변하는 구간에서 모드 전환을 거부했고, 정지 후 PP↔PV 및
  양축 Jog Stop·복원 두 번을 확인했다. 시험 중 두 TCP 연결과 제어권을 유지했다.
- 확인 종료 후 전축 Servo Off, 제어권 반납, 서버 Normal을 확인했다. TD-055를 완료 처리했다.

### TD-055 공통 정지 판정 및 모드별 접수 기준 확정

- CMMT-AS의 저속 B8 미상승, PP의 B10 조기 상승 및 속도 0 구간의 위치 변화를 확인했다.
- 연속 PDO 실제 위치·속도 확인과 모드별 지령 보호를 분리했다. TD-046과 TD-053의 관련 규칙을 TD-055로 개정했다.
- 저속 PP·PV·Homing·Jog·CSP 접수와 Pick & Place 예제를 검증했다. 격리 Python 회귀 688건 통과,
  6건 스킵. 기존 실축 캡처를 재생해 속도 0 중 위치 변동을 검출했으며 수정본 실장비 시험은 남아 있다.

### TD-053 실제·가상 X축 PP 및 PV 실장비 시험

- 재시작 후 실축 0·1·2의 통신 Fault를 해제했다. Fault Reset 응답 대기 중 시험 제어 TCP가
  Heartbeat timeout으로 종료되어, 후속 이동은 새 제어·조회 연결에서 시험했다.
- 가상 X축 3과 실축 X축 0의 저속 PP 왕복 두 건에서 ACK와 두 TCP 연결·제어권을 확인했다.
  실축 PP에서는 속도 변화가 있었지만 `bMoving`이 0을 유지해, 정지 후에도 다음 모드 요청이 거부됐다.
- 명시적 Stop 뒤 PV 전환, 운전 중 `move_vel(0)` 거부 및 정지 후 새 속도 지령을 확인했다.
  대상 두 축 Servo Off와 제어권 반납을 확인했다. TD-053은 실축 PP 보호 해제 보완 대기다.

### TD-053 PP 비동기 핸드셰이크 및 TD-054 로그 정리 구현

- PP ACK 대기를 정상 PDO 주기로 옮기고 단계·축별 ACK 이력을 추가했다. 공통 정지 접수 제한,
  PV 지령 송신 확인 및 모드 표시 확인을 연결했다.
- 격리 Mock TCP에서 ACK 지연·누락과 Stop·Disable 때 제어·조회 TCP 및 제어권을 유지했다.
  Soft ESC에서 두 축 `0.6 mm` 이동을 확인했다. Python 회귀 160개 통과. 혼합 실장비 인수 대기.
- 임시 `Jog phase timing` 출력을 제거하고, 기존 실패 진단 및 2축 Jog Stop·복원 회귀를 확인해 TD-054를 완료했다.

### TD-054 Jog 단계 시간 측정 로그 제거 등록

- DT Demo 정상 Jog에서 TD-046 실장비 측정용 `Jog phase timing` 출력이 남아 있음을 확인했다.
  출력 제거와 Jog 전이·타임아웃 진단 검증을 TD-054에 등록했다.

### TD-053 PP 핸드셰이크 비동기 전환 및 축별 ACK 진단 등록

- Edge #1의 Sync X축 PP 요청 `dt-demo-5967`이 약 1.127초 동안 TCP 처리를 점유하고, 직후 두 연결에서
  `peer_eof`가 기록된 것을 `82408f8` 코드와 대조했다. 대기 중 축별 B12 변화는 미확정이다.
- 정상 PDO 주기의 ACK 확인·취소 및 축별 로그, 두 TCP 연결 유지 검증을 TD-053에 등록했다.
  TD-046의 PP/PV·Homing·모드 변경 정지 접수 제한과 PV 고정 PDO 교환 정리를 연계했다.

## 2026-12-08

### TD-052 실제·가상 Y축 Servo Off/On 인수 및 완료

- DT-Demo 실제 Y축 1과 Soft ESC Y축 4에 `+2 mm/s`를 지령하고 Stop 없이 Servo Off/On했다.
  두 단계의 송신 PDO에서 `0x60FF`와 `0x60B1`이 모두 0이었다.
- 재인가 후 1초 관측 동안 두 축의 속도는 `0 mm/s`로 유지됐다. 정지 위치 대비 최대 변화는
  실제 `0.016 mm`, 가상 `0 mm`였다. 새 `-2 mm/s` 지령은 양쪽에서 정상 동작했다.
- 시험 후 대상 축 Servo Off, 제어권 반납, 서버 정상 상태를 확인했다. TD-052를 완료 처리했다.

### TD-052 공통 Disable 구현 및 격리 Soft ESC 검증

- 단축·다축 Disable을 제어권 안전 종료와 같은 축별 경로에 연결했다. 매핑된 목표 속도와 속도 오프셋,
  서버 속도 지령을 정리하고 Homing 이전 모드 복원 전에 선택 축의 Servo Off를 적용했다.
- 기존본과 수정본을 두 가상 CMMT 축에서 비교했다. Servo Off 후 새 속도 지령 없이 Servo On할 때
  `0x60FF`가 `+8/-8`에서 `0/0`으로 바뀌었다. 수정본은 정지 상태를 유지했고 새 속도 지령으로 정상 운전했다.
- Jog·Homing·PP·PV·CSP 및 부분 실패를 포함한 Python 회귀 147건 통과. 실장비 인수 대기.

### TD-052 Servo Off 이후 PV 잔류 지령 등록

- DT Demo Sync Pendant 전환 뒤 Y축 재인가 이동·Fault 발생 로그와 Motion Server f94580d의
  Disable 경로를 대조했다. 직접 API는 내부 속도를 초기화하지만 RxPDO 0x60FF를 보존했다.
- Jog·Homing·PP·CSP 비교, 공통 Disable helper 적용 방향, Homing의 PV 복귀 전 출력 확인과
  격리 Soft ESC 우선 시험을 TD-052에 기록했다. 소스 구현과 장치 동작 시험은 하지 않았다.

### TD-046 Jog 검증 마무리

- 250 ms 기준 저속 Sync X/Y/Z 정지·PP 복원, 실축 Y 복원 중 Start 거부와 복원 후 새 Start를 확인했다.
- Start 대기 중 빠른 해제는 자동 회귀와 이전 실축 시험으로 확인했다. 해당 조작의 추가 실축 반복은 생략한다.
- Jog 범위를 마무리하고 PP/PV·Homing·명시적 모드 변경의 정지 인터락을 TD-046의 잔여 범위로 정리했다.

### TD-046 복원 중 Jog 재입력 실장비 시험

- Axis Control Panel 실축 Y(1)에서 PP 응답 전과 응답 후 정지 확인 중 새 Start를 보내
  OPERATION_CONFLICT 2건과 기존 Stop 완료를 확인했다. 복원 후 명시적인 새 Start는 정상 접수됐다.

### TD-046 저속 Sync Y축 추가 시험

- 250 ms 설정에서 Y축 5쌍과 같은 구간의 X축 14쌍 모두 정지 및 PP 복원을 확인했다.
- Y축은 5회 모두 Jog Start 완료 후 버튼 해제로, Start 대기 중 해제는 실장비에서 재현되지 않았다.

### TD-046 Jog 복원 제한 250 ms 실장비 재시험

- 실축 2·가상축 5 저속 Sync Z축 Jog Stop 7쌍 모두 PP 복원과 정지 확인. 시험 구간 중
  연결과 제어권은 유지됐다. 실축 PP 응답 120.4~130.5 ms, 전체 Stop 249.7~309.9 ms.
- 시험 전 3축 Fault Reset 약 171 ms 직후의 Panel peer EOF와 재접속은 별도 사건으로 기록했다.
  TD-046의 신규 일반 모션 접수 제한은 잔여 범위다.

### TD-046 Jog 복원 모드 확인 제한 250 ms 적용

- 실축 PP 응답 120.3~130.6 ms 측정 후 사용자 결정에 따라 이전 모드 확인 상한을 250 ms로 변경했다.
- 249 ms 대기, 251 ms TIMEOUT, 240 ms 모드 확인 후 250 ms를 넘겨 정지 확인이 끝나는 경계를 포함해
  관련 테스트 68개 통과. 새 설정의 실장비 재시험은 남았다.

### TD-046 실축 Sync Z축 Jog 복원 시간 측정

- 저속 Jog Stop 13쌍에서 가상축 5는 13회, 실축 2는 복원 단계에 진입한 12회 모두 PP를 확인했다.
  첫 PP PDO에서 실축 응답 120.3~130.6 ms, 가상축 10.2~10.6 ms. 연결·제어권은 유지됐다.
- 실축의 남은 1회는 Stop 접수 전 Drive Fault로 기존 Fault 대응이 적용됐다.
  운영 복원 제한은 아직 확정하지 않았다. 단계별 측정값은 TD-046에 기록했다.

### TD-046 실축 Jog 상태 전이 시간 측정 준비

- 실축 2가 Stop 후 3사이클 정지 판정을 통과한 뒤 PP 확인에서 타임아웃된 것을 확인했다.
- 이전 모드 확인 제한을 시험용 1초로 완화했다. Jog 진입·유효 PDO·정지 무진행 제한과 정지
  판정은 유지했다. 축/요청 ID별 전이 시간, 명령 전송, 모드 확인과 Moving 변화 로그를 추가했다.
- 160 ms 지연 복원, 유효 피드백 타임아웃 유지 및 기존 2축 TCP를 포함한 회귀 68개 통과.
  실축 측정은 남았다.

### TD-046 공통 3사이클 정지 판정 구현

- Jog 진입, Stop 후 모드 복원, 복원 완료와 제어권 해제에 유효한 PDO의 bMoving=0 연속
  3사이클을 적용했다. 정지 지령은 즉시 보내고, 복원 모드 확인과 후속 정지 확인을 구분한다.
- TD-046의 READY/NOT_READY/FAULT와 진행 단계별 조건·출력, 16:07 실축 재현 및 API 문서를
  정리했다. 관련 회귀 134개와 2축 Mock TCP Jog Stop 8회 통과. 실축 재시험은 남았다.

### TD-046 빠른 Jog 해제의 실축 PP 복원 확인 보완

- 상세 로그를 적용한 16:04 KST 시험에서 실축 2의 `jog_restoring` timeout을 확인했다.
  드라이브 mode display는 Jog, 명령은 PP였고 유효한 PDO가 들어왔다. 가상축 5는 정상 복원됐다.
- Start 준비 중 버튼을 놓으면 Stop을 즉시 보내고, 요청한 모드의 유효한 정지 Feedback이
  두 사이클 연속 들어온 후 이전 모드를 복원하도록 했다. 관련 테스트 56개 통과.
  보완 사항의 실축 재시험은 남았다.

### TD-046 실장비 Sync Z축 Jog Stop 1차 결과

- 가상축 5는 약 50 ms에 PP 복원, 실축 2는 약 200 ms에 `TIMEOUT`, DT Demo가 후속 일반 Stop을 전송했다.
  기존 두 TCP 연결과 제어권은 유지됐다. 후속 조회에서 양쪽 속도 0 및 드라이브 PP를 확인했고
  서버에서 실축 2 모드만 Jog로 남아 있었다.
- timeout 단계와 PDO 증거 로그를 추가하고, 모드 불일치 시 다음 Jog가 확인 절차를 거치도록 수정했다.
  관련 격리 회귀 41개 통과. 변경 적용과 실장비 재시험은 남았다.

### DT Demo 기준 실행 스크립트 구조·이름 통일

- 기존 `scripts/host/start.sh --build`의 리빌드 기능을 확인했다. Linux Docker를
  `scripts/docker/linux`로 이동하고 `rebuild.sh`를 별도로 제공했다.
- Windows Docker Mock용 `scripts/docker/windows`와 TCP port publish Compose override를 추가했다.
  `pysoem` 설정은 시작 전에 거부하고 Windows native/Linux Docker 사용을 안내한다.
- native Windows `motion_server.ps1/env.ps1`을 `start.ps1/common.ps1`로,
  CPU isolation 도구를 `scripts/linux`로 이동했다. Panel·systemd·문서·테스트 참조도 수정했다.
- 리빌드는 image build 성공 후 container를 교체한다. 운영 설정을 복제하거나 수정하지 않는다.
  소스 bind mount 구조에서는 코드 변경에 container 재생성만으로 반영됨을 안내했다.
- 검증: Linux/Windows launcher 각각 8개, 관련 기존 회귀 11개 총 27개 통과(플랫폼별 제외 5개).
  Bash/PowerShell 구문 검사와 실제 Docker Compose 병합 검증을 수행했다.
  Windows Docker 실제 Mock container 기동·이미지 빌드는 이번에 수행하지 않았다.
- 운영 서버 재시작·서비스 설치·Node-RED 실행·커밋·푸쉬는 수행하지 않았다.
  Windows 로컬 checkout에는 검증 복사본만 두었으며 구현 원본은 DT-Demo Linux checkout이다.

### TD-046 Jog 비동기 처리 구현 및 격리 회귀

- 고정 PDO 5+5회 대기를 축별 상태 전이로 변경하고 실제 전송 snapshot·정상 WKC의 새 Feedback으로 확인한다.
  모드 확인 100 ms, 빠른 해제 취소, Stop/복원 중 Start 미접수, 중복 Stop 결과 공유를 구현했다.
- 정지 대기는 실제 감속 진행과 100 ms 무진행 여유를 사용한다. 자동 Disable은 추가하지 않았다.
  Stop/Disable/Fault/authority·Bus·Server 복구 이후 늦은 Start/복원이 출력을 덮어쓰지 않도록 연결했다.
- 연결 종료 사유·Heartbeat 지연 근거를 기록하고, Python 참조 GUI는 Start 응답 대기 중 해제 시 Stop을 송신한다.
- 관련 격리 회귀 145개 통과. 두 Mock 축/두 TCP client의 Jog Stop 8회 반복에서
  정지·복원 약 431~470 ms 동안 기존 Heartbeat 50/200 ms와 연결·제어권·조회 응답을 유지했다.
- 검토 중 복원 mapping 검증 때문에 Stop 자체가 거부될 수 있는 경로를 수정하고 회귀를 추가했다.
- 실제 Tk 창 조작(이미지에 Tk 미설치)과 실장비/Soft ESC Sync Jog 인수는 pending이다.
  운영 배포·서버 재시작·Node-RED 시험·커밋·푸쉬는 하지 않았다.
- 기존 TD-046의 일반 PP/PV 접수 제한은 이번 Jog 구현과 별도 잔여 범위이므로 TD 전체는 open을 유지한다.

### TD-046 Jog 확인 시간 합의 반영 및 미결정 항목 점검

- 사용자 동의에 따라 Jog 진입/이전 모드 복원 확인 상한을 각각 100 ms로 확정했다.
  확인 즉시 전이하며 Stop 지령은 접수 직후 다음 PDO에 반영한다.
- 정지 상한은 실제 정상 감속 시간에 짧은 여유를 더해 별도로 정한다. 구체 값은 미정이며
  기존 Jog 모드/정지 각 2초 제안은 채택하지 않았다.
- CMMT-AS/ST ESI의 0x2186 JoggingManager 전용 감속/Jerk와 내부 Mock의 사용 OD 차이를 확인했다.
  실제 정지 상한은 일반 Profile Deceleration만으로 단정하지 않도록 기록했다.
- 남은 정책 결정을 정지 상한 구체화, 시간 초과 시 대응, 중복 요청으로 정리했다.
  기존 취소·소유권·모드 경계는 구현 설계에서 대조하고 범위 확대 시 다시 논의한다.
- TD-046·DEC-051·작업 목록·Worklog만 갱신했다. 구현·장치 조작·테스트 실행·커밋·푸쉬는 하지 않았다.

### TD-046 Jog 버튼 재입력 및 상태/응답 계약 확정

- 사용자 결정에 따라 정지·복원 중 새 Start는 실행·보관하지 않는다. 기존 Fail로 미접수를 알리고,
  계속 누르고 있어도 자동 시작하지 않으며 완료 후 버튼을 놓았다 다시 눌러야 동작한다.
  앞서 제안한 최신 Jog 입력 유지안은 채택하지 않았다.
- 나머지 제안 동의에 따라 Start 준비 중 Stop의 취소 우선 처리, 0x6061 모드 확인,
  Start 운전 지령 전송 후/Stop 정지·복원 확인 후 Success와 Python 참조 GUI의 해제 송신 분리를 확정했다.
- TD-046·DEC-051·작업 목록을 정합화하고 빠른 해제, 미접수 Start의 자동 실행 방지,
  정지·복원 완료 후 재누름을 검증 조건에 반영했다. timeout·실패/중복 Stop 세부 정책은 미확정으로 유지한다.
- 문서만 변경했다. 구현·테스트 실행·장치 조작·서버 재시작·커밋·푸쉬는 수행하지 않았다.

### TD-046 Jog 버튼 동작 호환성 검토

- Axis Control Panel은 Start 응답과 무관하게 버튼 해제/이탈 시 Stop을 송신함을 확인했다.
- 새 상태 전이에서는 Start 준비 중 Stop의 취소 우선 처리와 정지·복원 중 재누름 정책이 필요하다.
  단순 충돌 거부 시 계속 누르고 있어도 시작되지 않는 문제가 있어 최신 Jog 입력 유지안을 제안으로 기록했다.
- Python 참조 GUI는 Start 응답을 기다린 뒤 Stop을 보내므로 빠른 해제 처리가 지연될 수 있다.
  서버뿐 아니라 해당 GUI의 최소 보완과 요청 취소/대체 결과 검증을 TD-046에 추가했다.
- 일반 누름/해제 흐름은 호환되나 경계 처리에 미결정 사항이 있어 전체 계약을 확정한 것으로 기록하지 않았다.
- 소스 검토와 문서 갱신만 수행했다. 코드 변경·테스트 실행·장치 조작·배포·커밋·푸쉬는 하지 않았다.

### TD-046 Jog 상태 전이 및 TCP 단절 개선 통합 등록

- 사용자의 메인 루프 유지·축별 Jog 상태 전이 합의를 기존 TD-046에 통합했다.
  정지 확인 후 모드 복원 조건과 작업 대상이 겹치므로 신규 TD-052는 만들지 않았다.
- 운영 로그의 두 Jog Stop 215.483 ms 처리와 직후 두 연결 종료를 확인했다.
  서버 ACK/Panel 수신 timeout을 유발할 수 있는 구조이며 최초 종료 주체는 미확정으로 기록했다.
- TD-037의 기존 Heartbeat 계약과 TD-038/DEC-050/052의 안전 종료·Fault 대응은 유지한다.
  종료 사유·지연 로그, 정상 루프 기반 전환 및 반복 TCP/실장비 검증을 TD-046에 포함했다.
- DEC-051에 고정 5회 동기 대기의 후속 변경 방향을 기록하고 TD-037에 추적 링크를 추가했다.
- 상태/응답 조건, timeout·실패 대응, 중복/새 Jog 입력과 취소 경계는 제안과 확정 사항을 구분했다.
- 소스 코드·API Schema·운영 설정을 변경하지 않았고 구현·시험·서버 재시작·커밋·푸쉬는 수행하지 않았다.

## 2026-12-07

### TD-051 사용자 수동 인수 완료 및 종료

- 사용자가 서버 재시작 후 수동 테스트 완료를 확인했다.
- 구현·자동 회귀 149개 통과와 사용자 인수 확인을 근거로 TD-051을 complete로 변경했다.
- 상세 TD와 Remaining Tasks를 갱신했다. 아래 구현 시점의 운영 적용/실축 확인 대기는 해소됐다.
- 시험 축·반복 횟수·PDO 측정 등 추가 시험 결과를 임의로 기록하지 않았다.
- TD-051 커밋 대상만 분리한 소스의 관련 회귀 128개가 통과했다(28.572초).
  기록: .codex_output/td051-implementation-20261207/staged-regression.log.
- 이번 작업에서는 서버 재시작·축 조작을 추가로 수행하지 않고 TD-051 구현·시험·문서를 커밋·푸쉬한다.

### TD-051 Homing 실제 모드 확인 및 중복 요청 방지 구현

- 실제 Mode display=6 확인 후 Start를 보내고, 2초 확인 대기를 기존 지연 응답 경로로 처리했다.
- 준비/실행 중 재요청은 OPERATION_CONFLICT로 거부하여 최초 PP/PV 복귀 모드를 유지한다.
- 준비 실패 시 Start=0/Halt=1 및 최초 요청 모드를 복원하고, Stop·Disable·Fault·제어권 상실·
  연결 종료·runtime 교체·Bus/Axis 복구 뒤 오래된 요청이 자동 시작하지 않도록 처리했다.
- 초기 모드 요청의 기존 짧은 PDO 교환/SDO 쓰기는 유지하며 추가 확인 대기만 비동기다.
- 새 단위 시험 17개·실제 TCP/격리 Mock 시험 2개 포함 관련 서버 회귀 149개 통과(28.063초).
  지연 중 status/Feedback/Heartbeat, 중복 Fail, Stop 취소 및 파라미터 저장 공통 응답 회귀를 확인했다.
- Panel GUI bootstrap 시험 1개는 시험 이미지의 Tkinter 미설치로 실행되지 않아 별도 기록했다.
  Node-RED 시험은 수행하지 않았다.
- TD-051/API 문서/Schema/TD-049 후속 연결/잔여 작업을 갱신했다.
  증거: .codex_output/td051-implementation-20261207/regression.log 및 test-command.txt.
- 운영 서버 재시작·패키지 빌드·수정본 실축 Homing·커밋·푸쉬는 수행하지 않았다.
  실제 장비의 첫 요청 시작·완료·원래 모드 복귀 인수를 남겨 TD-051은 in_progress로 유지한다.

### TD-051 Homing 모드 확인·중복 요청 결함 등록

- 실축 1의 PV→Homing 첫 요청과 Homing 상태의 재요청 이후 완료 로그를 확인했다.
- 고정 주기 대기만으로 Start를 보내는 경로에서 모드 전환 지연 시 두 번 요청해야 시작되는 증상을 격리 재현했다.
- 중복 요청이 최초 복귀 모드를 덮어써 완료 후 Homing 모드에 남는 결함을 확인했다.
- 사용자 승인에 따라 실제 Mode display 확인·2초 비동기 전환 대기·중복 거부·실패/취소 경계와 회귀 계획을 TD-051에 등록했다.
- 조사 중 물리 축에는 상태/OD 조회만 수행했고 추가 Homing 명령은 보내지 않았다.

### RF-021 Android Axis Control Panel 등록

- Android에서 기존 Motion Server API를 사용하는 Axis Control Panel 요구를 RF-021로 등록했다.
- 기존 Tkinter 화면의 Android UI 재작성과 Python 통신·데이터 처리 코드 재사용 경계를 정리했다.
- Kivy/APK 및 태블릿 가로 화면은 검토 후보로 기록하고, 기술 선정·초기 기능 범위는 확정하지 않았다.
- Jog 터치 처리, 앱 백그라운드·화면 꺼짐, Heartbeat·제어권·재연결 정책과 APK 배포를 구현 전 결정 사항으로 남겼다.
- 상세 RF와 Remaining Tasks를 추가했다. 이번 작업은 문서 등록이며 구현·기기 시험·커밋·푸쉬는 수행하지 않았다.

### TD-050 사용자 수동 시험 완료 및 종료

- 사용자가 파라미터 저장 수동 시험 완료를 확인했다.
- 기존 구현·자동 회귀 134개 통과와 사용자 수동 인수 확인을 근거로 TD-050을 complete로 변경했다.
- 상세 TD와 Remaining Tasks를 갱신했다. 아래 구현 시점의 실축 인수 대기 상태는 이번 확인으로 해소됐다.
- 호출 횟수·OD/패킷 측정·전원 재인가 보존 및 다른 드라이브 비교 시험은 추가 확인된 것으로 기록하지 않았다.
- 이번 작업은 문서 갱신이며 추가 코드 수정·장치 조작·커밋·푸쉬는 수행하지 않았다.

### TD-050 CMMT 저장 메서드 비동기 처리 구현

- 실축/Mock의 저장 처리를 공통 비동기 메서드 절차로 연결했다.
  이전 완료/오류 초기화, ready 확인, 저장 종료, 결과 확인, 최종 ready 복귀 후 응답한다.
- 20ms polling/한 번에 SDO 한 건으로 대기 중 요청 처리를 유지한다.
  저장 10초·초기화 2초 timeout과 중복 예약을 적용하고, 취소·통신 실패 시 실행 중 clear를 보내지 않는다.
- 재연결이 같은 runtime/profile을 재사용해도 이전 pending 저장을 취소하고 새 Start를 막는다.
- 저장 성공 후 reset 실패 및 저장 실패 후 cleanup 실패를 기존 failure 분류와 함께 보존한다.
  Success status=0은 최종 ready이며 원본 메서드 완료 Status=2와 구분해 Schema/API 문서에 기록했다.
- 내부 가상 서보의 메서드 상태를 0/1/2/3 계약으로 맞추고 RF-017 저장 정책을 유지했다.
- 관련 12개 테스트 모듈 134개 통과. TCP 검증을 보강하여 지연 저장 중 상태 조회·새 Feedback,
  연속 저장 및 재기동 복원을 확인했다. Node-RED 시험은 제외했다.
- 운영 서버/실축은 변경하지 않았다. 수정본 배포 후 CMMT-AS-EC 직접·연속 저장 인수가 남아
  TD-050은 in_progress로 유지한다. DT Demo/외부 Soft ESC는 수정하지 않았다.

### TD-050 CMMT 파라미터 저장 오류 조사 및 등록

- 실제 CMMT-AS-EC 축 0에 Motion Server 저장 API를 직접 2회 요청하고 EtherCAT 패킷을 수동 수신했다.
- 이전 완료 상태에서는 저장 시작(0x2005:01=1)이, 준비 상태에서 시작한 저장에서는 실행 중
  초기화(0x2005:01=0)가 각각 0x08000000으로 거부되는 것을 확인했다.
- 후자는 API Fail 이후에도 저장이 계속돼 완료(2)·반환 코드 0이 됐다.
  단발 상태 조회와 즉시 finally 초기화가 원인이며 DT Demo와 분리해 확인했다.
- 준비 확인·비동기 완료 대기·결과 확인·초기화 순서를 수정 방향으로 TD-050에 등록하고
  timeout/취소·응답 의미·Mock 상태 정합성의 추가 확인 사항 및 완료 조건을 기록했다.
- 두 시험 후 제어권을 반납했다. 원본 API/PCAP 증거는 .codex_output/parameter-save-probe-20261207에 보관한다.
- 이번 등록에서는 문서만 변경했다. 서버/DT Demo 코드 수정·배포·재시작·추가 장치 시험·커밋·푸쉬는 하지 않았다.

## 2026-12-02

### TD-048 / TD-049 재평가 및 완료 처리

- TD-048의 TxPDO 선택형 끝 패딩 변경과 신규 회귀 테스트를 재검토했다.
  관련 7개 모듈 72개 및 별도 Mock/TCP Pick & Place 통합 1개, 총 73개 테스트 통과.
- 실행 중 컨테이너가 두 수정 파일보다 늦은 12/01 20:56:10 KST에 시작한 것을 확인했다.
  서버는 initialized=true, runtime_state=normal, Diagnostic normal이다.
- TD-048: io0 raw 0a00/2 bytes와 io1 raw 0a/1 byte가 모두 DI 8개로 해석되며
  channel 1/3만 true다. padded/unpadded station의 정상 기동·입력 읽기로 완료 처리했다.
- TD-049: 기존 운영 로그에서 가상축 3/4/5의 0x001F 시작,
  Referenced 확인, Homing complete와 PP 복원을 확인하여 완료 처리했다.
  구현은 aab401c로 이미 main에 커밋·푸쉬됐다.
- 상세 TD, Remaining Tasks 및 RF-001 연결 기록을 갱신했다.
  이전 날짜의 대기 기록은 당시 상태로 보존하고 이번 확인으로 해소했음을 명시했다.
- 운영 재시작·축/IO 명령·패키지 생성·Node-RED 시험은 수행하지 않았다.
  전체 State Alignment나 모든 물리 축 인수를 수행한 것으로 기록하지 않는다.

## 2026-12-01

### TD-049 Homing 시작 Halt 해제 및 회귀 검증

- Stop 뒤 Home이 0x011F로 나가는 결함을 수정했다. 모드 변경 전 Start를 내리고,
  Homing 모드에서 Halt=0/Start=0 주기를 보낸 뒤 새 Start 상승 에지를 만든다.
- CMMT-AS 매뉴얼 2026-02o 335쪽 표 475와 AS/ST 공통 경로를 확인했다.
  7/21 서버 Stop의 Halt 도입 및 11/26 Soft ESC의 Halt 준수 변경을 구분해 TD에 기록했다.
- 수정 전 8개 실패 항목 재현 후 관련 회귀 39개 및 Mock 실제 TCP 통합 1개 통과.
- 새 테스트는 대상 축/기타 비트 보존, Disabled/Fault 거부, 완료/Stop 후 재실행도 검증한다.
- 코드 수정은 DT-Demo 저장소에 있으며 운영 컨테이너 적용·사용자 수동 확인 대기로 in_progress다.
- 실제 축/Soft ESC 조작, 운영 재시작, Node-RED 시험, 커밋·푸쉬는 수행하지 않았다.

### TD-049 Homing Halt 잔류 이력 조사 및 등록

- 7/21 Stop의 Halt 도입과 기존 Homing의 해제 누락, 11/26 Soft ESC의 Halt 반영 이력을 확인했다.
- CMMT-AS 제조사 매뉴얼 335쪽 표 475와 실축/가상축 공통 handler를 대조했다.
- TD-047에서 도입된 문제가 아님을 구분하고 TD-049에 수정·회귀 범위를 등록했다.
- 운영 장치 동작은 수행하지 않았다.

### TD-048 CPX TxPDO 끝 패딩 검증 구현

- 기존 코드에서 사용자 보고와 동일한 DI8 + 0x61010008 mapping mismatch를 회귀 시험으로 재현했다.
- RxPDO 기존 방식과 동일하게 TxPDO 마지막 0x61010008 하나를 선택적으로 허용했다.
- 패딩 유무 조합, 잘못된 mapping 거부, raw payload 보존, DI 8개 해석 및 RxPDO zero fill을 확인했다.
- 격리 Docker 환경에서 CPX process image, Virtual CPX, PDO transport parity **39개 테스트 통과**.
- RF-001 검증 계약과 TD-048/Remaining Tasks를 갱신했다. Soft ESC 수동 확인 대기로 in_progress를 유지한다.
- 운영 서버 재시작·장치 조작·패키지 빌드·Node-RED 시험은 수행하지 않았다.


### TD-048 CPX PDO 끝 패딩 검증 등록

- 이전 RxPDO 0x71010008 허용 이력과 TxPDO 0x61010008 처리 누락을 확인하고 TD-048로 등록했다.
- module mapping은 정확히 검증하며 알려진 방향별 tail 하나만 선택적으로 허용하기로 했다.
- 매뉴얼로 확인한 mapping 형식과 Soft ESC의 패딩 의미를 구분하고, 일괄 짝수 정렬 규칙으로 확대하지 않았다.
- 구현 전 등록이며 운영 서버 및 Soft ESC 변경은 하지 않았다.


### TD-047 Soft ESC 사용자 확인 및 완료 처리

- 사용자의 Soft ESC 정상 동작 확인과 완료 요청을 반영하여 TD-047을 complete로 변경했다.
- Remaining Tasks, TD-047 상세 문서 및 RF-005의 연결 기록을 갱신했다.
- 기존 자동 시험 144개, 운영 배포 후 읽기 확인과 사용자 수동 확인을 구분해 기록했다.
- 문서만 변경했으며 서버/장치 조작·추가 테스트·배포 패키지 재생성은 하지 않았다.

### TD-047 배포 이미지 빌드 및 운영 재시작

- 코드 `c1fe2d5` 커밋·푸쉬와 소스 배포 압축파일, 버전 태그 Docker 이미지 생성을 완료했다.
- 새 이미지에서 관련 시험 144개 통과 후 사용자가 중지한 DT-Demo 운영 컨테이너를 최신 이미지로 시작했다.
- 초기화 정상, WKC 12/12, 3축 모두 Switched On(0x0023)을 읽기 전용 API로 확인했다.
- 설정 파일은 보존했고 Enable/Fault Reset/이동/I/O 출력은 수행하지 않았다.
- 상세 이미지·배포 기록은 TD-047에 남겼다. 당시 남긴 사용자 확인 대기는 위 완료 기록으로 해소했다.

### TD-047 기동·복구 준비 전이 구현

- 작업 기준 DT-Demo에서 정상 축은 Switched On까지만 자동 준비하도록 공통 절차를 구현했다.
- 최초 기동 자동 Enable/Fault Reset을 제거하고 일반 reconnect·초기화 실패 후 reconnect·Restart 경로에 적용했다.
- OP 이전 Controlword 초기화, 축별 Fault/준비 timeout 분리, recovery 잔여 시간 제한과 통신 실패 처리를 검증했다.
- Mock CiA402 상태 머신이 Controlword 0만으로 Fault를 해제하던 문제도 수정했다. Soft ESC 코드는 변경하지 않았다.
- 격리 Docker 환경에서 관련 회귀 143개 및 별도 TCP 통합 1개 통과. Node-RED 시험과 운영 서버 조작은 하지 않았다.
- 구현 당시 TD-047은 사용자 Soft ESC 수동 검증 대기로 `in_progress`였으며, 이후 위 사용자 확인으로 완료했다.

### TD-047 최초 기동·재연결의 축 준비 전이 등록

- 최초 기동은 자동 Fault Reset/Enable까지 수행하고 일반 reconnect는 준비 전이를 생략하는 차이를 확인했다.
- 정상 축은 Switched On까지만 자동 준비하고 Enable·Drive Fault Reset은 사용자 명령으로만 수행하기로 확정했다.
- 초기화 실패 후 reconnect와 공유 Restart 경로, Fault 축 분리, OP 이전 출력 및 timeout 검증 범위를 TD-047/DEC-058에 기록했다.
- 작업 기준은 DT-Demo `/home/festo/Documents/motion-server`다. 사용자 지시에 따라 구현 전에 문서 등록만 완료했다.
- 착수했던 미검증 코드 변경은 원복했다. 실행 중 서버/Soft ESC 조작과 자동·수동 시험은 수행하지 않았다.

## 2026-11-27

### DT Demo 신규 환경 설정 검증 및 RF-006/RF-010 종료

- 사용자 신규 환경 설정 검증 완료 확인에 따라 RF-006/RF-010을 내부용 1.0/DT Demo 범위에서 complete 처리했다.
- Ubuntu Docker 설정·빌드·TCP 조회의 직접 확인과 후속 사용자 확인을 구분해 증거 문서를 남겼다.
- 최초 identity mismatch는 Soft ESC 구성 전 관찰임을 명시했다. TD-009/TD-010은 기존 complete 유지.
- 새 Windows/실제 Festo 장비 및 확대 인수를 수행한 것으로 기록하지 않으며 최종 패키지·DOCX/PDF 갱신은 후속 작업으로 남긴다.
- Linux 저장소에서 문서만 수정했다. 서버 재시작·축/I/O 조작·추가 시험은 하지 않았다.


### Axis Control Panel 기본 주소 자동 연결로 인한 재시작 반복 수정

- 로컬 기본 서버에 먼저 자동 연결하여 축 화면이 확정되고 원격 서버 변경 시 재시작 안내가 반복되는 원인을 확인했다.
- 시작 화면에서 Host/Port를 선택하고 Connect를 누른 뒤 연결하도록 변경했다. 최초 feedback 기반 1회 UI 구성 계약은 유지한다.
- 시작 전 자동 연결 비활성화 및 선택한 원격 endpoint 전달 시험을 추가했다. bootstrap/feedback 관련 27개 테스트 통과.
- Windows 소스 Panel과 Markdown 사용자 안내를 수정했다. 배포 EXE 및 DOCX/PDF는 재생성하지 않았으며 서버/실장비를 조작하지 않았다.

## 2026-11-26

### TD-046 운전 중 신규 모션 명령 접수 제한 등록

- PP/PV·Homing 시작·명시적 모드 변경을 정지 시에만 허용하는 합의를 기록했다.
- move_vel(0) 예외 없음, Stop·Disable 유지, CSP 변경 제외를 명시했다.
- 사용자 확인에 따라 Jog 제외 범위를 정정했다. Jog 모드 진입/이탈은 정지 상태에서만 허용하며,
  이미 Jog 모드에서의 방향/속도 갱신만 제한에서 제외한다. jog_stop의 정지 요청과 이전 모드 복원을 구분한다.
- 거부 시 출력 보존, 다축 사전 검사, 접수 직후 feedback 지연과 내부 상태 경계의 추가 확인 사항을 정리했다.
- 문서만 등록했으며 코드 변경·시험·커밋·푸쉬는 진행하지 않았다.

### TD-045 IO Control Panel AO UI 누락 등록

- Panel 출력 영역이 DO 전용이며 Virtual Input Simulation의 Analog는 AI 주입임을 코드에서 확인했다.
- 기존 analog output_write API와 raw 정수 AO 처리 경로를 확인하고 Panel 연결 작업을 TD-045로 등록했다.
- 문서만 변경했으며 UI 구현·실장비 출력 조작·테스트 실행은 하지 않았다.

### TD-044 CPX 파라미터 저장 의미 차이 등록

- 제조사 매뉴얼 22페이지 표 19와 현재 0x27F1 API의 volatile/non_volatile 해석 차이를 기록했다.
- 저장/갱신, 저장 데이터 삭제, 기본값 복원 기준의 수정 방향과 API·범위·완료 확인 등 추가 논의를 TD에 정리했다.
- RF-003에 후속 정정 안내를 추가했다. Soft ESC 마무리 후 구현하며 코드/API 및 실장비 변경은 하지 않았다.

### TD-043 CPX 모듈별 일반 DI/AI 입력 유효성 등록

- Soft ESC 작업에서 확인된 WKC 정상/입력 갱신 실패 구분 문제를 TD-043으로 등록했다.
- 모듈 단위 valid/invalid/unknown과 마지막 값 분리, station Diagnostic 유지, 채널 단위 제외를 기록했다.
- 진단 수집은 RF-012, API/화면의 유효성 전달은 TD-043으로 분리했다.
- 복수 장애·개별 복구 근거, 입력 영향 분류, 최신성 표현과 API 배치 등 미결정 사항을 기록했다.
- Soft ESC 마무리 후 재개한다. 문서만 변경했으며 구현·실장비 시험은 진행하지 않았다.

## 2026-11-25

### GitHub 프로젝트 소개 갱신

- README 첫 화면을 Motion/I/O API, 실장치·가상장치, Control Panel과 Python/Node-RED 활용 중심으로 재작성했다.
- 내부용 1.0 기준, Windows 지원 제한과 남은 인수 범위를 명시하고 사용자 안내를 개발 문서보다 먼저 배치했다.
- 실행 코드 변경 없이 소개와 문서 링크를 확인했다. 기존 v1.0.0 소스 태그는 유지한다.

### 내부용 1.0 개발 마무리

- 사용자 승인으로 내부용 1.0 기준 소스를 커밋·푸쉬하고 `v1.0.0` 태그로 고정한다.
- 빌드 provenance/기존 출력 보존 테스트 4개 통과, `--version` 출력 1.0.0 확인.
- 매뉴얼 최신화·최종 패키지 검증은 후속 작업이며 새 Windows/Linux 환경 인수는 DT Demo 시점 pending 유지.
- 시험 산출물과 로컬 가상장치 저장소는 커밋에 포함하지 않는다.

### 내부·DT Demo용 1.0 배포 준비

- 사용자 결정에 따라 고객 배포가 아닌 내부용으로 범위를 확정했다. 새 Windows/Linux 인수는 DT Demo 시점 pending 유지.
- 빌드 출력 폴더가 이미 존재하면 거부하여 설정·SQLite·IODD·로그 삭제를 방지한다.
- 빌드 시작 시 provenance를 기록하고 검증 도구는 이를 그대로 사용한다. 버전 원본과 `--version`을 추가했다.
- 상세 범위와 잔여 준비는 [1.0 배포 기록](release_1.0.md)에 관리한다. 최종 빌드/배포 완료와 구분한다.

## 2026-11-24

### TD-042 동일 프로세스 Restart 구현 및 완료

- Restart를 설정 재로드와 전체 세션 재생성으로 전환하고 PID 유지, TCP/제어권 해제, worker/잠금 정리를 구현했다. 새 프로세스 실행과 exec를 제거했다.
- 파일 로그를 session 시작/종료로 표시하고 API Schema·서비스 안내를 갱신했다. 프로그램 업데이트에는 외부 프로세스 재시작이 필요하다.
- 단위/Mock 628개 및 Restart/저장소 TCP 시험 2개 통과. 시험 모듈 reload에 따른 오래된 예외 클래스 참조와 Windows 로그 인코딩은 테스트 코드에서 수정했다.
- 새 패키지 빌드/manifest 검사 통과. 실제 LocalSystem 서비스 16개 검사에서 반복 Restart·설정 오류/복구·Port 변경 시 동일 PID, Restart 후 Stop 및 재실행 없음을 확인했다.
- 시험 서비스는 `.codex_output/td042-package`를 가리키는 Automatic/Stopped 상태다. 실장비 이동·Node-RED·재부팅 시험은 하지 않았다. 커밋/푸쉬하지 않았다.

### RF-011·RF-017 완료 변경 커밋

- 사용자 지시에 따라 완료된 RF-011과 RF-017 구현·문서를 작업별 커밋으로 함께 반영한다. RF-011만 분리한 커밋 대상에서도 관련 29개 테스트 통과를 확인했다.
- 시험 패키지·로컬 SQLite·임시 시험 산출물은 소스 커밋에서 제외한다. TD-042는 open 등록 상태를 유지한다.

### RF-011 잔여 시험 및 완료

- 재부팅 시험은 사용자 지시로 제외. LocalSystem 저장/복원, 장애 복구 2회 및 3회째 재시작 안 함, Npcap 목록/open/close, 종료 무응답 30초 제한 강제 종료 등 추가 12개 검사 통과.
- Npcap은 LocalSystem Python 권한 시험이며 실장비 통신·이동은 하지 않았다. 종료 무응답은 시험 프로세스로 검증했다.
- 시험 도구의 종료 PID 부재 오류 판정을 수정하고 독립 CIM 조회로 종료를 확인했다. 제품 코드 변경 없음.
- 서비스 XML/config.txt를 복원하고 Automatic/Stopped로 남겼다. RF-011 완료, API Restart는 TD-042 별도. 커밋/푸쉬 없음.

### RF-011 실제 서비스 등록 및 LocalSystem Mock 검증

- 사용자 승인으로 실제 Windows SCM에 시험 패키지의 MotionServer를 등록했다. 신규/중지된 서비스 교체는 자동 시작하지 않으며 실행 중 재등록은 거부함을 확인했다.
- LocalSystem 서버 프로세스, Mock 초기화, 파일 로그, status 응답, 정상 종료 및 listener 해제 등 13개 검사 통과. 정상 Stop 약 0.26초, 6초 후 재실행 없음.
- 최초 결과 수집기의 JSON 직렬화 지연을 수정하고 재검증했다. 제품 코드 변경 없음.
- 서비스는 시험 패키지를 가리키는 Automatic/Stopped 상태로 유지한다. 다음 부팅 시 Mock 시험 서버가 자동 시작된다.
- 재부팅·장애 주입·실제 Npcap·영구 저장소 권한·TD-042 검증은 수행하지 않았다. 커밋/푸쉬는 하지 않았다.

### RF-011 수정 후 패키지 빌드 및 실행 검증

- 서버와 3개 Control Panel을 새로 빌드하고 서비스 도구·매뉴얼·카탈로그를 포함한 시험 패키지를 생성했다.
- 최초 패키지 검사 3,846개 파일, 오류 0개. WinSW testwait의 Mock 시험은 파일 로그 활성/비활성 모두 기동·정상 종료·listener 해제 통과.
- 시험 스크립트의 이전 로그 문구 판정 오류를 수정해 재실행했다. 제품 코드는 추가 변경하지 않았다.
- 실제 서비스 등록·LocalSystem·재부팅 시험 및 TD-042 구현은 진행하지 않았다. Node-RED 시험, 운영 서버 조작, 커밋/푸쉬도 하지 않았다.

### TD-042 등록 및 RF-011 구현 리뷰·사용 안내

- 동일 프로세스 전체 재초기화로 Server Restart를 변경하는 TD-042를 open으로 등록했다. 구현은 별도이며 RF-011의 서비스 Restart 지원과 연결했다.
- RF-011의 실제 구현/시험 상태를 in_progress로 갱신하고 서비스 등록·로그 설정·현재 Restart 제약과 남은 인수 항목을 문서화했다.
- 코드 리뷰에서 파일 기록 중 대기열 overflow가 발생하면 성공한 기록까지 유실로 집계될 수 있는 문제를 수정했다. 기록 중 항목과 대기열을 분리하고 실패 시 재보관/유실 정책을 적용했다.
- 재현 테스트 추가 후 파일 로그·서비스 등록·application·runtime logging·예외 경계 테스트 29개 통과. 기존 622개 회귀 및 패키지 Mock 시험은 이번 보완 전 결과로 구분했다.
- 실제 서비스 등록·시작·중지, 실장비·Node-RED 시험, TD-042 구현, 커밋/푸쉬는 수행하지 않았다.

### RF-011 서비스 등록 기본값 확정

- 서비스 이름 MotionServer, 표시 이름 Motion Server, 자동 시작, 등록 직후 미실행, LocalSystem 기본 계정을 확정했다.
- 첫 번째/두 번째 실패는 5초 후 재시작, 이후 실패는 무동작, 실패 횟수 초기화는 1일로 정했다. 이전 3회 재시작/30분 연속 실행 기준을 대체한다.
- 사용자 정책 결정은 완료했다. 서비스 실행·중지 연결과 LocalSystem 파일/Npcap 접근은 구현 중 검증하고 기존 합의 변경이 필요한 문제만 다시 논의한다.
- RF-011 상세 문서와 작업 목록을 정합화했다. 코드 변경과 서비스 조작은 하지 않았다.

### RF-011 서비스 구동 도구 검토 범위 정정

- 서버 자체를 변경하지 않고 기존 실행 파일을 서비스로 실행하며 Windows에서 중지할 때 서버도 종료할 수 있는 기존 도구를 검토·선정하는 것으로 명시했다.
- 보조 도구의 패키지 포함은 확정 사항이 아니라 검토 결과에 따라 결정한다. 확정 범위·패키징·완료 조건의 선확정 표현을 정정했다.
- 자체 Restart 추적을 별도 구현 범위로 추가하지 않는다. 기존 API와의 제약 발견 시 별도 논의하도록 구분했다.
- 문서만 수정했으며 코드 변경·서비스 조작·커밋/푸쉬는 하지 않았다.

### RF-011 Manager 제외 및 서비스 교체 등록 범위 확정

- 사용자 결정에 따라 Manager GUI·백그라운드 관리·PID 편입·windows_manager.json 계획을 폐기했다. 아래 이전 Manager 설계 기록은 현재 구현 요구사항이 아니다.
- 등록 스크립트는 중지된 동명 서비스를 삭제하고 기본 설정으로 신규 등록한다. 실행 중이면 수동 중지를 안내하며 자동 Start/Stop은 하지 않는다. 등록 이후 운영·설정 변경은 사용자 영역이다.
- 공통 파일 로그 정책과 서버의 Windows 비종속 경계는 유지한다. 최소 서비스 실행 보조 도구와 등록 기본값은 구현 전 확정한다. 자체 30분 연속 실행 카운터는 제외한다.
- RF 상세 문서와 작업 목록의 범위·완료 조건을 재정리했다. 코드 구현·서비스 조작·실행 시험·커밋/푸쉬는 하지 않았다.

### RF-011 GUI와 백그라운드 관리 구조 확정

- Windows Manager 내부에서 GUI와 백그라운드 서버 관리를 분리한다. 백그라운드 부분은 콘솔 모드에서 일반 프로세스, 서비스 모드에서 Windows 서비스로 동작한다.
- GUI를 닫아도 서버 관리를 유지하며 재실행 시 실제 상태를 조회한다. 서버 자체 Restart 이후에도 추적하며 Stop은 기존 정상 종료 정책을 따른다.
- 콘솔은 로그인 사용자 권한, 서비스는 전용 계정 우선 검토로 정리했다. 구체적인 서비스 계정·권한과 종료 신호·추적·통신 방식은 검증 후 확정한다.
- 문서만 반영했다. 코드 구현·서비스 조작·커밋/푸쉬는 수행하지 않았다.

### RF-011 결정 내용 리뷰 반영

- 초기 파일 열기 실패도 실행 유지·오류 알림·비동기 재시도로 처리하는 공통 정책임을 명확히 하고 미결정 목록에서 제거했다. 아래 과거 기록의 '초기 열기 실패 공통 정책은 후속 논의' 문구는 이 정리로 대체한다.
- 이미 확정된 Manager 설정 저장 방식과 기존 패키지 config.txt 사용, 내부 기본값 기반 장애 재시작 정책에 맞춰 중복·상충 문구를 정리했다.
- Stop 버튼은 서버 종료, GUI 닫기는 서버 유지로 구분했다. Windows Event Log·숨겨진 콘솔·Job Object를 확정된 구현 방식으로 취급하지 않도록 명시했다.
- 실제 남은 검토는 종료 전달·Restart 추적·GUI 재실행 시 관리·서비스 도구/계정/권한·오류 알림 경로로 한정했다. 사전 점검은 과거 기록으로 구분하고 작업 목록의 로그 완료 조건도 맞췄다.
- 문서만 수정했다. 코드 구현·서비스 조작·테스트·커밋/푸쉬는 수행하지 않았다.

### RF-011 Manager 설정 및 관리 대상 확정

- 1차는 서버 한 인스턴스를 관리하고 기존 패키지 config.txt를 편집/복제하지 않는다.
- `%ProgramData%\MotionServer\windows_manager.json`에 실행 경로·모드·자동 시작 여부를 저장한다. 장애 재시작 수치는 내부 기본값으로 유지한다.
- GUI 재실행 시 실제 상태를 확인하고 Manager가 실행한 서버만 관리한다. 외부 실행 서버를 임의 종료하거나 편입하지 않는다.
- 코드 구현은 하지 않았다. 다음 논의는 정상 종료 요청과 Restart 후 프로세스 추적이다.

### RF-011 Windows Manager GUI 범위 확정

- 서버 경로·실행 모드·시작/중지/재시작·서비스 등록/제거·자동 시작을 작은 GUI로 제공한다.
- GUI를 닫아도 서버를 유지하며 실행 중 모드 전환은 기존 실행을 종료한 뒤 수행한다.
- 상태 표시는 프로세스/서비스 실행 상태로 한정한다. 장치/Diagnostic 모니터링과 모션·장치·로그 설정 편집은 포함하지 않는다.
- 문서만 반영했으며 구현은 시작하지 않았다.

### RF-011 파일 로그 필수 조건 및 Manager 로그 편집 책임 정정

- 사용자 정정에 따라 파일 로그를 콘솔/서비스 모두 선택 기능으로 명확히 했다. 파일 로그 비활성화를 이유로 서비스 기동을 거부하지 않는다.
- Manager는 .env/config.txt의 로그 설정을 수정하지 않으며 활성화 여부로 기동을 제한하지 않는다.
- 아래 이전 기록의 '서비스는 파일 기록 필수' 및 서비스 전용 로그 기동 실패 조건은 철회된 제안이다. 활성화된 로그의 초기 열기 실패 공통 정책은 후속 논의에서 정한다.
- RF-011 문서의 책임 경계·실패 처리·기동 조건을 함께 수정했다. 코드 변경은 없다.

### RF-011 Windows Manager 책임 경계 확정

- Windows Manager가 콘솔/서비스 모드 선택과 실행 모드별 운영 설정, 서비스 수명 관리를 담당한다.
- Motion Server에 Windows 서비스 진입점을 추가하지 않으며 모션·장치 설정은 기존 config.txt를 원본으로 유지한다.
- 모드 전환 시 기존 실행을 종료하고 중복 기동을 방지한다. Manager 설정 저장 및 적용 방식, 종료·재시작 연동 방법은 후속 논의로 남겼다.
- 문서만 수정했으며 구현은 시작하지 않았다.

### RF-011 파일 로그 설정 및 기동 조건 확정

- 파일 enable/path/max bytes/backup count 네 설정을 확정했다. 상대 경로는 설정 파일 기준이며 폴더 자동 생성, 이어 쓰기와 번호 기반 순환을 사용한다.
- 인스턴스별 파일을 분리하며 중복 사용을 거부한다. 당시 기록한 서비스 파일 로그 필수 조건은 이후 사용자 정정으로 철회했다.
- 콘솔 실행에서 초기 파일 열기 실패는 오류를 표시하고 운전을 유지하며 재시도한다. 코드 구현과 서비스 설치는 수행하지 않았다.

### RF-011 비동기 로그 세부 정책 확정

- 대기열 10,000건, 오래된 로그 우선 유실, 파일 재열기 5초 간격, 동일 오류 알림 60초 제한을 확정했다.
- 복구 시 유실 건수를 기록하며 종료 시 로그 기록 대기는 전체 30초 안에서 최대 3초로 둔다.
- 내부 수치 설정은 노출하지 않고 파일 활성화·경로·크기·보존 개수만 사용자 설정으로 제공한다. 구현은 진행하지 않았다.

### RF-011 서비스 종료 및 장애 재시작 정책 확정

- 정상 종료 대기 30초, 초과 시 원인 기록 후 강제 종료로 확정했다. 사용자 Stop 후 자동 재시작하지 않는다.
- 비정상 종료는 5초 간격 최대 3회 재시작하고 30분 연속 프로세스 실행 시 횟수를 초기화한다.
- Restart API는 장애 횟수에서 제외하며 서비스 Stop과 경합하면 Stop을 우선한다. Bus Fault/초기화 실패 중 프로세스가 살아 있으면 재시작하지 않는다.
- RF-011 문서에 반영했다. 코드 구현과 서비스 설치는 수행하지 않았다.

### RF-011 콘솔 출력 정책 정리

- 기능별 설정으로 활성화된 로그는 콘솔 실행 시 항상 출력하며 별도 CONSOLE_ENABLED 설정은 두지 않기로 확정했다.
- 파일 기록만 추가 옵션으로 제공하고 활성화 시 콘솔/파일에 함께 기록한다. 서비스는 콘솔 창 없이 파일에 기록한다.
- RF-011 문서의 기존 콘솔/file 개별 enable 문구를 수정했다. 구현은 진행하지 않았다.

### RF-011 서비스 및 파일 로그 기본 정책 확정

- 사용자 동의에 따라 콘솔/서비스 동일 설정, 선택적 서비스 설치, 부팅 자동 시작 기본값과 정상 종료/비정상 재시작 경계를 기록했다.
- 비동기 파일 로그, 크기 기준 rotation(10 MB/이전 10개), 기동 시 파일 열기 실패 처리와 운전 중 쓰기 실패 시 운전 유지 정책을 확정했다.
- queue 포화 시 오래된 로그부터 버리고 유실 개수를 알린다. 설정 키·서비스 도구·수치 등 세부 사항은 후속 논의 대상으로 남겼다.
- 문서만 변경했으며 코드 구현과 서비스 설치는 수행하지 않았다.

### RF-017 사용자 수동 확인 및 완료

- 사용자가 CLI history/revision 확인과 Factory Reset 정상 동작을 확인했다.
- 기존 단위/Mock 607개 및 집중/TCP 23개 검증 결과와 함께 RF-017 1차 범위를 complete로 변경했다.
- 실제 패키지 재빌드/실행은 확인되지 않았으므로 RF-006의 배포 통합 검증 항목에 명시했다.
- 남은 작업을 확인하고 다음 후보 RF-011의 현재 로그/서비스 구현을 점검했다. Windows 서비스 관리 도구는 없고 RuntimeLogger는 stdout handler를 사용한다. 구현 전 실행/로그 정책을 먼저 확정한다.

### RF-017 리뷰 지적 2건 수정 및 재리뷰

- 기존 빈 DB를 신규 파일로 취급하던 문제와 snapshot 이력이 있는데 활성 revision 연결이 없으면 기본값을 사용하던 문제를 수정했다.
- 손상 데이터로 복원/재저장을 진행하지 않으며 기존 파일과 이력은 보존한다. 정상 최초 생성과 신규 storage_id 동작은 유지한다.
- 회귀 테스트 4개 추가. 단위/Mock 607개 및 RF-017 집중/TCP 23개 통과(중복 포함).
- 재리뷰 범위에서 추가 수정 사항을 발견하지 못했다. 수동/배포 패키지 검증은 대기 상태로 유지한다. 커밋/푸쉬는 수행하지 않았다.

### RF-017 비동기 저장 1차 구현

- 사용자 결정에 따라 전용 worker에서 SQLite 저장을 처리한다. PDO/Model_Update는 immutable snapshot 전달과 완료 확인만 수행한다.
- 가상 CMMT-AS/ST의 명시적 20개 OD 저장·복원, 동일 값 저장 시 revision 유지, 실패 시 원자성, Factory Reset/이력 CLI를 구현했다.
- 가상축 param_save 응답을 commit까지 보류하며 request_id를 유지한다. 실장비 저장 경로는 기존대로 유지한다.
- 저장소 OS 잠금은 Bus reconnect 동안 유지하고 서버 최종 종료 시 해제한다. CLI 조회는 실행 중에도 가능하고 Factory Reset은 저장소 사용 중 거부한다.
- 단위/Mock 회귀 603개 통과. 별도 실제 TCP Mock 시험 1개 통과: 0.5초 저장 지연 중 다른 client 상태 조회/연결 유지 및 재기동 후 복원 확인.
- Node-RED 테스트와 실장비 조작은 수행하지 않았다. 사용자 수동 확인과 실제 배포 패키지 빌드/실행은 남아 있어 RF-017 상태는 in_progress로 유지한다.
- 설계 문서 커밋은 4359e7b이며 이후 구현 변경은 아직 커밋/푸쉬하지 않았다.

### RF-017 설계 커밋 및 구현 전 저장 경로 확인

- 설계/대기 상태 문서를 4359e7b로 커밋했다. 푸쉬는 요청되지 않아 수행하지 않았다.
- SDO write와 PDO 교환 모두 동기 Model_Update 경로를 사용하여 DB 저장 연결 시 루프 지연이 발생하는 구조를 확인했다.
- 사전 합의한 재논의 조건에 해당하여 저장 방식 결정을 요청했고, 사용자가 비동기 저장으로 확정하여 구현을 진행했다.

### RF-017 1차 범위 및 CMMT 저장 목록 확정

- 공통 저장소·CLI 및 가상 CMMT 20개 Non-PDO 설정 OD를 1차 범위로 확정했다.
- Profile velocity 0x6081은 저장/복원에서 제외한다. CPX는 후속, AP/IOL은 RF-013 재개 시 연결한다.
- Factory Reset 후 현재 선택된 non_pdo_configuration preset을 사용하고 자동 snapshot을 생성하지 않는다.
- 상세 OD 표와 완료 조건, 결정 기록 및 작업 목록을 정합화했다. 구현은 아직 시작하지 않았다.

### RF-017 storage_id 설정 문법 확정

- 메인 설정 MOTION_SERVER_VIRTUAL_DEVICE_STORAGE_IDS에 BUS slave index와 storage_id 매핑을 지정한다.
- ID 문자 규칙과 중복/존재하지 않는 slave 검증을 확정하고 BUS 문법은 유지한다.
- 코드 구현 없이 관련 문서에 반영했다.

### RF-017 실행 중 이력 조회 허용

- list/history/show를 서버 실행 중 읽기 전용으로 허용하고 commit 완료된 데이터만 조회하도록 확정했다.
- Factory Reset의 서버 종료 조건은 유지한다. storage_id 설정 문법은 다음 논의 대상이다.

### RF-017 가상장치 저장 설정 및 CLI 범위 확정

- 설정명을 MOTION_SERVER_VIRTUAL_DEVICE_PARAMETER_STORE_ENABLED/PATH로 확정했다. 기본 비활성화이며 실장비에는 적용하지 않는다.
- Factory Reset은 서버 종료 후 CLI로 수행하고 다음 기동에 기본값을 적용한다.
- CLI list/history/show/factory-reset과 --json, 이력 자동 삭제 없음으로 확정했다. export/import·diff·과거 revision 복원은 1차 제외다.
- 문서만 수정했으며 코드·설정 파일은 아직 변경하지 않았다.

### RF-017 저장·복원·초기화 정책 확정

- storage_id 명시, 인스턴스별 SQLite 파일 경로 지정, 동일 값 재저장 시 revision 미생성을 반영했다.
- 전체 검증 후 복원, 동기 저장 우선 및 주기 영향 검토, 저장 실패 시 이전 저장본/현재값 유지 정책을 기록했다.
- 초기화는 별도 관리 도구의 Factory Reset 하나로 통일하고 과거 이력은 유지한다.
- 관리 도구 실행 조건, export/import·조회 범위 등 미결정 사항을 분리했다. 코드 구현은 하지 않았다.

### RF-017 저장 책임 경계 확정 및 구조 초안

- profile은 저장 대상, 가상장치 모델은 저장 시점, Persistent Store는 저장·이력·조회, 초기화는 복원을 담당한다.
- 모든 장치에 Save-only 규칙을 강제하던 계약을 대체했다. CPX 세부 동작은 장치 구현 단계에서 다룬다.
- 장치 식별·snapshot·parameter value와 SQLite transaction 구조는 미확정 초안으로 RF-017에 기록했다.
- 코드 변경과 실장비 조작은 수행하지 않았다.

### RF-017 실장비 snapshot 제외

- 실장비 snapshot 저장·백업·변경 이력 관리를 외부 애플리케이션 범위로 확정했다.
- RF-017의 영구 저장·이력·복원 대상을 가상장치로 한정하고 상세 명세, 작업 목록, 결정 기록을 갱신했다.
- 기존 실장비 파라미터 접근·runtime cache·장치 내부 저장 기능은 변경하지 않았다.

### RF-017 파라미터 이전 책임 경계 확정

- 가상장치는 실장치와 같은 OD 구조를 기반으로 파라미터를 관리한다.
- 가상/실장비 간 파라미터 이전은 외부 애플리케이션 구현 범위로 확정하고 RF-017에서 제외했다.
- RF-017은 영구 저장·변경 이력·가상장치 복원을 유지한다. 작업 목록, 결정 기록 및 TD-025 참조를 정합화했다.

### RF-013 대기 전환

- 사용자 결정에 따라 RF-013을 `pending`으로 변경했다. 재개 시점은 미정이다.
- 기존 구현 범위와 완료 조건은 유지하며 사용자 요청 시 재개한다.

### 새 Windows/Linux 환경 인수 대기

- 사용자 결정으로 RF-006/RF-010을 `pending`으로 변경했다.
- 새 Windows/Linux 환경 인수는 DT Demo 제작 시 함께 검증한다.
- 완료된 자동 검증·매뉴얼 렌더 결과와 남은 인수 조건은 유지했다.

### RF-010 DOCX/PDF 제작 및 렌더 검증

- 최신 Markdown을 바탕으로 사용자/설치 매뉴얼 DOCX·PDF Rev. 2.0을 제작했다.
- 각 3페이지, 총 6페이지를 렌더링하여 한글 글꼴, 코드 예시, 페이지 분할을 확인했다.
  제목 테두리와 글꼴 불일치를 수정했고 원문/DOCX/PDF 텍스트 일치 및 PDF 글꼴 포함을 검증했다.
- `scripts/build_manuals.py`를 추가하고 Windows 패키지에 MD/DOCX/PDF를 포함하도록 변경했다.
  기존 시험 패키지의 문서만 갱신한 구성 검사: 3,832개 파일, 오류 0개.
  API 문서 검사: 명령 57개, JSON 예제 59개, 오류 0개.
- EXE 재빌드, 새 Windows/Linux 환경 인수, 실장비 및 Node-RED 시험은 수행하지 않았다.
  RF-010의 새 환경 문서 인수와 RF-006의 배포 최종 인수는 미완료로 유지한다.

### 원격 CI 실패 수정·재검증 및 Windows 지원 범위 확정

- Tk 순환 객체가 통신 worker에서 수거되는 시험 간 간섭을 제거하고 메인 스레드에서 정리했다.
- Mock Homing 준비의 모드 복원 대기를 추가하고 기능 회귀 fixture cycle을 2ms로 설정했다.
  준비 실패 로그도 보강했다. 제품 heartbeat timeout은 유지했다.
- TCP_NODELAY 가설 검증 변경은 효과가 충분하지 않아 원복했다. 최종 제품 코드 변경은 없다.
- `f169be3`의 GitHub CI 45327417682: Windows/Ubuntu × Python 3.12/3.14 모두 성공, 각 598개 실행.
  Linux의 플랫폼 skip 3개는 기존과 동일하다. TD-010 complete, RF-006 실제 배포 인수는 별도 유지.
- DEC-057: Windows에서 CSP 등 동기 제어 공식 미지원, 주기 성능 검증 제외.
  API·PP 시퀀스·I/O·GUI·실패 대응 기능 회귀는 유지한다. 매뉴얼과 배포/시험 문서에 반영했다.
- Node-RED 시험과 실장비 조작은 하지 않았다.

### 커밋·푸쉬 및 원격 CI 검증

- `d4d3fdf`를 main에 커밋·푸쉬하고 GitHub Actions run 45324527718의 네 job 종료를 확인했다.
- Ubuntu/Python 3.12 성공. Ubuntu/3.14, Windows/3.12 및 3.14 실패로 전체 CI는 실패다.
- Mock homing 준비 중 heartbeat timeout, GUI Jog 대기 및 손실 시험 worker 종료 실패를 기록했다.
  Tk 객체 정리의 스레드 오류도 관찰됐으며 근본 원인은 추가 재현이 필요하다.
- TD-010은 in_progress 유지. timeout 완화·테스트 제외·실장비 조작·Node-RED 테스트는 하지 않았다.
- 상세: [배포 준비 검증 결과](validation/2026-11-24-release-readiness.md).

### TD-009 RF-010 문서 정합성 및 TD-010 RF-006 검증 체계 정리

- 공개 API 57개와 JSON 예제 59개를 Schema/registry 기반으로 검증하도록 만들었다.
  legacy response·숫자 문자열·axis status·AP module 번호·PDO 정책과 실행 안내를 수정했다.
- 사용자/설치 매뉴얼 Markdown 2.0을 작성하고 오래된 Word 1.0의 배포를 중단했다.
  최신 Markdown/API/인수 안내를 package Manual에 포함한다. 원본 DOCX는 이력으로 보존한다.
- unit/integration profile, 개별 실패·시간 JSON 보고서와 Windows/Linux CI matrix를 추가했다.
  test import/reload 간섭 및 Windows 일시 log handle 잠금의 정리 문제를 수정했다.
- 실제 장치 status만 조회하는 명시적 hardware profile을 분리했다. 이번에는 실행하지 않았다.
- 신규 venv 및 로컬 .env 없는 소스 복사본에서 최종 598개 테스트 통과(55.42초).
- 별도 검증 경로에 Windows EXE 4종 빌드, 3828개 artifact manifest 및 패키지 mock TCP 이동 시험 통과.
  Npcap installer와 로컬 운영 설정은 제외했다. build의 PySOEM 누락 방지도 추가했다.
- TD-009 complete. TD-010은 원격 CI 실행, RF-010은 DOCX/PDF 렌더와 신규 설치,
  RF-006은 새 Windows/Linux PC 및 실장비 인수가 남아 in_progress로 기록했다.
- Node-RED 실행 시험·실장비 제어·운영 서버 재시작·커밋/푸쉬는 하지 않았다.
- 상세: [배포 준비 검증 결과](validation/2026-11-24-release-readiness.md).

### TD-041 재평가: 초기 연결 화면의 제어권·Bus Reconnect만 유지

- 사용자 요청에 따라 이전 Bus Fault Reset 관련 변경과 초기 화면의 추가 Reset/Restart 버튼을 원복했다.
  client.py, diagnosis.py, ui_builders/panel_layout.py는 기존 커밋 상태로 복원했다.
- 최종 제품 변경은 control_panel.py의 초기 연결 화면에 명시적 제어권 요청/해제와
  Bus Reconnect 및 결과 표시를 제공하는 부분으로 한정했다. 축 UI 생성 경계는 유지한다.
- 기존 Bus Fault Reset 전용 신규 테스트를 삭제하고 초기 화면 테스트를 최종 범위로 축소했다.
  실제 숨김 Tk 버튼 및 기존 Panel/응답/Fault Reset 회귀 테스트 41개 통과.
- TD-041 제목·범위·완료 조건을 정정하고 상세 문서를 TD-041-axis-panel-bootstrap-recovery.md로 변경했다.
- 실장비 명령, 커밋/푸쉬는 수행하지 않았다.

### TD-035 Windows 포트 독점 수정 및 실제 재시험 완료

- `motion_server/app/listener.py`에 Windows SO_EXCLUSIVEADDRUSE를 적용했다.
  다른 플랫폼의 기존 재사용 옵션과 공통 오류/자원 정리 경계는 유지했다.
- `tests/test_listener_startup.py`에 실제 중복 bind 거부·다른 포트 허용·종료 후 재기동 및
  Windows REUSEADDR 경쟁 socket 차단 검증을 추가했다. 관련 테스트 56개 통과.
- 실장비 서버가 사용 중인 15000에 mock 서버를 재기동하여 bind/WinError 10048,
  종료 코드 1, traceback 및 listening 진입 없음 확인. 기존 PID 29500 listener 유지 확인.
- DEC-055와 TD-035 상세/목록을 갱신하고 complete로 처리했다. 기존 실장비 서버는 재시작하지 않았다.
  Node-RED 시험, 패키지 빌드 및 커밋/푸쉬는 수행하지 않았다.

### TD-035 실제 포트 중복 시험 및 재개

- 실장비 서버가 15000 포트를 사용 중인 상태에서 별도 mock 서버를 같은 포트로 기동했다.
- 예상한 bind 실패 대신 mock도 listening에 진입했다. 45초 후 시험용 프로세스만 종료하고
  기존 실장비 서버 PID 29500의 listener 유지를 확인했다.
- Windows SO_REUSEADDR의 중복 bind 허용 동작을 확인했다. TD-035를 in_progress로 재개하고
  Windows 독점 bind 정책 및 실제 중복 기동 검증을 보완사항으로 기록했다. 제품 코드는 변경하지 않았다.

### 복구 중 TCP 단절 허용 및 실장비 시험 기록

- DEC-056: 동기 recovery 중 Heartbeat 지연에 따른 client 연결 단절을 허용한다.
  listener는 유지하며 기존 owner 연결 종료 안전 처리 및 authority 회수 정책을 적용한다.
  재연결 후 상태를 조회하고 authority는 명시적으로 요청한다. 복구/이전 motion의 자동 재전송은 하지 않는다.
- 6 slave(5축 + CPX)에서 케이블 분리 기동 시 traceback 없이 discovery result=-1 상세 로그,
  degraded TCP 서비스 및 Axis Panel의 초기화 Fault 표시를 확인했다.
- 케이블 연결 후 reconnect 1회 요청 중 Heartbeat timeout으로 직접 응답은 받지 못했지만,
  새 연결의 상태 조회에서 initialized=true, runtime normal, bus connected, WKC 18/18,
  server/bus diagnostic normal을 확인했다. 연결 단절 자체를 복구 실패로 판정하지 않았다.
- RF-005, TD-039, API 안내 및 Remaining Tasks를 정합화했다. 상세 증거는 TD-039/RF-005에 기록했다.
- 이번 추가 작업은 문서만 변경했다. TD-035 실장비 포트 오류 시험, motion/enable/fault-reset 및
  Node-RED 시험은 수행하지 않았다.

### TD-035 구현 및 TD-039 재검증 완료

- TCP listener 준비 구간의 OS 오류를 공통 helper에서 분류하고 Application 경계에서 상세 원인과
  종료 코드 1로 처리했다. Python/Windows package 진입점의 종료 코드 전파도 반영했다.
- 정상/degraded/configuration-error에서 socket/runtime 정리를 검증하고, 예상 밖 오류와 loop 오류는
  기존 진단을 유지한다. 포트나 OS 설정은 변경하지 않았다.
- TD-039는 2026-10-20 구현이 이미 존재하여 재검증 후 목록/상세 문서의 상태를 complete로 정리했다.
- 변경/생성: `motion_server/app/listener.py`, `motion_server/application.py`, `motion_server/server.py`,
  `motion_server/__main__.py`, `packaging/windows_motion_server.py`, `tests/test_listener_startup.py`,
  TD-035/039 상세 문서, Remaining Tasks, DEC-055와 작업 기록.
- 관련 unittest 54개와 `git diff --check` 통과. 실장비·Node-RED 시험 및 패키지 빌드는 수행하지 않았다.

### Control Panel 공통 protocol 모듈 이관

- DEC-054에 따라 `motion_server_client`의 3개 Python 파일을 `control_panel/common/protocol`로 이동하고
  `control_panel/common/__init__.py`를 추가했다. 기존 소스·캐시 및 최상위 폴더를 삭제했다.
- Axis/IO Panel import, response contract 테스트와 정적 검사 대상, Axis/IO PyInstaller spec을 새 경로로 정리했다.
- README, RF-002, TD-005/037의 모듈 경로를 갱신했다. 통신 동작과 reference Python client 구현은 유지했다.
- 검증: client response contract, Control Panel feedback, error contract static 테스트 33개 통과.
  Axis/IO Panel client import 성공, 활성 코드·패키징·테스트의 기존 import 참조 없음,
  기존 폴더 부재 및 `git diff --check` 확인. 실제 실행 파일 패키지 빌드는 수행하지 않았다.

### ROS/MoveIt 코드 제거

- 후속 요청에 따라 `ros/`, `ros_moveit/`, `scripts/ros/`, `docker/ros/`,
  `docker/ros_bridge/`, `docker/ros_control_panel/`, `docker/ros_moveit/`의 추적 파일 28개를 삭제했다.
- `.env.example`과 로컬 `.env`의 ROS 전용 설정, Motion Server Compose의 ROS 로그 환경변수,
  정적 검사 대상·예외 목록, README 실행 안내·폴더 목록을 정리했다.
  공통 Panel의 `MOTION_SERVER_HOST`와 Motion Server 자체 trajectory는 유지했다.
- 검증: error contract static, typed configuration, application 테스트 31개 통과.
  활성 소스/스크립트/배포/테스트에서 ROS·MoveIt 참조 검색 결과 없음. `git diff --check` 통과.
- 자동 승인 정책이 셸 삭제를 차단하여 `.pyc` 캐시 5개와 빈 디렉터리의 물리적 정리는 남았다.
  소스 파일 삭제는 파일별 patch로 완료했다. 커밋/푸쉬는 수행하지 않았다.

### ROS/MoveIt 프로젝트 범위 제외

- DEC-053에 ROS/ROS2 및 MoveIt 개발·이관·배포·검증 제외를 기록했다.
- RF-008을 `out_of_scope`로 변경하고 RF-009에서 ROS 연동 요구를 제외했다.
  Motion Server 자체 Trajectory Controller는 범위에 유지한다.
- README/문서 안내 및 AGENTS.md에 범위를 반영했다. 과거 이력과 기존 코드는 보존했다.
- 문서 변경으로 실행 테스트는 수행하지 않았다.

## 2026-10-28

### 개별 축 Drive Fault 공통 대응

- DEC-052와 RF-005에 개별 축 Fault 대응 및 다축 연계 처리 제외 범위를 기록했다.
- Fault 최초 검출 시 해당 축 Controlword=0x0007, 위치 hold/위치 생성기 초기화,
  내부 속도 및 매핑된 속도 PDO 0 설정, Jog/Homing 이전 모드 RxPDO 복원을 구현했다.
- Fault가 유지되는 동안 중복 초기화하지 않으며 해제 후 재발하면 다시 처리한다.
  Fault 취소 축을 Homing/trajectory 후속 완료 처리에서 제외하여 이전 명령 재적용을 막았다.
  다른 참여 축의 제어워드와 목표는 변경하지 않는다.
- 취소 후 늦게 도착한 Jog Stop이 복원 모드를 PP로 바꾸지 않도록 보완했다.
- 검증: Drive Fault/Jog/Stop, Bus recovery/staged initialization, runtime fault reset/diagnostic,
  diagnostic serialization, authority release, API schema unittest 84개 통과. `git diff --check` 통과.
- 변경/생성: `control/axis_operations.py`, `app/state.py`, `server.py`,
  `handlers/command/{jog,homing,trajectory}.py`, `api/encoder.py` (모두 `motion_server/` 아래),
  `tests/test_drive_fault_response.py`, `docs/decisions.md`, RF-005 상세 문서와 이 작업 기록.
- 실축 조작, 서버 재기동 및 Node-RED 테스트는 수행하지 않았다.

### Jog 모드 전환의 중복 SDO 쓰기 제거

- DEC-051에 따라 Jog 진입과 종료 후 이전 모드 복원에서 0x6060:00 SDO 쓰기를 제거했다.
  Jog handler 내부 helper에서 필수 PDO 필드를 검증하고 RxPDO 값을 변경한 뒤 기존 5회 교환을 수행한다.
- 초기화/Bus 복구 및 Jog 외 공통 모드 설정은 변경하지 않았다. API/capability, timeout,
  모드 표시값 대기나 SDO fallback은 추가하지 않았다.
- 변경 파일: `motion_server/handlers/command/jog.py`, `tests/test_jog_mode_transition.py`,
  `docs/decisions.md`, `docs/motion_server_api_basic.md`, `docs/worklog.md`.
- 검증: Jog entry/PP·PV·CSP 복원, 반복 Jog와 매핑 누락 거부, Stop, Bus recovery,
  staged initialization unittest 총 30개 통과. SDO 호출 없이 PDO 모드 값이 전송되는 것을 확인했다.
- 실축 조작과 Node-RED 테스트는 수행하지 않았다.

## 2026-10-27

### Basic mode의 불필요한 CSP interpolation SDO 초기화 제거

- 시작과 복구 경로가 모든 축에 무조건 CSP interpolation을 쓰던 문제를 수정했다.
- server mode를 초기화 단계에 명시적으로 전달하고 Basic에서는 해당 SDO 단계를 생략한다.
  초기화 실패 후 재시도, bus reconnect와 axis restart의 공통 복구 경로에도 같은 조건을 적용했다.
- Advanced는 PP/PV 시작에서도 이후 CSP 전환용 설정을 유지한다. 기존 profile mode 정의와
  CSP 필수 RxPDO 필드(velocity offset 설정 포함)로 축별 대상을 제한한다.
  실제 firmware의 OD 지원 자동 조회나 새 capability/환경변수는 추가하지 않았다.
- 검증: device instance motion config, staged initialization, initialization lifecycle,
  bus recovery, recovery refresh, PDO transport parity, axis status/runtime logging,
  typed configuration, startup logging, EtherCAT state transition logging과 error contract static의
  unittest 91개 통과. `git diff --check` 통과. Node-RED 테스트는 실행하지 않았다.
- DEC-032/TD-022 로그 분리, `.env`, Reference 및 device/emct 사용자 파일은 수정하지 않았다.
  서버 재시작과 실장치 SDO 검증은 수행하지 않았다.

## 2026-10-26

### 2026-10-26 상태 이벤트와 주기 축 로그 분리

- `MOTION_SERVER_STATUS_LOGS`는 client 연결/해제, 권한 변경, 축 enable/stop/homing 등 기존 상태 이벤트를 제어한다.
- 신규 선택 옵션 `MOTION_SERVER_AXIS_STATUS_LOGS`는 반복되는 `Axis status: WKC=...` 출력만 제어하며 기본값은 `0`이다. 기존 상태 이벤트 옵션을 따라가는 fallback은 없다.
- `MOTION_SERVER_AXIS_STATUS_LOG_PERIOD`는 축 로그 주기에만 적용한다. 축 로그를 켰을 때만 양수여야 한다.
- startup/listening 및 warning/error 출력 정책은 변경하지 않는다. EtherCAT cycle statistics도 기존 별도 옵션을 유지한다.
- 구현은 typed logging 설정, 주기 출력 조건, Compose 전달 및 실행 안내에 한정한다. 새로운 runtime method나 장치 capability는 요구하지 않는다.
- 검증: 두 스위치의 네 조합, 옵션 생략 기본값, 잘못된 옵션 거부, 주기 제한, 축 로그가 꺼졌을 때 장치 내부 데이터 접근 불필요를 확인했다. 관련 unittest 44개 통과.

## 2026-10-20

### TD-040 32 bit DC Clock Rollover 연속 시간 보정 완료

- PLC와 Motion Server의 2 ms CSP capture 비교에서 기준 CMMT slave의 32 bit DC 시각이
  rollover할 때 raw modulo 기반 scheduling 위상이 바뀌는 경로를 확인하고 수정했다.
  velocity offset 활성화와 초기화 후 PP mode는 사용자 의도에 따른 조건으로 유지했다.
- 기준 slave의 ESC feature register로 32/64 bit 폭을 판별하고, startup/cyclic 수신에서
  32 bit 시각을 연속 누적하도록 구현했다. getter, 송신 시각 추정과 phase lock이 같은 시각을 사용한다.
- 정상 rollover에서는 초기화하지 않고 close/connect/DC 재구성 시 누적 기준을 초기화한다.
  bus 복구 후 phase-lock 적분/보정값을 초기화하고 긴 수신 공백이나 큰 시각 불연속은 기존
  통신 오류 및 명시적 reconnect 경로로 전달한다.
- 캡처의 `4293473308 → 505822`가 `1,999,810 ns`로 이어지는 것과 1/2/4 ms 각각
  12,000 cycle의 rollover에서 위상/송신 deadline이 유지되는 것을 검증했다.
- 전용 13개를 포함한 관련 unittest 80개가 통과했다. 마지막 timing field 초기화 보완 후
  전용 13개 재검증 및 `git diff --check`도 통과했다. 기존 DC startup의 오류 경계 두 곳을
  정적 검사 승인 목록에 동기화했다.
- [TD-040](tasks/td/TD-040-dc-clock-rollover-continuity.md)에 원인, 구현 경계, 검증과 후속 확인을
  정리하고 TD-018 및 Remaining Tasks에서 연결했다.
- 실장비 구동, Node-RED 시험과 배포는 수행하지 않았다. 실제 소음 해소 여부와 rollover
  전후의 주기 안정성은 수정 버전의 실장비 재캡처로 확인해야 한다.

## 2026-09-22

### TD-039 EtherCAT Slave 탐색 실패 traceback 노출 등록

- `Expected 3 EtherCAT slaves, found -1`의 일반 RuntimeError 생성 및 initialization logger의 traceback 출력 경로를 확인했다.
- 음수 탐색 결과/장치 수 부족 분류, 상세 원인 보존과 degraded/recovery 유지 조건을 TD-039로 등록했다.
- 서버 다운 여부나 실제 통신 실패 원인은 해당 로그만으로 단정하지 않았다.
- 제품 코드/설정 변경, 장치 접근, 테스트 및 커밋/푸시는 수행하지 않았다.

## 2026-09-21

### TD-036/037/038 완료 및 RF-018 1차 구현

- Stop을 Enabled 상태와 분리해 Disabled PV Axis의 target velocity와 내부 command도 0으로 만들고,
  Disabled controlword는 유지하도록 구현했다. PP/CSP/Jog와 혼합 Axis `PartialFailure`를 함께 검증했다.
- explicit authority release를 비동기 pending 상태로 바꾸고 전체 Axis Standstill 뒤에만 correlated response와
  authority 해제를 완료한다. 2초 timeout/Stop 실패 fallback과 owner disconnect 전체 Axis Quick Stop을
  공통 경로로 구현하고 Diagnostic을 추가했다.
- 모든 TCP 연결에 50 ms challenge/200 ms timeout의 `uint32` 왕복 Heartbeat를 적용했다. Python reference
  client, Axis/IO Panel, ROS bridge와 Node-RED client를 함께 전환했다. Node-RED 테스트는 사용자 지침에 따라
  실행하지 않았다.
- `control_panel/gamepad_control_panel`에 pygame-ce joystick adapter, name/GUID mapping, strict 설정, Multi/Single
  velocity 상태기계와 Tkinter GUI를 구현했다. Python wheel과 SDL 포함 Windows PyInstaller artifact 빌드는
  성공했다.
- Windows 기본 Python에 pygame-ce 2.5.8을 설치한 뒤 SDL에서 연결된 DualSense의 name/GUID와
  6 axes, 17 buttons, 0 hats를 확인했다. 실제 joystick을 열어 stick/button/D-pad 중립 입력까지 읽었고,
  전체 물리 입력 mapping과 실장비 운전 검증은 남겼다. RF-018은 이 수동 검증 때문에 진행 중이다.
- Node-RED 항목을 제외한 전체 Python 회귀 테스트 496개를 실행해 모두 통과했고, `git diff --check`로
  whitespace 오류가 없음을 확인했다. Node-RED 테스트는 저장소 지침에 따라 실행하지 않았다.
- Axis/IO Panel과 같은 Windows 진입점인 `scripts/windows/gamepad.ps1`을 추가했다. 공통 Windows 패키지
  빌드에도 Gamepad Pendant와 검토용 `config.example.json`을 `Tools/gamepad_control_panel`로 포함하도록 통합했다.
- `gamepad.ps1`의 기본 `config.json`이 없는 첫 실행에서는 example을 자동 복사하고 검토 경고를 표시하도록
  보완했다. 명시적으로 지정한 잘못된 `-Config` 경로는 계속 오류로 처리한다.
- Windows SDL의 실제 DualSense mapping을 확인해 L1/Options/Create/Touchpad와 D-pad button 번호를
  example 및 로컬 설정에 반영했다. hat이 없는 controller는 네 D-pad button으로 방향값을 합성한다.
- input thread 초기화 직후의 빈 snapshot이 남긴 `Gamepad is not connected` 문구가 실제 연결 뒤에도
  유지되는 UI 문제를 수정했다. 초기화 중에는 오류를 만들지 않고 실제 input 오류는 복구 시 해제한다.
- 로컬 Mock bus에 누락된 rotary Axis 3을 추가하고 CPX I/O를 slave 4로 이동해 Gamepad의 X/Y/Z/R 구성과
  맞췄다. server 재접속 또는 axis contract 재검증 성공 후 과거 topology 오류가 남지 않도록 수정했다.
- Single-axis mode는 PV `move_vel`이 아니라 선택 Axis의 slow `jog_start`/`jog_stop`을 사용하도록 수정했다.
  Multi-axis arming에서만 mapped axes를 PV로 전환한 뒤 동시 `move_vel`을 보내도록 두 경로를 분리했다.
- 로컬 Axis 1의 `profile_position_basic` PDO에는 `target_velocity`가 없어 Multi PV 전환이 실패함을 확인하고
  `motion_server_default`로 맞췄다. Mock 서버에서 Single Jog 전체 순서와 Multi 4축 PV/zero-velocity 순서를
  각각 실제 TCP 명령으로 검증했다.
- Single Jog의 positive/negative 방향을 기존 구현과 반대로 바꿨다. Gamepad 구현 전체를
  `reference_clients`에서 `control_panel/gamepad_control_panel`로 이동하고 실행, 패키징과 문서 경로를 갱신했다.
- 실제 SDL mapping에서 남아 있던 DualSense Cross(button 0)를 Single-axis 전용 Homing으로 매핑했다.
  Armed·stick 중립·모든 Axis Standstill에서 선택 축 Homing을 시작하고, 상태 조회로 완료될 때까지 Jog를
  억제한다. Multi mode에서는 거부하며 Homing 중 L1 release는 즉시 Disable/Quick Stop한다.
- Single Jog에서 Multi mode의 role별 `invert`를 다시 적용해 Y/Z 방향만 뒤집히던 문제를 수정했다.
  모든 선택 축은 Left Stick Y 원시 입력에 대해 같은 Jog direction을 사용하며 Multi velocity 방향 설정은
  변경하지 않았다.
- Enable/Deadman 입력을 고정 L1 button에서 `config.json`의 명명된 control 참조로 분리했다. DualSense
  profile은 L1/R1/L3/R3 button 9/10/7/8과 L2/R2 trigger axis 4/5를 모두 명시했다. 기능 할당인
  `enable_input`은 물리 입력 정의와 분리해 루트의 axis/invert 영역으로 옮기고, 기본 Enable control은
  L2, threshold 0.5 이상으로 설정했다.
- SDL axis/button 번호는 운전 설정값이 아니므로 `config.json`에서 제거하고 별도
  `device_profiles.json`의 `dualsense_windows` profile로 이동했다. 운전 설정은 device name/GUID와 profile
  이름만 선택하며 Windows package에는 profile catalog를 EXE 내부와 외부 도구 폴더에 함께 포함한다.
- Single Homing의 Cross 고정을 제거하고 루트 `homing_input.control` 기능 할당을 추가했다. 기본값은
  Cross이며 L3 같은 profile 내 미사용 digital button으로 변경할 수 있고 Enable/기존 동작과의 충돌은
  설정 로드 단계에서 거부한다.
- 기존 `axes: role -> integer`의 의미가 불분명했던 구성을 `server.axes: role -> server Axis index`와
  루트 `axes: role -> logical stick name`으로 분리했다. Multi velocity 입력의 기존 하드코딩을 제거하고 설정된
  logical stick 할당을 사용하며 중복 입력은 설정 로드에서 거부한다.
- Gamepad `max_velocity`는 server `motion_limits`와 중복되므로 설정에서 제거했다. Multi velocity는
  server가 제공한 axis별 최대 속도에 Gamepad `speed_scale`과 stick 값을 적용하며, limit 누락이나 잘못된
  값은 arming 단계에서 거부한다.
- Enable, authority request/release, Fault Reset, Stop, all-Axis Stop, mode 전환, Homing, speed
  up/down과 previous/next Axis를 루트 `actions`의 logical control 할당으로 통합했다. Enable 항목은 analog
  threshold를 함께 가지며, D-pad도 virtual digital control로 정규화해 다른 button으로 교체할 수 있다.
- 별도 Disable action은 Enable/Deadman release의 즉시 Disable/Quick Stop과 중복되므로 제거했다. 기본
  Circle은 기능이 할당되지 않은 사용 가능 button으로 남겼다.

### 모든 TCP Client 왕복 Heartbeat 계약 확정

- Motion Server가 client 종류를 구분하지 않는 점에 맞춰 gamepad 전용이 아닌 모든 TCP client 공통
  Heartbeat로 결정했다.
- server의 증가 sequence `N`에 client가 `N + 1`로 응답하며, 기본 50 ms 주기와 200 ms timeout에서
  stale/duplicate 응답을 생존 증거로 인정하지 않는 계약을 DEC-049와 TD-037에 기록했다.
- 모든 client의 Heartbeat와 연결 종료를 확인하되 motion 안전 대응은 command authority owner 연결이
  종료될 때만 수행하도록 범위를 정했다. owner는 Heartbeat timeout, EOF, reset과 송수신 오류 모두에서
  모든 Axis motion target 제거, 즉시 Disable/Quick Stop, authority 회수와 TCP session 종료를 수행한다.
  non-owner 연결 종료는 Axis와 다른 client의 authority에 영향을 주지 않는다.
- 현재 `close_client()`는 owner 연결 종료 시 authority만 해제하고 velocity target이나 Axis 상태를
  변경하지 않으므로 동작 중 PV 명령이 유지될 수 있음을 TD-037의 구현 대상 결함으로 기록했다.
- explicit `system/authority/release`도 현재 authority만 해제하는 문제를 확인했다. explicit release와
  owner 연결 종료 모두에서 PV/PP/CSP, trajectory, Jog와 Homing을 포함한 모든 Axis motion을 종료하도록
  DEC-050과 TD-038을 등록했다. 정상 explicit release는 전체 Axis Stop 후 Enabled 상태를 유지하고,
  Feedback에서 모든 Axis Standstill을 확인한 뒤 authority를 해제한다. 비정상 owner 연결 종료와 정상
  release의 Stop 실패 fallback에서 전체 Axis Disable/Quick Stop을 적용하도록 구분했다.
- 정상 release의 Standstill 대기 timeout은 2초로 확정했다. Stop 일부 실패나 timeout에서는 전체 Axis
  Disable/Quick Stop으로 fallback하고, fallback 성공 시 authority를 해제하며 원인을 response/Diagnostic에
  남긴다. fallback도 일부 실패하면 authority를 유지하여 새 client의 authority 획득을 막는다.
- 공통 client library, Axis/IO Control Panel과 모든 공식 adapter를 server와 같은 변경 단위에서 전환하도록
  TD-037 완료 조건에 포함했다.
- DualSense와 gamepad client 사이의 USB/Bluetooth 단절 및 input-loop freshness 감시는 RF-018 1차
  범위에서 제외했다. 구현과 테스트는 수행하지 않았다.
- RF-018의 mode 전환을 Touchpad click으로 확정하고 Disarmed·stick 중립·모든 Axis Standstill에서만
  mode/selected Axis 변경을 허용했다. Single-axis는 Left Stick Y와 선택 Axis Enable만 사용한다.
- scaled deadzone, role별 invert, 50 ms 최신 command coalescing, 명령 실패 시 Disarmed/Disable 정책,
  strict 설정 검증과 Windows 상태 GUI를 1차 client 계약에 포함했다.
- Heartbeat wire contract는 uint32 sequence, 최대값 다음 `0` 순환, `type` 기반 control frame으로 확정했다.
  ACK에는 `cmd`/`request_id`와 일반 Success response를 사용하지 않는다.
- Windows DualSense 입력은 활발히 유지되는 SDL 기반 `pygame-ce`의 stable `pygame.joystick` API를 사용하고,
  Tkinter GUI와 adapter를 분리하며 name/GUID별 mapping profile로 raw axis/button을 검증하기로 결정했다.
  experimental controller API, XInput/DS4Windows 의존과 직접 HID report 구현은 1차 범위에서 제외했다.

## 2026-09-17

### RF-019 GUI Pick & Place 독립 생성 및 자동 평가 완료

- 사용자 기본 CLI 수동 테스트 완료 보고 및 확대된 위치/속도 조건을 RF-019에 기록했다.
- GUI 선택, Teaching 제외 1회차를 기존 대화 없는 독립 세션과 별도 Mock 서버에서 시작했다.
- Astra 새 세션 생성 완료. sequence 자체 시험 10개, GUI 실패 처리 2개 및 실제 Mock CLI 완료.
- 생성 sandbox의 Tcl/Tk 로드 실패와 별개로 평가 환경에서 제출 코드 수정 없이 실제 Tk/Mock 기능 시험 9/9 통과.
- 평가기 관측 시간/소유 timer 정리를 보완해 전체 재시험했다. 최초 실패·경고와 재시험 자료 모두 보존.
- 입력 1,446,773(캐시 1,373,056 포함), 출력 21,976, 합계 1,468,749 토큰. 독립 실행 시험 추가 모델 토큰 0.
- 제공 파일 41개 hash 불변, 중간 snapshot 19개/최종 코드/결과 보존. 시험용 Mock만 종료.
- GUI 수동 시각/마우스 확인은 남아 있으며 RF-019는 계속 진행 중. 제품 코드 변경·커밋/푸시 없음.

### TD-035 TCP Listener 기동 실패 예외 처리 등록

- TCP bind의 WinError 10013이 처리되지 않은 traceback으로 전파되는 문제를 등록했다.
- 확인 당시 설정 포트 62254가 Windows TCP 제외 범위 62217~62316에 포함되어 있었다.
- 정상/degraded/configuration-error listener의 오류 분류, 원인 로그, 자원 정리와 통제된 실패 종료를 범위로 정의했다.
- 제품 코드/설정 변경, 테스트, 커밋/푸시는 수행하지 않았다.

### RF-019 기본 Pick & Place 독립 생성 r2 평가 완료

- 새 Astra 세션의 기본 CLI 생성 1회 수행. 자체 테스트 11개와 Mock 정상 실행 완료.
- 제출 코드를 수정하지 않은 독립 정상/장애 시험 8/8 통과. 제공 자료 hash 변경 없음.
- 생성 토큰: 입력 586,552(캐시 522,624 포함), 출력 14,855, 합계 601,407.
  실행 시험별 추가 모델 토큰은 0. RF-019에 케이스별 결과와 토큰 표 기록.
- 최초/중간 snapshot 12개, 최종 코드, 프롬프트/manifest/usage/시험 trace를 회차 폴더에 보존.
- 시험용 서버 정리 완료. GUI·Teaching·Node-RED·실장비·다른 모델/회차는 진행하지 않았다.
- 정식 유효 평가 1/24. S04는 계속 진행 중이며 다음 회차는 사용자 결과 확인 후 진행한다.

### RF-019 평가 생성물 회수 문제 해결

- 신규 시험 workspace에 현재 사용자 읽기·실행 권한만 상속하도록 설정하고 독립 세션 재점검.
- AI 파일 생성/실행/Mock 접속, 부모 파일 읽기/복사 및 hash 일치 확인.
- 복사본 시험의 input.txt 누락을 보완해 생성 코드 수정 없이 재실행 성공. 실패/재검증 로그 모두 보존.
- RF-019에 사전 점검 통과와 산출물 위치 기록. 다음 생성 준비 도구에도 동일 권한 설정 반영.
- 정식 생성 평가·실장비·Node-RED 시험 및 커밋/푸시는 진행하지 않았다.

### RF-019 독립 평가 환경 사전 점검

- 새 독립 CLI의 파일 읽기·생성·Python 실행·Mock 상태 조회 성공.
- 부모 평가 프로세스의 생성 파일 회수에서 PermissionError 재현. 정식 생성 평가로 진행하지 않았다.
- 회수 실패 이후 서버 생존/응답을 확인하고 점검 종료 후 시험용 Mock만 정리했다.
- RF-019 단일 문서에 결과 및 코드/로그 보관 위치 기록. 권한 변경·제품 코드 변경·Node-RED 시험 없음.

### RF-019 문서 통합

- RF-019 상세와 S04 평가 기록 3개를 단일 RF 문서의 검증 기록으로 통합했다.
- 배경·제외 범위 등 제목을 다른 RF 형식에 맞추고 기존 결정·수치·제약·회차 이력은 보존했다.
- remaining_tasks/worklog 링크를 통합 문서로 변경했다. 생성 코드와 평가 원본 로그는 유지했다.
- Mock 종료에 대한 사용자 확인과 평가 코드 보관 원칙을 반영했다. 제품 코드 변경·Node-RED 시험 없음.

## 2026-09-11

### RF-019 S04 기본 생성 r1c 및 독립 실행 시험

- 임의로 기재한 생성 예산 15분을 정정하고 제한 없이 신규 세션을 실행했다.
- 독립 Codex의 Python 실행 권한을 확인했다. Astra가 CLI를 생성하고 자체 테스트 8개 통과를 기록했다.
- 평가 수집기의 PermissionError로 Mock 서버가 종료되어 Agent의 실제 실행은 연결 timeout.
  평가 도구 환경 오류로 기록하고 정식 무보조 합격 수에는 더하지 않았다.
- 생성 패치 기록으로 코드를 수정 없이 복원해 별도 Mock에서 정상/입력 timeout/API Fail/Stop/
  Fault/연결 상실/제어권 상실/응답 timeout 8개 시험 통과. 상세 한계와 근거는
  [r1c 기록](tasks/rf/RF-019-ai-motion-io-sequence-platform.md#s04-basic-r1c)에 정리했다.
- 제품 코드/실장비/Node-RED 변경·시험 없음. 추가 생성 회차와 커밋/푸시는 수행하지 않았다.

### RF-019 커밋/푸시 및 독립 생성 첫 케이스 환경 오류

- S01~S04 기존 변경 54개 파일을 `dd0b370`으로 main에 커밋하고 origin/main push 및 동일 SHA 확인.
  빌드 산출물과 별도 EMCT 자료는 제외했다.
- 기본 Pick & Place 신규 CLI 세션을 실행했으나 자료 읽기가 정책에 거부되어 생성 전 종료했다.
  모델 실패가 아닌 환경 오류로 분류하고 prompt/manifest/로그를 보존했다. 유효 평가 0회.
- [첫 회차 기록](tasks/rf/RF-019-ai-motion-io-sequence-platform.md#s04-basic-r1)에 후속 환경 점검 조건을 기록했다.

### RF-019 S04 GUI·Fault·지연 응답 확장 검증

- `tests/test_ai_pick_place_extended.py`, `tests/sequence_tcp_proxy.py` 추가,
  `tests/test_ai_pick_place_tcp.py`에 시험 전용 WKC 주입 launcher와 proxy 연결 지점 추가.
- 실제 별도 Mock 서버에서 Teaching 저장/실행 snapshot, GUI Run·종료·Jog·가감속 복원,
  WKC Fault, 늦은 응답 후 재개 금지를 자동 검증했다. 새 7개 포함 관련 Python 47개 통과.
- 시험용 지연/timeout 설정과 Tk 종료 정리만 보완했다. 제품 코드 변경/실장비 접근/Node-RED 시험 없음.
- RF-019 상세 및 S04 검증 기록에 결과·제약 기록. 독립 AI 생성은 0/24로 S04는 계속 진행 중이다.

### Node-RED 테스트 보류

- 사용자 지시에 따라 별도 명시적 지시 전까지 Node-RED 자동 회귀 및 Dashboard/수동 테스트를 실행하지 않는다.
- AGENTS.md와 RF-019 S04 계획에 반영했다. 이미 수행한 결과는 이력으로 유지한다.
- 이번 변경은 문서/지침만 수정했으며 테스트는 실행하지 않았다.

### RF-019 S04 통합/패키지 검증 착수

- `tests/test_ai_pick_place_tcp.py` 추가: 매 시험 별도 Mock 서버/임시 설정/미사용 TCP 포트를 사용한다.
  정상·입력 timeout·Stop·API Fail/숫자 거부·연결/제어권 상실 6개를 소스와 독립 EXE에서 각각 통과했다.
- 실제 응답의 granted/message가 authority request/release Schema에서 누락된 것을 발견해 보완하고
  `tests/test_api_schema.py`에 실제 handler 응답 기반 회귀 시험을 추가했다. 서버 응답/동작 변경 없음.
- `scripts/windows/ai_reference_bundle.py`, bundle 시험을 추가하고 build_exe.ps1에 AI 자료 포함 및
  기존 출력 경로를 보존하는 PackageDirectory 검증 옵션을 추가했다. WINDOWS_EXE 문서 업데이트.
- 서버/Axis Panel/IO Panel을 실제 빌드했다. 최종 패키지는 `.codex_output/rf019-s04-20260911-final/Motion Server`.
  사용자 설정 복사/Npcap 다운로드는 생략했고 기존 dist 배포 폴더는 보존했다.
- Python 467개, Node-RED 8개, 최종 독립 EXE TCP 6개 통과. `git diff --check` 검사.
- 초기 시험 환경 모듈 불일치와 최초 패키지 Schema 실패를 RF-019-S04 검증 기록에 남겼다.
- 독립 AI 24회는 아직 실행하지 않았다. Astra/Sol 별도 평가 에이전트 방식 확인을 요청한 상태이며,
  전체 GUI/추가 장애 주입 및 독립 생성 평가가 남아 S04 상태는 in_progress다. 커밋하지 않았다.

## 2026-09-10

### RF-019 S03 AI 레퍼런스 프로그램 구현

- `reference_clients/python/examples/pick_place/`에 공통 시퀀스 `program.py`, CLI `__main__.py`,
  Tkinter `gui.py`, 사용자 설정 `sequence.json`, `teaching_points.json`, 사용 안내를 추가했다.
- API별 wrapper 없이 기존 client.request로 Pick → 파지 출력 → 입력 확인 → Place → 해제 순서를 구성했다.
  공통 가감속·단계별 속도, 단일 Feedback 소비자, 다축 완료 대기, timeout/취소/실패 cleanup을 구현했다.
- 선택적 Teaching은 동일 snapshot 캡처·메모리 편집·명시적 저장·Run snapshot과 수동 조작을 제공한다.
  GUI와 CLI는 동일 실행 코드이며 자동 Disable/재전송/재개·중복 운전 인터락은 추가하지 않았다.
- `tests/test_ai_pick_place.py` 13개를 추가했다. Python 전체 459개 통과, CLI --help 확인.
  가짜 client와 실제 Schema를 사용하며 Tk GUI 생성/Run 취소/Jog release도 네트워크 없이 검사했다.
- RF-019/remaining_tasks, AI 진입 문서와 Python client README에 산출물 및 다음 S04를 반영했다.
- 서버/API/실제 설정은 변경하지 않았고 실장비 명령은 보내지 않았다. 실제 Mock TCP end-to-end·GUI 전체 조작,
  패키지 빌드 및 독립 AI 생성 평가는 S04에 남아 있다. 아직 커밋하지 않았다.

### RF-019 S02 AI 지식·사용자 프롬프트 구현

- `docs/ai/README.md`, `configuration.md`, `sequence_guide.md`를 작성했다. 사용자 commissioning과
  AI 시퀀스 생성 책임 경계, 설정 읽기 전용/우선순위, API 직접 조합, 완료 대기·timeout·cleanup을 정리했다.
- `docs/ai/prompts/`에 Motion, I/O, X/Y/Z Pick & Place, 보조 GUI 프롬프트를 작성했다.
  Teaching은 시퀀스 프롬프트의 선택 기능이며 CLI/GUI는 동일 실행 코드를 사용한다.
- `tests/test_ai_documentation.py`를 추가해 자료 구성/로컬 링크와 JSON 요청 예시의 Schema 정합성을 검사한다.
- RF-019/remaining_tasks에 S02 구현 상태를 반영하고 S03을 “AI 레퍼런스 프로그램”으로 명명했다.
  기존 RF move_abs 예시의 속도 필드도 실제 계약인 `profile_velocities`로 바로잡았다.
- 검증: 문서 3개 + API Schema 16개, 총 19개 테스트 통과. `git diff --check` 통과.
- 서버 코드/설정·실장비는 변경하지 않았다. 독립 AI 생성 평가와 실제 패키지 실행 검증은 S04에서 수행한다.
  다음 단계는 S03이며 이번 변경은 아직 커밋하지 않았다.

### RF-019 S01 요청 검증·공식 client·응답 계약 전환

- `api/validator.py`에 Schema 요청 검증을 연결했다. 숫자 문자열/Boolean 숫자 대용/NaN/Infinity는
  `INVALID_ARGUMENT`로 거부하고 handler를 실행하지 않는다. 기존 runtime 판정은 유지했다.
- `control_panel/request_values.py`를 추가하고 Axis client와 IO Panel 입력 변환을 반영했다.
  Node-RED 02/03 Dashboard 파라미터 입력도 숫자로 전송한다. DO Boolean과 raw byte 문자열은 유지한다.
- Schema에 명령별 응답과 Axis/Bus/서버/IO 상태·공통 Feedback 및 파라미터/catalog 구조를 추가했다.
  실제 Mock 출력과 계약을 대조하며 runtime 응답 검증/새 모션 완료 판정은 추가하지 않았다.
- `tests/test_api_schema.py`, runtime/envelope/Python client 테스트, Node-RED 테스트와 API/Python 안내를 갱신했다.
- 검증: Python 443개 / Node-RED 8개 통과. 실장비 명령은 실행하지 않았다.
- 사용자 결정으로 실제 패키지 빌드/실행 검증은 S04 일괄 검증으로 이관했다. RF-019/작업 목록/DEC-044에 반영.
- 이번 코드 변경은 미커밋 상태다. 다음 단계는 S02다.

### RF-019 S01 착수 — Schema loader 및 명령 metadata

- 사용자/시퀀스 생성 Agent 책임 경계와 S04 평가 문서를 `6084863`으로 main에 커밋·푸쉬했다.
- `motion_server/api/schema/*.json`, `schema_loader.py`를 생성하고 `specification.py`가 57개 명령의
  metadata를 읽도록 변경했다. 로컬 참조만 해석하며 잘못된 참조·중복·필수 metadata 누락을 거부한다.
- `requirements.txt`, Dockerfile, Windows build script와 motion_server.spec에 의존성·Schema 포함을 반영했다.
- `tests/test_api_schema.py` 10개 포함 전체 436개 테스트 통과. 실장비 명령 실행 및 실제 패키지 빌드는 하지 않았다.
- S01은 진행 중이다. 요청 Schema는 아직 기존 validator에 연결하지 않았고 공식 client 숫자 전환,
  응답/Feedback 상세 계약·계약 시험·패키지 검증이 남아 있다. 다음 작업을 RF-019와 목록에 기록했다.

### RF-019 시퀀스 생성 Agent의 책임 경계 확정

- 사용자에게 하드웨어 설치·commissioning·config.txt/.env 설정·서버 정상 구동 책임을 두었다.
- Agent는 설정을 읽어 정상 서버의 API를 사용하는 프로그램을 생성하며 S04도 준비된 서버에서 시작한다.
  DEC-047과 RF-019에 반영했다.

### RF-019 S04 시험·평가 기준 보완

- 외부 평가 가이드/연구 교차 확인을 바탕으로 독립 실행 시험, 평가 전 기준·예산 고정,
  환경 초기화와 미사용 변형 시나리오를 S04에 추가했다(DEC-046).
- 요구 순서·API·입력 대기·Stop/Fail·Teaching·GUI·책임 경계별 필수 합격 기준을 작성했다.
- 최초 산출물/자체 수정 후 무보조/사람 보조 결과와 환경 오류를 분리하며, 3/3 관측을 일반 신뢰성
  보장으로 사용하지 않도록 했다. 참고 자료 링크를 남겼다. 시험 실행 없이 문서만 갱신했다.

### RF-019 S04 신규 AI 세션 및 다중 모델 검증 추가

- 공식 예제 실행과 별도로 제공 자료만 사용하는 새 AI 세션의 생성·Mock 실행 평가를 추가했다.
- 최소 2개 모델, 기본/Teaching/GUI/변형 4개 시나리오, 각 3회 반복과 동일 도구·환경 조건을 기록했다.
- 모델·추론 설정·자료 버전·프롬프트·코드·시험 로그·수동 개입 및 실패 회차를 보존하고, 자료 개선 후
  새 세션에서 재검증하도록 했다. 최소 버전 제한 대신 검증된 모델 목록을 제공하기로 했다(DEC-045).
- 문서만 갱신했으며 모델 평가를 실행하거나 통과를 선언하지 않았다.

### RF-019 후속 합의 및 S01~S04 구현 계획

- Jog Start는 Success만 확인하고 Jog Stop은 Standstill을 기다리도록 정정했다.
- 가감속은 시퀀스 공통, 속도는 이동 API 파라미터로 정하고 자동 Disable을 제외했다.
- 기존 client 기반 Feedback 대기·취소와 GUI thread 경계, Schema 파일 분할과 기존 처리 경로 재사용을
  DEC-044에 기록했다. runtime 응답/Feedback 검증이나 새 조립 계층은 추가하지 않는다.
- S01 서버/client/패키지 일괄 전환 → S02 AI 문서/프롬프트 → S03 예제/Teaching/GUI → S04 통합 검증을
  상세 RF와 작업 목록에 등록했다. 각 단계 완료 조건과 다음 작업(S01)을 명시했다.
- 코드 구현은 착수하지 않았으며 문서 변경 형식 검사를 수행했다.

### DEC-043 하위 호환성 비유지 원칙과 숫자 API 계약

- 별도 사용자 지시 전까지 프로젝트 전반에서 과거 계약을 위한 호환 fallback/alias를 추가하지 않는
  원칙을 decisions와 AGENTS.md에 기록했다.
- RF-019 숫자 필드는 JSON 숫자로 통일하고 공식 client·예제·테스트를 함께 수정하도록 확정했다.
  기존 문자열 숫자 허용을 보존한다는 문구를 정정했다. 이번 작업은 결정 기록이며 코드 전환은 아직이다.

### RF-019 Schema 경계 정정 및 Teaching/GUI 계약 기록

- DEC-042와 RF-019에서 완료 조건·기본 허용치를 Schema에서 시퀀스 가이드로 옮겼다.
  단계 timeout·종료 정책은 프롬프트/시퀀스 설정, 요청 timeout은 client 설정으로 분리했다.
- config.txt/.env와 참조 장치 정의로 구성 파악, docs/ai 안내·가이드·예제 프롬프트 구조를 확정했다.
- 3축 Pick & Place, 선택적 Teaching과 teaching_points.json, Tkinter GUI와 CLI 실행 계약을 기록했다.
- 서버의 Homing/Enable/Fault/limit 검증을 생성 프로그램에 중복하지 않으며 API Fail을 표시하고
  후속 단계를 중단하도록 정정했다. 포인트 누락 등 자체 데이터 검증은 유지한다.
- 현재 specification, Python client, GUI 및 절대 이동 referenced 검증을 확인했다. Schema 전환 범위,
  Jog 도달 신호, 취소 가능한 Feedback 대기와 기존 API를 통한 목표/설정 반영을 구현 쟁점으로 기록했다.
- 문서만 수정했으며 구현·실장비 실행은 수행하지 않았다.

## 2026-09-09

### RF-019 API Schema와 외부 시퀀스 전환 계약 확정

- namespace별 표준 JSON Schema를 API 계약의 단일 원본으로 사용하고 서버 specification이 이를 읽는
  방향을 확정했다. Motion Server 고유 의미는 `x-motion-server` 확장으로 표현한다.
- API Success와 Feedback 기반 시퀀스 단계 전환을 분리했다. Motion Server는 명령 전달과 Feedback
  중계 역할을 유지하며 범용 모션 완료 판정이나 operation tracker를 추가하지 않는다.
- `move_abs`/`move_rel`, `move_vel`, jog/stop, enable/disable, home의 기본 Feedback 전환 조건을 정하고,
  `fault_reset`과 I/O write는 API Success로 block이 완료되는 write 성격으로 분류했다.
- position tolerance `0.5`, velocity tolerance `1.0`을 Axis API 단위 기반 Schema 기본값으로 두고,
  사용자 프롬프트 지정값이 우선하도록 했다.
- 다축 명령은 모든 선택 Axis에 조건을 적용하며, `move_vel` 속도 0인 Axis는 Moving 대신 Standstill을
  요구하도록 정했다.

### RF-019 AI 기반 Motion/I/O 시퀀스 생성 플랫폼 등록

- 사용자가 예제 프롬프트를 수정하여 Motion/I/O 요구사항을 자연어로 정의하고, AI가 Motion Server
  지식과 현재 시스템 구성을 바탕으로 애플리케이션을 생성하는 방향을 RF-019로 등록했다.
- AI에는 사용자 요구와 별도로 정적 플랫폼 지식과 runtime 시스템 정보를 제공하며, 내부 backend가
  아니라 현재 사용할 수 있는 기능과 제약을 중심으로 표현하기로 했다.
- 1차 생성 결과물은 Python으로 확정했다. Motion Server API 자체를 시퀀스 구성 block의 단일 계약으로
  유지하고 AI 생성 코드는 기존 Python client로 API request를 직접 조합한다.
- Motion/I/O 명령을 Python 함수로 다시 감싸는 Sequence Helper는 만들지 않는다. 대표 예제를 먼저
  작성하고 반복이 확인된 Feedback 조건 대기, timeout과 cancellation 같은 비도메인 기능만 기존
  client 또는 작은 utility로 공통화한다.
- Feedback 기반 완료 판정, timeout, Stop/Fault 처리와 `try/finally` 안전 정리 구조를 예제의 공통
  생성 규칙으로 둔다.
- Node-RED flow 생성은 Python에서 반복되는 시퀀스 패턴이 안정화된 이후의 후속 출력 형식으로 둔다.

### RF-014 Desktop IO Control Panel simulation 경계 정리

- `03 I/O Control`과 `04 Virtual I/O Simulation`을 분리한 Node-RED 결정이 Desktop IO Control
  Panel의 Virtual Input Simulation 화면 제거로 잘못 일반화된 원인을 확인했다.
- RF-014와 DEC-036에 simulation 읽기는 일반 `system/io/input_read`로 통합하고 Simulation
  namespace는 input write/reset만 담당한다는 경계를 명시했다.
- `MOTION_SERVER_SIMULATION_API_ENABLED` 설정을 제거하고 mock backend에서는 Virtual I/O Simulation을
  기본 사용 가능하게 단순화했다.
- `system/simulation/io/input_read`는 일반 `system/io/input_read`와 중복되므로 제거했다.
  Simulation namespace는 virtual input을 주입하거나 초기화하는 write/reset 동작만
  담당하고, 읽기는 real/mock 공통 input read 경로를 사용한다.
- IO Control Panel의 Virtual Input Simulation 영역은 backend/capability probe 없이 항상 표시한다.
  실제 write/reset 시 mock이면 적용하고 real backend이면 서버의 `UNSUPPORTED_OPERATION` 응답을
  표시한다. 이를 위해 일반 status/feedback에 simulation availability나 backend 정보를 추가하지 않는다.
- 전체 Python unittest 426개와 Node-RED reference client/flow 테스트 7개를 통과했다.

## 2026-09-07

### RF-003 I/O 관리 API 계약 정리

- RF-003을 `system/io/reset`, `system/io/restart`, `system/io/param_storage` 중심으로 재정의했다.
- `system/bus/rescan`은 현재 Motion Server lifecycle과 중복되므로 제거하기로 했다.
- `system/io/reset`은 I/O Fault acknowledge/clear 또는 device reset sequence 용도로 유지하고,
  장치 미지원 시 `UNSUPPORTED_OPERATION`으로 응답하기로 했다.
- `system/io/restart`도 장치별 capability 기반으로 유지하며, CPX에서 미지원이면
  `UNSUPPORTED_OPERATION`으로 응답하기로 했다.
- CPX-AP-I-EC `system/io/param_storage`는 `0x27F1 Stored Parameters NV` 기반으로 구현하고,
  `0x27F1:01 Mode=0/1`을 volatile/non-volatile storage mode 설정으로 사용하기로 했다.
  별도 저장 결과 확인 readback은 수행하지 않기로 했다. `Mode=2` factory reset은 이 API에서 사용하지 않는다.
- RF-017은 서버 Persistent Parameter Store와 virtual device 저장/복원 확장으로 범위를 한정했다.

### RF-003 I/O 관리 API 1차 구현

- `system/bus/rescan`을 API specification과 command registry에서 제거했다.
- `system/io/reset`과 `system/io/restart`를 device capability 기반 handler로 연결했고, CPX처럼
  capability가 없는 장치는 `UNSUPPORTED_OPERATION`을 반환하도록 했다.
- CPX-AP-I-EC에 `IO_PARAMETER_STORAGE` capability와 `set_io_parameter_storage()`를 추가하여
  `0x27F1:01 Mode=0/1` write로 volatile/non-volatile storage mode를 설정하도록 했다.
- `system/io/param_storage`는 transport 필요 명령으로 지정하여 bus disconnected 상태에서 SDO write까지
  내려가지 않도록 했다.
- I/O management command와 degraded server 계약 테스트를 추가했고 전체 unittest 423개가 통과했다.
- CPX-AP-I-EC 실장치 smoke test는 별도 확인이 필요하다.

### IO Control Panel parameter storage UI 추가

- IO Control Panel의 EC Parameter 탭에 `Volatile` / `Non-volatile` storage mode 버튼을 추가했다.
- 버튼은 선택된 I/O에 `system/io/param_storage` 명령을 보내고, 성공 시 `0x27F1:01=0/1`
  storage mode 설정 결과를 표시한다.
- IO Control Panel client가 `system/io/param_storage` 응답을 추적하도록 갱신했다.
- IO Control Panel 시작 시 I/O Control 범위 밖의 `system/simulation/io/input_read` 자동 요청을 제거했다.
- 관련 panel/client 테스트를 추가했고, `system/io/param_storage` volatile/non-volatile mode 테스트까지
  포함하여 전체 unittest 428개가 통과했다.

### RF-003 실장치 smoke test 및 완료 처리

- CPX-AP-I-EC 실장치에서 `system/io/param_storage`의 `volatile`/`non_volatile` mode write가
  동작함을 확인했다.
- storage mode를 연속으로 빠르게 변경하면 CPX가 `DeviceRejectedException`
  (`operation=sdo_write`, `device_code=134217728` / `0x08000000`)으로 reject할 수 있음을 기록했다.
  이는 object/index 오류가 아니라 장치 내부 storage mode 반영 중의 일시적 거부로 취급한다.
- RF-003 상태를 `complete`로 변경했다.

### TD-034 Linear/Rotary Velocity Command 구현

- RF-018 Gamepad Control Panel 선행 조건으로 `system/axis/move_vel`과 `system/axes/move_vel`을
  linear/rotary axis 모두에서 사용할 수 있도록 정리했다.
- `pv_allowed`를 rotary 전용 조건이 아니라 known linear/rotary axis의 velocity mode 사용 가능
  조건으로 변경했다.
- 서버 `move_vel` 경로에서 rotary 전용 gate를 제거하고, target velocity가 axis별 motion limit을
  초과하면 `LIMIT_VIOLATION`으로 거부하도록 했다.
- Axis Control Panel의 PV/velocity 관련 표시와 안내 문구를 서버 계약에 맞게 정리했다.
- API 문서에 linear `mm/s`, rotary `deg/s` 단위와 mixed-axis velocity command 계약을 추가했다.
- Linear + rotary 혼합 velocity command, velocity limit 초과, metadata 회귀 테스트를 추가했고 전체
  unittest 418개가 통과했다.

## 2026-09-04

### Axis Control Panel profile setting 즉시 갱신 수정

- Profile/Motion/Software limit 설정 적용 직후 서버 refresh 응답이 들어와도 입력 필드가 dirty 상태로 남아
  최신 값 표시를 건너뛰던 문제를 수정했다.
- 설정 명령 전송 전에 해당 입력 필드의 dirty 상태를 해제하여, 명령 직후 수신되는 `system/axes/status`
  결과가 현재 탭에도 바로 반영되도록 했다.
- 관련 Axis Control Panel 단위 테스트를 추가했고 전체 unittest 413개가 통과했다.
- 실장치/Axis Control Panel 확인에서 Profile Velocity 변경 후 현재 탭에 즉시 갱신되는 것을 확인했다.

### CPX Identity readback vendor_id=0 fallback 수정

- 실장치 CPX-AP-I-EC에서 product code는 일치하지만 pysoem slave attribute의 vendor id가
  `0x00000000`으로 읽혀 `DEVICE_IDENTITY_MISMATCH`로 잘못 분류되는 현상을 확인했다.
- `read_slave_identity()`에서 vendor/product/revision attribute가 `0`이면 불완전한 identity
  attribute로 보고 EtherCAT identity object `0x1018` SDO readback으로 fallback하도록 수정했다.
- serial number `0`은 유효할 수 있으므로 기존처럼 fallback 대상으로 보지 않는다.
- 관련 pysoem identity fallback 테스트를 추가했고 전체 unittest 410개가 통과했다.

### `0x6081 Profile velocity` PDO-mapped 설정 계약 정리

- `0x6081 Profile velocity`가 RxPDO에 포함된 configuration에서는 SDO write 값과 cyclic PDO command
  value가 서로 달라질 수 있으므로, profile velocity 변경 시 SDO write와 RxPDO command value 갱신을
  함께 수행하기로 정리했다.
- PDO-mapped 구성의 `profile_settings[0]`은 단순 SDO readback이 아니라 Motion Server가 앞으로
  cyclic PDO로 송신할 effective profile velocity default로 표시한다.
- 직전 실험적 보정으로 넣었던 profile 설정 중 강제 PDO exchange 방식은 제거하고, command value/cache
  동기화 기준으로 구현을 정리했다.
- 관련 회귀 테스트를 갱신했고 전체 unittest 411개가 통과했다.

### TD-025 Runtime Parameter Cache 1차 구현

- 공통 `RuntimeParameterAddress`, `RuntimeParameterDefinition`, `RuntimeParameterValue`,
  `RuntimeParameterCache` 모델을 추가했다.
- 기존 `AxisParameterRuntimeCache`는 유지하되, 축별 parameter projection을 공통
  Runtime Parameter Cache에도 등록·갱신하도록 했다.
- Axis recovery refresh 실패 시 대상 axis cache value를 invalid 처리하고
  `PARAMETER_REFRESH_FAILED` Diagnostic을 발생시키도록 했다.
- 이후 recovery refresh가 성공하면 기존 `PARAMETER_REFRESH_FAILED` Diagnostic을 resolve한다.
- Axis/IO EtherCAT OD, CPX AP parameter와 IO-Link ISDU parameter read/write 성공 결과를 공통 cache에
  반영하도록 했다.
- 공개 refresh API는 추가하지 않고 startup/recovery/parameter access 내부 경계에서 cache를
  갱신하기로 정리했다.
- RF-017 Persistent Store의 실제 파일 저장 포맷, 변경 이력, virtual restart restore와 실장비 이전은
  RF-017 범위로 유지했다.
- 관련 신규 테스트와 전체 unittest 408개가 통과했다.

### RF-018 Gamepad Manual Multi-Axis Velocity Control 등록

- DualSense 같은 gamepad를 Motion Server core와 분리된 Control Panel로 구현하기로 했다.
- 목적은 단축 jog가 아니라 Left Stick X/Y와 Right Stick Y/X로 X/Y/Z/Rotation을 동시에 움직이는
  manual velocity control이다.
- 장비 setup과 축별 방향 확인을 위해 selected axis 하나만 velocity 제어하는 single-axis mode도
  RF-018 범위에 추가했다.
- 신규 gamepad 전용 Motion Server API는 만들지 않고 기존 `system/axes/move_vel`을 사용한다.
- L1 deadman, axis role mapping, speed scale, deadzone, disconnect/input-timeout stop 정책을 RF-018과
  DEC-040에 기록했다.
- linear axis velocity command 허용 범위 정리는 RF-018 선행 TD-034로 분리했다. 기존 authority,
  enabled/fault 상태, motion/software limit와 timeout safety는 유지한다.

### TD-025 Runtime Parameter Cache 현재 구조 정리

- TD-025 문서에 현재 구현 상태를 추가했다.
- 현재는 CMMT 축 전용 `AxisParameterRuntimeCache`만 있으며 user unit, exponent, software limit,
  profile setting, motion limit와 axis metadata를 축별 projection field로 보관한다.
- CPX station EtherCAT parameter, AP module parameter와 IO-Link ISDU parameter는 요청 시마다
  직접 device access를 수행하고 공통 runtime cache에 남기지 않는다는 점을 명시했다.
- 현재 구조에는 address/definition/value/cache 분리, validity, updated_at, last_error와
  RF-017 Persistent Store로 넘길 공통 snapshot 형식이 없다는 한계를 기록했다.

### RF-017 Persistent Device Parameter Store 등록

- 가상장치 parameter가 서버 재시작 시 초기화되는 문제와, 가상장치에서 조정한 commissioning
  parameter를 실장비로 이전하려는 장기 목표를 RF-017로 분리했다.
- parameter write는 runtime/cache만 갱신하고 영구 저장하지 않으며, `parameter_save` 명령이
  Persistent Store snapshot commit과 변경 이력 기록을 수행하는 계약으로 정리했다.
- 서버 재시작 시 Virtual Device는 기본 OD 초기화 후 Persistent Store 값을 적용하고, Runtime Cache는
  적용된 device state readback으로 다시 구성한다.
- Virtual Device runtime reset, store reset과 factory restore는 공개 TCP API가 아니라 별도
  maintenance/commissioning tool로 제공하는 범위로 RF-017에 추가했다.
- 실장비에는 저장 profile을 자동 적용하지 않고 명시적 apply/verify 명령으로만 이전한다.
- TD-025는 CMMT/CPX 전체를 커버하는 Device-wide Runtime Parameter Cache로 유지하되,
  Persistent Store, 변경 이력, restart restore와 실장비 transfer는 RF-017 범위로 제외했다.

### TD-031 Bus 단절 중 장치 조회 차단 및 요청 오류 격리 구현

- API spec에 `transport_required` 속성을 추가하여 status/command 분류와 실제 장치 통신 필요 여부를
  분리했다.
- BUS_DISCONNECTED 상태에서 `system/axis/param_read`, `system/io/param_read`,
  `system/io/ap/param_read`, `system/io/iol/param_read`가 SDO 접근 전에 `INVALID_STATE` Fail로
  거부되도록 했다.
- 닫힌 PySOEM transport 접근은 일반 `RuntimeError`가 아니라
  `CommunicationException("bus_transport_disconnected")`로 분류하여 `COMMUNICATION_FAILED` 응답으로
  처리되도록 했다.
- malformed JSON과 JSON object가 아닌 요청은 client 단위 `INVALID_REQUEST` Fail로 응답하고,
  같은 client의 후속 정상 요청은 계속 처리하도록 client parser 경계를 정리했다.
- 관련 회귀 테스트를 추가했고 전체 unittest 402개가 통과했다.
- 실장치 BUS 단절 상태에서 서버 재시작 후 기존 RuntimeError 노출 증상이 해소됨을 확인했고,
  TD-031을 완료 처리했다. 재시작 전 같은 증상이 재현된 것은 실행 중인 이전 서버 프로세스가
  기존 코드를 계속 사용했기 때문으로 정리했다.

### TD-026 실장치 Identity 불일치의 초기화 오류 경계 정리

- CMMT-AS/CMMT-ST와 CPX-AP-I-EC station의 실제 EtherCAT slave identity mismatch를
  `DeviceIdentityMismatchException`과 `DEVICE_IDENTITY_MISMATCH` initialization cause로
  분류하도록 정리했다.
- CMMT profile mismatch는 일반 `RuntimeError` 대신 typed exception으로 보고한다.
- CPX-AP-I-EC는 AP module ident/layout 검증 전에 station vendor/product identity를 먼저 확인한다.
- AP module ident mismatch는 `DEVICE_LAYOUT_INVALID`, PDO mapping mismatch는
  `PDO_CATALOG_MISMATCH`로 유지해 세 cause의 경계를 분리했다.
- 관련 초기화, mock transport, CPX process image 테스트와 전체 unittest 397개 통과.

### TD-033 CPX EtherCAT Parameter Catalog 응답 일관화

- `system/io/ethercat/param_catalog`가 AP module object 중심으로 응답하던 동작을 제거하고,
  CPX-AP-I-EC 본체 EtherCAT OD catalog만 반환하도록 정리했다.
- AP module별 parameter catalog는 `system/io/ap/param_catalog`에서 별도로 다루는 것으로
  API 경계를 명확히 했다.
- `system/io/ethercat/param_catalog` 요청에 `module` 또는 `slot` selector가 들어오면
  `INVALID_ARGUMENT`로 거부하도록 했다.
- catalog 응답에 `scope: "station"`과 object별 `group` 값을 추가해 `station`, `identity`,
  `diagnosis`, `sync`, `pdo_mapping` 계열을 구분할 수 있게 했다.
- IO Control Panel의 EC Parameter catalog가 CPX 본체 EtherCAT parameter와 AP module parameter를
  섞어 표시하지 않도록 서버 응답 경계를 맞췄다.
- 관련 catalog handler 테스트와 전체 unittest 395개 통과.

## 2026-09-01

### CPX firmware별 module PDO index stride 설정 추가

- CPX-AP-I-EC 펌웨어 변경 후 slot 1 module PDO index가 기존 `0x7001/0x6001`에서
  `0x7010/0x6010`으로 보이고, 여러 module 구성에서는 slot 2/3/4가
  `0x7020/0x6020`, `0x7030/0x6030`, `0x7040/0x6040`으로 보이는 실장치 구성을
  확인했다.
- `MOTION_SERVER_IO_<io>_MODULE_PDO_INDEX_STRIDE` 설정을 추가하여 slot-dependent module
  PDO index 계산 간격을 선택할 수 있게 했다. 기본값은 기존 호환을 위해 `1`이며, 이번
  실장치 구성은 `0x0010`을 사용한다.
- 새 펌웨어 구성에서 RxPDO module entries 뒤에 붙는 `0x7101:00` 8-bit station output tail은
  알려진 CPX station output byte로 허용한다.
- 이 설정은 CPX PDO mapping을 새로 쓰는 기능이 아니라, 실제 장치에서 읽은 PDO mapping을
  검증할 때 사용하는 기대값 계산 규칙이다.
- 같은 펌웨어 업데이트 이후 IO-Link ISDU Access도 module slot/index stride 규칙으로 접근 가능함을
  확인했다. `module_pdo_index_stride=0x0010`이고 IOL module이 첫 번째 AP module이면 내부
  ISDU Access object는 `0x2011`이다.
- 공개 `system/io/iol/param_read/write`를 보류 상태에서 다시 실제 handler로 연결하고,
  `system/io/iol/param_catalog`도 같은 object index를 표시하도록 했다.

### Windows Package Reference Client 포함 규칙 추가

- Windows package 생성 시 사용자 IODD 파일 저장 및 검색용 `device/io_link/iodd` 폴더를 생성하도록
  `scripts/windows/build_exe.ps1`을 수정했다.
- Node-RED reference client package와 sample flow를
  `Reference Clients/node_red/node-red-contrib-motion-server` 아래에 포함하도록 했다.
- `node_modules`는 패키지에 포함하지 않고 대상 PC에서 npm install로 재구성하는 정책으로 정리했다.
- frozen Windows package에서는 외부 `device/io_link/iodd`를 bundled `_internal` IODD보다 먼저
  검색하도록 IODD catalog loader를 보강했다.
- PyInstaller 중간 산출물은 시스템 임시 폴더에서 만들고 packaging 후 삭제하여 프로젝트에는 최종
  `dist/Motion Server` package만 남기도록 정리했다.
- Windows package 문서, test procedure와 RF-006 완료 조건에 포함 규칙을 반영했다.

### CPX PDO mapping mismatch 예외 타입 정리

- CPX 실제 PDO mapping readback이 기대 mapping과 다를 때 내부 `RuntimeError`가 그대로 발생하던
  경계를 `PdoCatalogMismatchException`으로 변경했다.
- mismatch 자체는 초기화 실패 사유로 유지하지만, 사용자에게 내부 runtime error처럼 보이지 않도록
  device PDO catalog/layout 불일치 도메인 오류로 분류한다.
- 예상 가능한 initialization/domain failure는 구조화된 초기화 실패 로그와 원인 상세 메시지를 남기되
  Python traceback은 출력하지 않도록 로그 정책을 보강했다. 예상하지 못한 내부 exception은 기존처럼
  조사용 traceback을 남긴다.

### TD-032 IO-Link ISDU 접근 계약 보류 정리

- 실장치 CPX-AP-I-4IOL-M12에서 IO-Link process data와 module parameter object는 정상으로
  확인했지만, ESI에 보이는 ISDU Access object는 실제 SDO dictionary에서 확인하지 못했다.
- `0x2001`은 추가 확인 결과 ISDU gateway가 아니라 IOL module parameter object로 판단한다.
  `0x2001:00=57`이며 port 1의 Port Mode, Port Status, Actual VendorID/DeviceID,
  Input/OutputDataLength가 정상으로 읽혔다.
- `0x2002`, `0x2011`, `0x2012`, `0x2021`, `0x2022` 후보 object는 object-not-found로
  확인했다.
- 이에 따라 공개 `system/io/iol/param_read/write`는 실장치 접근 경로가 확정될 때까지
  `UNSUPPORTED_OPERATION`으로 명확히 보류하고, process data decoding과 CPX module parameter
  접근은 계속 유지하기로 했다.
- TD-032, RF-013, API 문서와 test procedure에 process data 유효성과 acyclic ISDU 접근 가능성을
  분리해 기록했다.
- 관련 parameter handler 테스트와 전체 unittest 386개 통과.

### TD-033 EC Parameter Catalog Station/Object 범위 확장 등록

- CPX 진단 중 사용한 EtherCAT general object, identity, diagnosis history, sync/PDO assignment
  object가 현재 EC Parameter catalog에 충분히 표시되지 않는 문제를 TD-033으로 등록했다.
- EC Parameter catalog는 SDO read/write 후보 표시 기능으로 유지하고, PDO mapping 구성 기능은
  제공하지 않기로 했다.
- 문서의 `ro p`는 catalog 응답에서 `access: "ro"`로 표시하며, 별도 `pdo_mapping` 필드는
  추가하지 않기로 했다.
- 대신 station/module/identity/diagnosis/sync 같은 scope 또는 group 정보를 추가해 IO Control Panel에서
  일반 parameter와 진단/sync object가 섞여 보이지 않도록 한다.

### CPX AP module slot 정렬 버그 수정

- `MOTION_SERVER_IO_<io>_MODULES`에서 `2:...`, `1:...`처럼 slot 번호를 역순으로 선언하면
  선언 순서가 물리 slot 순서처럼 사용되어 CPX AP module ident mismatch가 발생하던 문제를 수정했다.
- CPX AP module 선언은 작성 순서가 아니라 slot 번호 기준으로 정렬하며, 같은 slot 번호가 중복되면
  configuration 오류로 즉시 거부한다.
- IO-Link module selector(`iol0`, `iol1`)도 slot 번호 기준 module 순서를 따르도록 맞췄다.
- 실장치에서 process data는 정상인데 CPX station diagnosis `0x6102:04=0x06000189`가
  계속 남는 현상을 조사했다. ESI상 해당 code는 `Ident check failed for configured module at slot`
  이며, 기존 `0xF030` configured module list write가 count를 먼저 쓰고 entries를 나중에 써서
  CPX가 중간 상태를 검사할 수 있었다. 따라서 `0xF030:01..` entries를 먼저 쓰고 `0xF030:00`
  count를 마지막에 쓰도록 변경했다.
- 관련 CPX/IOL unittest와 전체 unittest 384개 통과.

### RF-016 Hidden Expert Mode 등록

- 개발자 전용 숨김 `MOTION_SERVER_EXPERT_MODE`를 RF-016으로 등록했다.
- Expert Mode는 안전 기능 해제가 아니라 Motion Server의 공개 API abstraction guard를 일부 우회하는
  내부 진단용 통로로 정의했다.
- 설정은 하나만 사용하고 기본값은 off로 둔다. README, 공개 API 문서, `.env.example`, Control Panel,
  Node-RED Dashboard에는 일반 사용자 기능으로 노출하지 않는다.
- command authority, runtime 상태 확인, transport 연결 확인, device reject와 fault 처리는 우회하지
  않으며, TD-032 같은 CPX 내부 object 실장치 조사에서 임시 probe script 없이 raw SDO 접근을
  수행하는 용도로 사용한다.

### RF-016 Hidden Expert Mode 1차 구현 완료

- `ServerConfig.expert_mode`와 숨김 환경변수 `MOTION_SERVER_EXPERT_MODE`를 추가했다. 기본값은 off이며
  `.env.example`, README, 공개 API 문서, Control Panel과 Node-RED Dashboard에는 노출하지 않았다.
- 1차 구현 범위는 `system/io/param_read/write`의 CPX 내부 조사 후보 OD 직접 접근 guard 우회로
  제한했다. 장기적으로는 같은 설정으로 모든 parameter access safeguard 우회 구조로 확장한다.
- normal mode에서는 기존 차단을 유지하고, expert mode에서는 개발자가 지정한 CPX 내부 후보 OD의
  raw SDO read/write를 허용한다. write는 기존 command authority 계약을 그대로 따른다.
- expert mode raw write는 `Expert raw SDO write` console log로 식별 가능하게 했다.
- `tests.test_ethercat_parameter_handlers`, `tests.test_typed_configuration` 및 전체 unittest 382개 통과.

## 2026-08-31

### TD-032 CPX IO-Link ISDU Parameter Read/Write 실패 등록

- 실장치 CPX-AP-I-4IOL-M12에서 IO-Link process value는 확인되지만
  `system/io/iol/param_read/write`가 ISDU gateway의 port 선택 단계에서 거부되는 문제를
  TD-032로 등록했다.
- 현재 실패 지점은 `0x2001:02 = 1` SDO write이며, API Fail detail에
  `isdu_step=write port`, `sdo_index=0x2001`, `sdo_subindex=2`, `sdo_value=1`,
  device abort `0x06090030`이 기록되었다.
- 사용자 확인에 따라 센서는 두 번째 물리 포트에 연결되어 있고 `port=1`은 0-base 채널 번호로
  유지한다. process value가 확인되므로 포트 비활성 가설은 낮추고, acyclic ISDU gateway
  sequence와 port의 ISDU service 상태를 별도로 검증하기로 했다.
- 웹 검색으로 Festo CPX-FB36 ISDU Access Object, ifm EtherCAT IO-Link acyclic command와
  Beckhoff IO-Link parameter access 설명을 확인했다. CPX-AP-I-EC의 `0x2001` SDO write 순서는
  직접 확정되지 않았으므로 TD-032에서 ESI/문서/실장치 단계별 검증으로 확정한다.

### IO-Link ISDU gateway 주소 계산 수정

- 실장치 읽기 진단 결과와 사용자 승인에 따라 IO-Link ISDU access object 계산을 module 1
  `0x2001`, module 2 `0x2011` 기준으로 수정했다.
- 실제 request handler, parameter catalog 응답, Virtual CPX gateway dispatch와 Virtual CPX
  ISDU OD 생성 규칙을 같은 기준으로 맞췄다.

### IO-Link gateway 실장치 읽기 진단 완료

- 사용자가 현재 축 상태에서 진행을 승인하고 제어권을 해제한 뒤, 기존 API로 authority를 얻어
  server/restart를 수행했다. PID 14184 → 6172, 15000 listener 재기동을 확인했다.
- 동일 Master의 io0/slave 1에서 `0x2001:02` uint8 read는 값 0으로 성공,
  `0x2021:02` read는 원래 SDO Abort `0x06020000`으로 실패했다.
- 결과는 `.runtime/iol-gateway-probe-result.json`과 `docs/diagnostic/iol_gateway_probe.md`에 기록했다.
  probe 자체는 OD read만 수행했으며 재시작의 기존 device initialization 외에 gateway write나
  센서 ISDU 실행은 하지 않았다. 실제 gateway 주소 계산 변경은 별도 판단으로 남겼다.
- 실행 marker가 소비된 것을 확인하고 server.py의 임시 startup hook을 제거했다.

### IO-Link gateway 일회성 읽기 진단 준비

- 사용자 승인에 따라 기존 Master로 `io0`의 `0x2001:02`, `0x2021:02`만 읽는 임시 진단을
  `scripts/diagnostics/iol_gateway_probe.py`에 추가했다. 일반 EC API 차단은 유지하며
  marker가 있어야 startup에서 한 번 실행한다. 원래 SDO Abort code를 원인 체인에서 기록한다.
- `tests/test_iol_gateway_probe.py` 3개 포함 전체 unittest 377개 및 whitespace 검사 통과.
  테스트 출력의 성공 값은 fake 응답이며 실장치 결과가 아니다.
- 실제 서버 사전 조회에서 Axis 0이 Enable(statusword 0x8637), client 1이 authority 보유 상태였다.
  축 Disable/제어권 해제를 요청했으며 marker 생성과 서버 재시작, 실제 probe는 아직 수행하지 않았다.
- 진단 범위/제약은 `docs/diagnostic/iol_gateway_probe.md`에 기록했다. 완료 후 임시 startup hook을
  제거하며, 실장치 검증 전 gateway 주소를 수정하지 않는다.

### TD-031 Bus 단절 중 장치 조회 및 서버 오류 격리 등록

- 사용자가 AP parameter 20071 읽기 중 RuntimeError traceback과 서버 다운 증상을 보고하여
  status 분류의 transport gating 누락, 미연결 PySOEM SDO의 일반 RuntimeError와 client 오류
  경계를 조사하고 TD-031을 `open`/높음으로 등록했다.
- 오프라인 재현에서 AP 요청의 RuntimeError는 router가 잡아 INTERNAL_FAILURE Fail로 반환했다.
  해당 traceback만으로 실제 프로세스 종료를 확정하지 않았다. 조사 시점에는 PID 14184와
  15000 listener가 존재했지만 이전 재기동 여부/당시 응답성/최초 단절 원인은 미확정으로 남겼다.
- 별도로 JSONDecodeError가 disconnected loop의 OSError-only 경계 밖으로 전파되는
  실제 종료 가능 경로를 재현했다. 이번 AP 요청이 malformed JSON이었다는 의미는 아니다.
- 상세 TD에 원인별 근거, 수정 순서, API/transport/client 경계와 회귀 완료 조건을 기록했다.
  구현 코드 수정, 실장치 접근/설정 변경과 commit/push는 수행하지 않았다.

### RF-015 IO-Link Feedback 디코딩 구현 완료

- 사용자 합의에 따라 DEC-038과 RF-015/API 문서에 포트별 raw/qualifier/decoded 및
  `ok`/`not_configured`/`unsupported`/`invalid_data` 계약을 확정했다.
- `iodd_process_data.py`에서 IODD 기본 숫자/Boolean/flat Record/DatatypeRef와 고정 scale/offset을
  immutable metadata로 준비하고 `process_data.py`가 공통 디코딩한다. 이름/단위는 IODD 및
  공식 표를 사용하고 미지원 구조나 단위를 센서 이름으로 추정하지 않는다.
- `encoder.py`의 input channel을 확장하고 별도 qualifier 배열을 제거했다. feedback/status/
  input-read/output-write snapshot에 공통 process-data 유효성을 전달하여 Bus 단절 시 stale
  값을 정상 측정값으로 보내지 않는다. raw와 output 계약, Virtual Device/Master 경계는 유지했다.
- `tests/test_io_link_decoding.py` 16개와 전체 unittest 374개, whitespace 검사 통과.
  독립 big-endian IEEE754 fixture, 상태 bit/단위, invalid/unsupported, 포트·module·station 격리,
  실장치용 codec과 mock injection parity, XML 재파싱 없음, 조회 API 정합성을 검증했다.
- 4-port snapshot+decode+JSON 로컬 측정 약 0.15ms, UTF-8 14,306 bytes. 동일 fixture에
  5ms/32KiB 회귀 기준을 추가했다. 실센서 대조, 대규모 부하 및 EXE 재빌드는 하지 않았다.
- `.env` 변경, 실장치 mode/ISDU 쓰기, 신규 Dashboard와 commit/push는 하지 않았다.

### RF-015 IO-Link Feedback 디코딩 등록

- 포트별 raw 데이터와 qualifier에 선택된 IODD profile의 측정값·단위·상태 bit를 추가하는
  RF-015를 `planned`로 등록했다. 숫자 profile, 필드 식별자, bit offset과 무효 데이터 처리
  제안 및 구현 전 미확정 사항을 상세 명세에 기록했다.
- IODD metadata → decoder → API encoder 책임 경계를 정리했다. 이번 변경은 문서 등록만이며
  runtime 코드와 Feedback 응답은 변경하지 않았다.

### IO-Link process data profile 선택

- `MOTION_SERVER_IO_<io>_IOL_PORTS`에 선택적 세 번째 항목을 추가했다. 사용자 결정에 따라
  이름 기반 선택을 제거하고 IODD `Condition value`의 숫자로 선택하도록 변경했다.
  생략 시 IODD 문서 순서의 첫 profile을 선택하고 typed config → 포트 binding → module 크기
  산정 및 parameter catalog까지 동일한 선택을 전달한다. 기존 `.env` 값은 변경하지 않았다.
- ESI 이름/ident로 선언한 IO-Link module도 port binding을 인식하도록 보완하고, 알 수 없는
  profile 및 module 용량 초과를 거부한다. 실제 장치 mode 자동 쓰기는 구현하지 않았다.
- 신규 테스트는 두 형식, 문서 순서 기본 선택, 크기가 다른 profile, 포트 간 선택 독립성,
  잘못된 설정, typed config 전달, catalog와 bundled Balluff IODD를 검증한다.
- 숫자는 목록 순번이 아니다. Balluff `:2`는 `P_Vibration_Accel`, `:240`은 `P_Custom_Profile`을
  선택하며, catalog는 숫자와 IODD 이름을 각각 보고한다. 실장치 검증 및 Windows EXE 재빌드는
  수행하지 않았다.
- 숫자 선택 회귀 13개를 포함한 전체 unittest 358개와 whitespace 검사가 통과했다.

### CPX PDO 크기 회귀 수정

- 가상 CPX 도입 후 공통 PDO 크기 계산이 실장치에도 fixed block 크기를 강제하고, 기존 station
  출력 1바이트가 Variant 32의 128바이트 출력을 256바이트로 올리는 원인을 수정했다.
- station 크기를 ESI에 맞추고, PRE-OP에서 module/static ESI mapping을 readback 객체, 순서,
  bit 길이 및 padding과 대조한 뒤 실제 PDO 길이로 Master buffer를 확정한다. 임의 크기 허용이나
  검증 생략, 공개 API 및 가상 OD 모델 변경은 하지 않았다.
- 독립 Variant 32 fixture, IODD 자동 크기 산정 및 실패 경로를 포함한 신규 10개 회귀 테스트와
  기존 테스트를 합쳐 341개가 통과했다. 실장치 구동 검증은 수행하지 않았다.
- Windows Server/Panel 실행 파일을 재빌드하고, frozen Server를 mock CMMT 1축 + IODD 자동
  산정 Variant 32 구성으로 실행하여 runtime `normal`과 TCP status 응답을 확인했다.
  `dist/Motion Server`를 교체하면서 기존 config.txt 3개의 해시 일치를 확인했다.
  이전 패키지는 `backup/Motion Server-before-cpx-pdo-20260831-165836`에 보존했으며
  배포용 압축 파일은 생성하지 않았다.

## 2026-08-28

### Node-RED Sample Motion Sequence

- `05 Sample Motion Sequence`를 전용 Sequence node 없이 기존 Motion Server Request/Feedback node와
  표준 Node-RED Function node의 조합으로 추가했다. 각 이동 명령, feedback 완료 gate, DO/AO 출력과
  DI/AI 조건이 Flow에 독립적으로 노출되어 예제값을 직접 변경할 수 있다.
- 임의 4축 sequence는 2축 이동 → 다른 2축 이동 → 외부 출력 → 외부 입력 조건 대기 → 3축 이동 →
  마지막 1축 이동 순서이며, Stop은 기존 `system/axes/stop` API를 사용한다. import/deploy만으로는
  명령을 실행하지 않는다.

## 2026-08-27

### RF-002 구현 완료

- `02 Axis Control` Dashboard에 데스크톱 Axis Control Panel과 동일한 선택 축 Profile parameters,
  Motion Limits와 Software Position Limits 설정 영역을 추가했다. 현재값과 단위는 axis status로
  초기화하고 command authority 보유 시에만 적용하며, 성공 후 status readback으로 다시 동기화한다.
  위치·속도·활성 목표 표시와 status에서 읽은 세 설정 영역의 실수는 소수점 둘째 자리까지 반올림해
  표시하며 제어 및 chart 원본 데이터는 변경하지 않는다.
- `04 Virtual I/O Simulation`을 Inject 예제에서 전용 Dashboard로 전환했다. 공유 연결 상태와 API
  availability를 표시하고 Mock CPX station/module 선택, DI/AI/IO-Link 입력 주입, module/station reset,
  현재 virtual input 상태 확인을 한 화면에서 제공한다.
- CMMT Axis Parameter Catalog JSON이 약 1.14~1.23 MB로 기존 client output buffer 상한 1 MB를
  초과하여 정상 요청의 연결이 종료되던 문제를 수정했다. 느린 client에 대한 누적 방어는 유지하면서
  정상 catalog 응답을 수용하도록 명시적인 상한을 4 MB로 조정하고 경계 테스트를 추가했다.
- Node-RED Dashboard가 Connection Status node의 초기/change-only 알림을 놓치면 실제 TCP socket은
  연결되어 있어도 미연결로 표시되던 문제를 수정했다. 정상적인 `system/feedback` 수신도 현재 연결의
  확정 근거로 사용하고, socket close/error 및 명시적 Disconnect는 미연결의 확정 근거로 유지한다.
- `01` Dashboard를 기존 Control Panel 상단과 유사한 compact server control bar로 재구성했다.
  Authority toggle, Bus Reconnect, Server Fault Reset, Server Restart, Host/Port, Connect/Disconnect,
  연결 상태와 feedback 기반 Motion Server Status 요약을 한 영역에 통합했다.
- 공통 Flow 통합으로 비어 있던 02번부터 기능 Flow 번호를 연속 배치했다. 최종 구성은 Axis Control 02,
  I/O Control 03, Virtual I/O Simulation 04다.
- `03 I/O Control`을 기존 I/O Control Panel과 유사한 Dashboard로 확장했다. I/O device/module 상태,
  Raw Image, Digital Output, EC/AP/IO-Link catalog와 parameter read/write를 제공하며 Virtual Input
  Simulation 명령은 제외하여 `04 Virtual I/O Simulation`과 책임을 분리했다.
- 별도 Parameter Access Flow를 제거했다. Axis parameter catalog/read/write/save는 `02 Axis Control`로,
  I/O EC/AP/IO-Link parameter는 `03 I/O Control`로 통합하고 Virtual I/O Simulation은 04번으로 변경했다.
- Windows non-blocking socket의 `WSAEWOULDBLOCK(10035)`을 연결 단절로 오인하지 않도록 수신 대기와
  송신 backpressure를 분리했다. 송신 데이터는 client별 buffer에 보존하고 부분 전송을 다음 server
  cycle에 이어서 처리한다.
- Axis Dashboard를 데스크톱 Axis Control Panel의 단일 축 화면과 유사하게 확장했다. 첫 feedback의
  축 수로 선택 목록을 제한하고 16-bit Statusword Lamp/CiA402 상태, 현재·목표 위치, 현재 속도,
  목표 위치와 Profile Velocity 입력을 표시한다. Enable, Disable, Run, Stop, Homing, Fault Reset,
  Refresh 및 누르는 동안만 동작하는 Jog −/+를 기존 Axis API에 연결했다. 위치·속도 graph는 선택한
  축만 표시하고 축 선택 변경 시 이전 축의 graph 이력을 초기화한다.
  Jog는 버튼 release, pointer leave와 pointer cancel에서 모두 정지하도록 구성했다.
  Target Position과 Profile Velocity 입력값은 feedback의 임시값이나 고정 fallback을 사용하지 않고
  선택 축의 `system/axis/status` 응답만 반영하도록 책임을 분리했다.
- connection/status와 authority Flow를 하나의 공통 Flow로 통합하고 IP/Port, Connect/Disconnect,
  Request/Release Authority, 연결 및 authority 상태를 표시하는 FlowFuse Dashboard를 추가했다.
  Connection Control node를 추가하여 수동 Disconnect 후에는 다음 Connect까지 자동 재연결을 중지한다.
  공통 Flow가 Dashboard Base/Theme을 소유하고 Axis Flow가 이를 재사용하도록 정리했으며 Node-RED
  자동 테스트 7개를 통과했다.
- Axis example Flow에 명시적인 FlowFuse Dashboard Theme을 추가하고 Page가 Base와 Theme,
  Group이 Page, Chart가 Group을 참조하는 전체 구성 관계를 자동 테스트로 고정했다.
- 독립 `reference_clients` 아래에 재사용 가능한 최소 Python client와 Node-RED package를 구현했다.
  Python client는 thread-safe correlation, raw Success/Fail 반환, bounded feedback queue, timeout,
  disconnect pending 실패, 1초 재연결과 authority 비복원 계약을 제공한다.
- Node-RED에는 Connection Config, Connection Control, Request, Feedback, Connection Status 5종의
  공통 node를 구현했다. `01` connection/authority는 공통 기반 Flow로, `02`~`04`
  Axis/I/O/parameter/Virtual I/O는 기능 Scenario Flow로 구성했다. `01`만 Connection Config와
  Dashboard Base/Theme을 소유하고 다른 모든 Flow가 이를 공유하여
  여러 Flow를 함께 사용해도 TCP 연결과 command authority가 중복되지 않는다.
- Axis Dashboard에는 첫 feedback 기준으로 축 범위를 고정하고 선택 축 actual position/velocity,
  축 이름 fallback, 500 sample 제한과 축 선택/연결 단절 시 초기화를 반영했다.
- mock Motion Server를 대상으로 Python `system/server/status`와 `system/feedback` smoke test를
  통과했다. 전체 Python unittest 329개, Node-RED test 7개, production dependency audit 0건,
  Python wheel/Node-RED tarball clean install, source compile, Node syntax와 whitespace 검사를 통과하여
  `RF-002`를 완료 처리했다.

### 설계 보완

- `RF-002`는 재사용 가능한 최소 Python client 모듈과 Node-RED의 공통 node 및 scenario flow를
  분리하기로 확정했다. 두 결과물은 새 `reference_clients` 폴더 아래 독립 installable package로
  구성하며 기존 Control Panel client와 장비 자료용 `Reference` 폴더는 변경하지 않는다. Python에서
  scenario별 script를 중복 구현하지 않는다. 공통 모듈은 TCP
  JSON-lines 연결, request id correlation,
  response/feedback 분리, timeout과 연결 단절 처리만 담당하며 authority, motion, I/O와 parameter
  access의 실행 순서는 Node-RED flow 또는 Python client 외부 application에 둔다. 모든 API를 Python method로 감싸는 범용 SDK와 application
  업무 로직은 범위에서 제외한다. 연결 단절 시 미완료 요청은 모두 실패 처리하고 자동 재전송하지
  않으며, 재연결 후 필요한 동작은 application이 새 요청으로 명시하도록 확정했다. 연결 단절로
  해제된 command authority도 자동 복원하지 않고 scenario가 server 상태 확인 후 명시적으로 다시
  요청한다. 비동기 feedback은 전용 queue에 저장하고 scenario가 `get_feedback()`으로 소비하며,
  TCP 수신 thread에서는 사용자 callback을 직접 실행하지 않기로 확정했다. queue 포화 시 가장 오래된
  feedback을 제거하고 최신 값을 유지하되 request response는 별도 경로에서 손실 없이 처리한다.
  queue 기본 크기는 100개로 하고 client 생성 인자로만 조정한다. 공개 API는 동기 `request()`로
  유지하면서 여러 thread의 동시 호출을 지원하고, 송신 직렬화와 고유 `request_id`별 독립 대기를
  제공한다. client는 message 복사본에 session prefix와 증가 번호 기반 `request_id`를 자동 부여하며
  caller의 직접 지정은 거부하고 재연결 후에도 번호를 계속 증가시킨다. `async/await` API는 초기
  범위에서 제외한다. 기본 request timeout은 5초이며 client와
  개별 요청에서 변경할 수 있다. timeout된 pending 요청과 지연 response는 폐기하되 연결은 유지하고,
  장시간 recovery 명령은 scenario가 더 긴 timeout을 지정한다. `start()` 이후 최초 연결 및 단절 후
  재연결은 기존 Control Panel과 같은 고정 1초 주기로 background에서 수행한다. 미연결 요청은 즉시
  실패하고 `wait_connected()`와 `stop()`으로 application이 연결 대기와 종료를 제어한다. 단절 시
  feedback queue를 비우고 재연결 후 새 feedback만 제공하며 연결 상태와 마지막 오류는
  `is_connected`와 `last_error`로 별도 조회한다. 서버 `Fail`은 정상 API response로 반환하고 Python
  exception은 client 자체의 연결, timeout과 사용 실패에만 사용하며 Failure code별 exception 계층은
  만들지 않는다. Node-RED Custom Node는 Connection, Connection Control, Request, Feedback,
  Connection Status 5종으로
  제한하고 상태 조회, authority, Axis, I/O, parameter와 simulation은 scenario Subflow/Flow로
  구성한다. API command마다 Custom Node를 만들지 않고 반복 사용성이 확인된 Subflow만 추후 승격한다.
  Request node는 `msg.payload.cmd`만 command 식별자로 사용하고 caller topic/property를 보존하며,
  Feedback과 Connection Status만 고정 topic을 출력한다. Request 출력은 서버 Success/Fail response와
  client transport failure의 2개로 분리한다. 원본 request payload는 복제하지 않고 caller property만
  보존하며 client error에는 request id와 command를 포함한 최소 정보만 제공한다. Connection은 Config
  Node로 구현하여 이를 선택한 node가 하나의 TCP 연결과 authority/correlation 상태를 공유하고,
  여러 서버는 별도 Config로 격리한다. Config는 host, port와 기본 5초 timeout을 제공하고 Request
  Node만 optional timeout override를 가지며 1초 재연결 주기는 UI에 노출하지 않는다.
  Connection Status는 초기 snapshot과 connected 값 변경 시에만 connected/last_error를 출력하고 반복
  재연결 시도는 event로 내보내지 않는다.
  Example은 connection/status와 authority를 하나의 공통 기반 Flow로, Axis, I/O, parameter와
  Virtual I/O simulation을 기능 Scenario Flow로 제공한다. 공통 Flow만 Connection Config와 Dashboard
  Base/Theme을 소유하고 나머지 Flow가 이를 참조하여 함께 import해도 TCP 연결, Dashboard와 authority가
  중복되지 않게 한다.
  Axis flow에는 선택 축의 actual position/velocity graph를 포함하고 상태 변경
  명령은 수동 입력으로만 실행한다. Dashboard는 `@flowfuse/node-red-dashboard`의 `ui-chart`를 사용하고
  legacy dashboard package는 지원하지 않는다. Axis graph는 모든 feedback에서 선택 축 값만 사용해
  최근 500개 sample을 유지하고 축 선택 변경과 단절 시 초기화하며 첫 feedback의 축 수와 status
  name/fallback으로 선택 범위를 구성한다.
- `TD-030` 검토 중 Mock CMMT가 선택된 `PDO_Configuration`을 Master runtime, OD Model과 Bridge에
  직접 주입하여 cyclic PDO 변환은 수행하지만, 실축의 PRE-OP PDO assignment/mapping SDO write와
  readback 검증을 우회하는 것을 확인했다. `PDO_Configuration` 주입은 변환 규칙일 뿐 device
  configuration을 대체하지 않는 것으로 확정하고, 기존 CMMT profile sequence를 Mock에서도
  실행하는 S08을 TD-030에 추가했다. 이 항목 완료 전까지 TD-030 상태를 `in_progress`로 되돌렸다.

### 등록

- `TD-030`을 등록하여 MockSlave가 소유한 PDO encode/decode를 MockMaster 측으로 이동하고
  PySOEM과 동일한 `prepare -> send -> receive` 직렬화 경계로 정렬한다. MockSlave는 raw PDO/SDO
  endpoint로 축소하되 TD-029의 VirtualOdBridge 및 Model_Update 경계를 유지하며, RF-001 구현과
  EtherCAT frame simulation은 범위에서 제외한다. 현재 구조에 Virtual CPX를 먼저 결합한 뒤 다시
  분리하는 재작업을 막기 위해 TD-030을 RF-001의 명시적인 선행 작업으로 확정했다.

### 완료

- `RF-014`에서 최초 구현 시 `system/simulation/io/input_read`, `input_write`, `input_reset` API를
  추가했다. 현재 계약에서는 read를 일반 `system/io/input_read`로 통합하고 simulation write/reset만
  mock backend에서 동작한다. command authority와 독립적으로 DI boolean, AI raw integer와
  IO-Link module raw input payload를 RF-001 Virtual CPX input state에 주입한다. 값은 다음 PDO
  cycle부터 기존 feedback에 반영되며 module/station reset과 bus reconnect/server restart에서
  초기화된다. IO Control Panel은 mock backend에서 Simulation UI를 표시한다. 다중
  station 격리, 정책/target 거부와 panel 상태 보존을 포함해 전체 unittest 319개를 통과했다.
- `RF-001`에서 station ESI와 설정된 AP module ESI를 기반으로 `VirtualCpxOdModel`, metadata 기반
  `VirtualApModule`과 `VirtualCpxApDevice`를 구현했다. 설정 크기에 맞는 고정
  `0x6F00`/`0x7F00` PDO block만 활성화하고 Mock PRE-OP에서 실장치와 같은 module ident,
  assignment/mapping 및 process-image 검증을 수행한다. DO/AO/IO-Link output은 OD process image를
  `Model_Update`에서 해석하며 DI/AI/IO-Link input은 독립 상태로 보고하여 자동 loopback을 하지
  않는다. AP/ISDU는 gateway dispatch 경계까지만 제공하고 parameter device와 공개 input injection
  API는 RF-013/RF-014 범위로 유지했다. 완료 리뷰에서 ESI `DefaultData`/`DefaultValue` 초기값 반영과
  input/output channel·datatype 범위 검증을 보완했다. Axis/IO 혼합 runtime을 포함한 RF 전용 테스트
  10개와 전체 unittest 309개, source compile 및 diff whitespace 검사를 통과했다.
- `TD-030`에서 Mock/PySOEM 공통 `MasterPdoRuntime`을 추가하고 RxPDO/TxPDO 객체, PdoCodec과
  prepared/transmitted/received raw buffer를 Master 측으로 통일했다. 두 backend는 strict
  `prepare -> send -> receive` phase와 immutable output snapshot을 사용한다. MockSlave는 raw
  PDO/SDO endpoint로 축소하여 `exchange_processdata()`에서 TD-029의
  `OD -> Model_Update -> OD` 경계만 수행한다. 다중 slave raw input 선검증, in-place TxPDO decode,
  snapshot, lifecycle, WKC와 timing parity를 자동 테스트했다.
- `TD-030-S08`에서 Mock PRE-OP connect도 기존 DeviceProfile의 process-image 준비 sequence를
  실행하도록 연결했다. CMMT ESI array datatype을 subindex별 Virtual OD entry로 확장하고, virtual
  identity 확인, PDO assignment/mapping SDO write, readback 검증과 Master mapping 확정을
  PySOEM startup과 정렬했다. identity mismatch cleanup 및 mapping OD 상태 회귀 테스트를 포함해
  전체 unittest 299개, source compile과 diff whitespace 검사를 통과하여 TD-030을 완료했다.

## 2026-08-26

### 설계 확정

- `RF-001`의 Virtual CPX를 ESI/`CPXApModule` metadata 기반 공통 `VirtualApModule` 구조로
  확정했다. 실제 ESI와 같은 `0x6F00`/`0x7F00` 16-byte block OD, 독립 input state, raw IO-Link
  process data와 Model_Update 경계를 사용하고 자동 loopback은 하지 않는다. I/O reset/restart는
  RF-003, 상세 Diagnostic은 RF-012, AP/ISDU parameter device는 RF-013, 공개 Simulation API는
  RF-014로 분리했다.

### 등록

- `RF-014`를 등록하여 Control Panel과 외부 simulator가 Virtual CPX의 DI/AI/IO-Link input을
  조작할 수 있는 별도 Simulation API를 후속 구현한다. RF-001은 module input state와 내부
  injection 계약까지만 담당하며 일반 운전 API, MockSlave와 OD Bridge에는 simulation 의미를
  추가하지 않는다.
- `RF-013`을 등록하여 Virtual CPX의 gateway OD 뒤에 실제 AP module parameter 공간과 IO-Link
  Device ISDU parameter 공간을 가진 하위 가상 장치를 후속 구현한다. RF-001은 station OD,
  process image와 gateway 전달 기반까지만 담당하고, RF-004의 APDD catalog 기능과도 분리한다.
- Linux 4축 Motion Server에 Windows Axis Control Panel을 연결해도 시작 시 1축 fallback UI가
  유지되는 사례를 확인했다. 기존 TD-024 범위와 동일하므로 중복 TD를 만들지 않고 재현 증거,
  endpoint 변경 시 동적 재구성 완료 조건과 높은 우선순위를 추가했다.
- `TD-027`을 등록하여 Axis/IO Control Panel의 Motion Server runtime·Diagnostic 상태 모니터링과
  Axis Panel Motion Tab의 선택 축 Fault/Alarm 및 Drive 오류 상세 표시 누락을 함께 추적한다.

### 완료

- `TD-029`에서 `VirtualOdBridge`를 `device.virtual_device` 공통 영역으로 이동하고 SDO의
  index/sub-index와 `PDO_Configuration`의 raw RxPDO/TxPDO mapping을 하나의 OD Model에
  연결했다. MockSlave는 실축과 동일한 `DeviceProfile.pdo_codec`으로 PDO 객체와 raw payload를
  변환하고 Bridge는 장치별 PDO 객체나 codec을 참조하지 않는다.
  Virtual Servo의 PDO 직접 참조와 OD write callback을 제거하고 Model_Update 시점에 현재 OD를
  반영하도록 변경했다. `MockSlave`는 `RxPDO -> OD -> Model_Update -> OD -> TxPDO` 순서만
  조정하며 Servo 패키지에 의존하지 않는다. OD 값 codec은 CMMT PDO와 Virtual SDO가 공유하며
  전체 unittest 289개가 통과했다.
- `TD-028`에서 `VirtualOdBridge`에 있던 CMMT reset/save role 분기와 virtual reset sequence를
  제거했다. 장치 내부 반응은 Virtual Servo로 이동했으며 Motion Server/CMMT DeviceProfile의
  실축·가상축 공통 sequence는 변경하지 않았다. Bridge purity 및 기존 동작 회귀를 포함한
  전체 unittest 286개가 통과했다.
- `TD-024`와 `TD-027`을 통합 구현했다. Axis Panel의 축 수 확인용 임시 TCP 연결과 1축 fallback을
  제거하고 상시 연결의 첫 feedback으로 topology를 한 번 확정한 뒤 full status로 metadata를
  보완한다. 정상·Bus 단절·초기화 실패 feedback에 공통 Server health와
  `process_data_valid`를 추가했으며 Axis/IO Panel에 동일하게 표시한다. 선택 축 status는 tab 전환,
  health 변경과 recovery 결과에 맞춰 요청하고 Motion Tab Error에 활성 Diagnostic과 Drive 오류를
  결합한다. 초기 Axis 0 status 3회 및 tab 전환 status 2회 요청을 동일 축 request 병합으로
  제거하고 명시적인 health/recovery/Refresh만 강제 재조회하도록 보완했다. 전체 unittest
  284개가 통과했다.
- `TD-022`에서 Motion Server startup INFO를 server/runtime field 계약으로 분리했다. DC와 phase
  lock, CSP startup mode의 실제 활성 조건에 따라 detail을 포함하고 축별 scale/status/position
  배열을 제거했다. formatter는 typed configuration만 사용하며 정상 listening 로그는 bind
  endpoint만 남겨 초기화 요약의 backend/axes 중복도 제거했다.
- `TD-020`에서 Motion Server image/container를 `motion-server:dev`/`motion-server`, Axis/IO
  Panel 공용 image를 `motion-server-control-panel:dev`, Compose project를 `motion-server`,
  systemd unit을 `motion-server.service`로 직접 전환했다. 운영 script의 legacy fallback을
  제거하고 일회성 cleanup 절차와 legacy identifier 검사를 추가했다. 전체 unittest 265개와
  Compose render 검사는 통과했지만 생성 unit의 `${COMPOSE_ENV_FILE}`을 systemd가 먼저 빈 값으로
  확장하여 service 기동이 실패했다. 중간 변수를 제거하고 Bash command substitution을 직접
  사용하도록 수정한 뒤 회귀 테스트를 266개로 늘렸으며 Linux에서 신규 service와 container의
  정상 기동을 재확인하여 TD-020을 완료했다.
- `TD-019`에서 GitHub repository를 `IlgonKo/motion-server`로 rename하고 Windows/Linux
  repository root를 각각 `C:\Users\Festo\Documents\motion-server`와
  `/home/festo/Documents/motion-server`로 전환했다. 대상 Git checkout과 `.env`를 삭제할 수 있는
  Windows archive sync를 제거하고 Linux update를 Git clone/pull로 통일했다. Windows clean clone의
  전체 unittest 265개와 Linux 새 경로의 실제 Motion Server 구동을 확인했다.

- `RF-005` 실축 cable reconnect에서 OP 진입 후 동기 SDO parameter refresh가 cyclic PDO를
  중단하여 WKC가 `5/15`로 유지되고 Axis Fault Reset RxPDO가 전달되지 않는 문제를 확인했다.
  recovery refresh를 PRE-OP으로 이동하고 OP 진입 후 expected WKC 3회 연속 확인을 완료 조건으로
  추가했다. 수정 후 CMMT 4축과 CPX-AP-I-EC 1대 구성에서 cable 분리, 기존 TCP/authority 유지,
  Bus reconnect와 별도 Axis fault-reset을 검증했다. 최종 runtime `normal`, WKC `15/15`, 활성
  Diagnostic 없음이 확인됐으며 전체 unittest 265개가 통과했다.
- 같은 실축 구성에서 Axis 0 restart를 실행하여 restart command 전 전체 축 Controlword `0x0007`,
  Statusword state `0x0023`을 확인했다. 13.27초 후 WKC `15/15`로 recovery가 완료됐고 자동 enable
  및 motion 재개 없이 다른 Axis의 CiA 402 Fault가 별도 fault-reset 대상으로 유지됐다.
- 전 축 Operation Enabled 상태에서 Axis 1 restart를 추가 검증했다. restart 명령이 전 축을
  Controlword `0x0007` 및 Statusword state `0x0023`으로 전환한 뒤 장치를 재시작했고 11.649초
  후 WKC `15/15`로 내부 Bus recovery를 완료했다. 성공한 restart의 예상 transport 단절은 Bus
  Fault를 만들거나 별도 Bus reconnect를 요구하지 않는 계약으로 확정하고 RF-005를 완료했다.
- Windows launcher가 이전 실행에서 process environment에 투영한 Motion Server 설정을 다음 실행에
  재사용하지 않고 현재 `.env`를 다시 읽도록 정리했다. project root `PYTHONPATH` 중복을 제거하고
  전체 경로 대신 resolved project root만 출력하도록 TD-021을 완료했다.
- 실제 CMMT identity/profile 불일치가 일반 `RuntimeError` traceback으로 노출되는 초기화 오류 경계
  개선을 TD-026으로 등록했다.

## 2026-08-25

### 완료

- `RF-005` 완료 리뷰 보완으로 Axis restart 전에 전체 Axis homing/trajectory 중단, 위치 hold 및
  disable을 강제하고 자동 motion 재개를 금지했다. 정상 상태 Bus reconnect를 거부하고 연속 WKC
  mismatch 뒤 slave 상태 확인으로 cable disconnect fallback을 추가했다. recovery worker 없이
  TCP/authority는 유지하되 동기 recovery 동안 다른 API 처리가 일시 정지하는 계약과 best-effort
  timeout 한계를 문서·Control Panel에 명시했다. 전체 unittest 258개가 통과했다.
- `RF-005-S05`에서 typed `RecoveryType`과
  `refresh_after_recovery(runtime, recovery_type, affected_axes)` TD-025 연결 경계를 추가하고
  Bus reconnect 전체 Axis/Axis restart 단일 Axis 계약을 검증했다. startup/operational
  reconnect Diagnostic 처리를 통합하고 recovery 전체 timeout 및 OP 전후 실패 상태를
  보완했으며 API·시험·TD-025 문서의 폐기된 reset 계약을 정리했다. 전체 unittest 255개와
  source compile 및 diff 검사가 통과했다. RF-005는 실축 검증 전까지 `in_progress`로 유지한다.
- `RF-005-S04`에서 Axis restart를 요청 전송 즉시 성공하던 방식에서 대상 slave 재발견,
  PySOEM process image 재구성, 전체 Axis mode/CSP 설정 복원, OP 진입과 대상 Axis parameter
  refresh까지 완료한 뒤 응답하는 동기 recovery로 전환했다. 진행 중에는 전체 Bus motion을
  제한하며 Mock/PySOEM이 같은 coordinator를 사용한다. timeout과 단계 실패는
  `AXIS_RESTART_FAILED`로 유지하고 이후 Bus reconnect와 Axis fault-reset으로 clear 가능한
  경로를 연결했다. 전체 unittest 251개가 통과했다.
- `RF-005-S03`에서 PySOEM/Mock cyclic transport 오류를 `BUS_DISCONNECTED`와
  `BUS_CONNECTION_LOST` Fault로 전환하고 runtime, DeviceManager, cache/controller/topology,
  TCP client 및 authority를 유지하는 disconnected service loop를 구현했다. Bus reconnect를
  같은 runtime의 PRE-OP/process image/Axis mode/OP/전체 parameter refresh가 끝난 뒤 응답하는
  동기 coordinator로 변경했으며 startup 실패 reconnect도 기존 TCP 연결에서 새 runtime으로
  전환한다. 실패는 `BUS_RECONNECT_FAILED`로 유지한다. 전체 unittest 248개가 통과했다.
- `RF-005-S02`에서 Diagnostic source/source type별 활성 Fault 조회와 일괄 acknowledge를
  구현하고 Server/Bus/Axis/Axes fault-reset을 실제 Diagnostic 수명 주기와 Axis CiA 402
  복구에 연결했다. WKC Fault의 전역 runtime `FAULT` 전환 및 latching 제한, Axis Fault의
  해당 축 한정 제한과 상태별 안전/recovery API 허용 행렬을 적용했다. 전체 unittest 246개가
  통과했다.
- `RF-005-S01`에서 `ServerSession` 소유의 `ServerRuntimeState`를 추가하고 server/bus status에
  노출했다. Bus reconnect 및 Axis restart timeout 설정을 추가하고 Initialization recovery
  scope를 `BUS_RECONNECT < SERVER_RESTART`로 단순화했다. 배포 전 호환성 원칙에 따라
  server/axis/axes reset API와 Server reset lifecycle을 제거하고 fault-reset 명칭으로 API,
  Control Panel 및 테스트를 전환했다. 전체 unittest 239개가 통과했다.
- `TD-018` 완료 리뷰의 P1을 반영하여 cache/unit/MotionController projection과 server state
  생성이 끝난 뒤에만 Initialization 성공과 Fault resolve를 확정하도록 수정했다. 후처리 실패는
  runtime을 정리하고 `DEVICE_INITIALIZATION_FAILED` degraded 상태로 전환한다. `0x6081` OD
  readback은 첫 cyclic exchange 전에 RxPDO command에 동기화하고 Axis restart와 공통 helper를
  사용하도록 정리했다. 실패 주입과 실행 순서 검사를 포함한 전체 unittest 238개가 통과했다.
- `TD-018-S05`에서 Initialization API와 server log가 Cause Definition Registry의 동일한
  stage/cause/message를 사용하도록 통일했다. 단계별 오류 주입, 같은 시각의 Fault 생성,
  reconnect의 latching Fault resolve-only 동작, reset/reconnect의 DiagnosticManager 소유권
  차이와 CPX layout/PDO catalog mismatch를 자동 검증했다. 전체 unittest 236개와 source
  compile 및 diff 검사가 통과하여 `TD-018`을 완료했다.
- `TD-018-S04`에서 Diagnostic/InitializationStatus/optional runtime을 소유하는 ServerSession과
  runtime 없는 degraded TCP server를 구현했다. 확정 allowlist와 recovery scope를 적용하고
  server/bus status를 typed/nullable 계약으로 전환했으며 legacy initialization 문자열 상태를
  제거했다. 실제 degraded listener 통합 검사를 포함한 전체 unittest 230개와 6축 정상 startup
  smoke가 통과했다.
- `TD-018-S03`에서 device model build, runtime creation, bus connection과 device initialization
  경계를 분리하고 stage 우선 cause mapping을 구현했다. CPX layout/PDO catalog와 필수 parameter
  readback은 typed cause로 전달하며 runtime factory의 부분 생성 cleanup과 원래 오류 보존 계약을
  적용했다. 전체 unittest 224개와 source compile, diff 검사 및 6축 Mock staged startup smoke가
  통과했다.
- `TD-018-S02`에서 port 전용 Bootstrap configuration과 한 번만 읽는 immutable configuration
  snapshot을 도입했다. 전체 typed configuration 실패도 bootstrap endpoint와 typed failure를
  가진 Application으로 보존하고, Motion Server bind host 설정/CLI를 제거하여 `0.0.0.0` 상수로
  고정했다. 관련 회귀 검사 40개와 전체 unittest 215개, source compile 및 diff 검사가 통과했다.
- `TD-018-S01`에서 Initialization stage/cause/failure/status와 Cause Definition Registry를
  구현했다. `DEVICE_MODEL_BUILD` 단계 명칭, 복구 범위 계층과 상태 불변 조건을 단일 typed
  model로 확정했으며 S01 단위 테스트 10개를 포함한 전체 unittest 210개와 source compile,
  diff 검사가 통과했다.
- `TD-014` 후속 보완으로 Windows 환경변수의 대소문자 변형을 설정 파일의 canonical
  key로 병합하여 PowerShell JSON projection 충돌을 제거했다. PowerShell 5.1/7.x
  호환 변환과 실패 시 실행 중단을 적용하고 회귀 검사를 포함한 전체 unittest 194개가
  통과했다.
- `TD-023` 완료 리뷰에서 전체 CMMT PDO mapping과 required Non-PDO OD를 교차 확인했다.
  유일한 중복인 `0x6081 Profile velocity`를 Non-PDO 계약과 preset에서 제거하고 PDO
  schema 소유로 정리했다. Bus reconnect는 runtime 재생성 계약으로 단순화하고 Virtual
  device reset은 선택된 Non-PDO configuration을 복원하도록 보완했다. 전체 unittest
  196개, source compile과 diff 검사가 통과했다.
- `TD-023-S06`에서 Device OD readback을 원본으로 하는 typed
  `AxisParameterRuntimeCache`를 추가했다. startup·설정 변경·Mock Axis restart에서 cache,
  unit conversion과 MotionController 제한을 동기화하고 mutable server state의 중복
  parameter 필드를 제거했다. 범용 cache 관리는 `TD-025`로 분리했다.
- Profile 설정의 여러 SDO write 중 일부가 실패해도 실제 readback으로 cache와
  `0x6081` RxPDO command를 재동기화한 뒤 Fail을 반환하도록 보완했다.
- PySOEM Axis restart 후 cache refresh는 TD-023에서 분리했다. restart 완료 감지와
  EtherCAT recovery는 RF-005, 완료 통지 이후 OD refresh와 invalid 처리는 TD-025가
  담당하도록 문서 경계를 확정했다.
- startup 필수 cache 항목인 user position unit과 converting unit readback 실패를
  initialization error로 변경했다. Software position limit은 필수가 아니므로 기존 안전
  fallback 정책을 유지했다.
- startup 필수 OD를 unit과 exponent로 한정했다. Profile/motion limit 실패는 0 기반
  fallback으로 계속하며, motion/software limit 부분 write 실패도 가능한 readback으로
  cache와 제어 projection을 동기화한 뒤 Fail을 반환하도록 보완했다.
- `TD-023`에서 required non-PDO OD 존재 계약과 code-defined Virtual CMMT commissioning
  configuration catalog를 분리했다. `.env`는 값 정의 없이 preset만 선택하며 6축은
  slave 0~2 `linear_mm`, 3~5 `rotary_deg`를 선택한다.
- CMMT 설정 파일에 섞여 있던 서버 공통 initial motion mode를 메인 설정으로 이동하고,
  코드에서 더 이상 사용하지 않는 `MOTION_SERVER_CSP_COUNTS_PER_UNIT` 잔재를 제거했다.
  CSP interpolation mode와 velocity offset도 현재 전 축 공통 정책에 맞춰 메인 설정과
  `MotionConfig`로 이동하고 CMMT 설정에는 PDO와 Non-PDO preset 선택만 유지했다.
- Mock Virtual OD만 선택 configuration으로 초기화하고 startup motion-limit 덮어쓰기를
  제거했다. mock/실축 모두 정상 시 device OD readback으로 runtime 제한을 구성한다.
- legacy server motion-limit/PP jerk 환경변수와 CLI를 제거하고 CSP jerk를 메인
  `MOTION_SERVER_CSP_JERK` 및 `MotionConfig.csp_jerk`로 분리했다.
- configuration 완전성·ESI 자료형·값 범위·slave 선택, Virtual OD 초기화/lifecycle,
  startup overwrite 부재와 legacy 제거 검증을 추가했으며 전체 unittest 193개가 통과했다.

## 2026-08-24

### 등록

- `TD-024`를 등록하여 Axis Control Panel 시작 시 축 수 확인용 임시 연결과 상시 연결이
  중복되고 Windows 서버에 `WinError 10054`가 남는 문제를 추적한다.

### 완료

- CMMT에서 PDO configuration 외부의 Motion Server 필수 OD 계약임을 명확히 하기 위해
  `required_od.py`를 `required_non_pdo_od.py`로 변경하고 관련 type, 함수와 profile 계약을
  `required_non_pdo_od_*` 명칭으로 통일했다.
- `TD-014` 완료 후 전체 리뷰에서 발견된 DC 비활성 runtime 경계, 축별 CMMT CSP 설정,
  composition root projection, 초기 motion mode validation과 cold-import 검증을 보완했다.
  pre-history 중복과 잔여 코드도 정리했다. Windows launcher를 Application entrypoint로
  수정하고 loader 원본 오류를 보존했다. 프로젝트 외부 작업 폴더에서도 configuration을
  찾도록 보완했으며 전체 unittest 182개와 실제 실행 smoke를 통과했다.
- `TD-014-S07`에서 import-time `motion_server/config.py`, active configuration,
  environment backfill과 전역 CMMT profile을 제거했다. CLI/PDO 계약을 독립 module로
  분리하고 모든 축 동작이 runtime instance profile을 사용하도록 전환했으며,
  Windows/Linux entrypoint와 import isolation 검사를 포함한 전체 unittest 171개가
  통과하여 TD-014를 완료했다.
- `TD-014-S06`에서 derived velocity 계산·설정·API·UI를 제거하고 필수 TxPDO actual
  velocity만 사용하도록 정리했다. `configured_index`와 mock axis type/user-unit 전용
  설정도 제거하여 가상/실제축이 같은 device profile OD/unit을 사용하며, 재도입 방지
  정적 검사 2개를 포함한 전체 unittest 168개가 통과했다.
- `TD-014-S05`에서 전역 logging 상수와 `status_log()`, state의 `tx_history`를 제거하고
  runtime-owned `RuntimeLogger` 및 optional bounded pre-logging을 도입했다. 비활성 시
  buffer/기록을 만들지 않고 활성 시 non-command event에 이전 cycle snapshot을
  첨부하며 command log는 제외한다. 계약 테스트 3개를 포함한 전체 unittest 166개와
  source compile 검사가 통과했다.
- `TD-014-S04`에서 CMMT/CPX typed device instance config를 공통 profile factory에
  주입했다. CMMT PDO와 CPX module/IOL 설정의 장치 내부 환경 변수 재해석을 제거하고
  mock/PySOEM이 같은 CMMT profile 설정을 소비하도록 통일했으며, profile projection
  테스트를 포함한 전체 unittest 163개와 source compile 검사가 통과했다.
- `TD-014-S03`에서 CLI `Namespace`의 runtime 전달을 제거하고 server, EtherCAT,
  motion, logging 및 Bus device typed projection을 TCP loop, runtime/state factory에
  주입했다. feedback/socket/cycle/DC/motion 설정의 전역 의존을 제거하고 startup
  log의 장치 상태 및 비활성 DC 세부값도 정리했으며 전체 unittest 162개와 source
  compile 검사가 통과했다.
- `TD-014-S01`에서 immutable server, EtherCAT/cycle/DC, motion, logging 및 CMMT/CPX
  instance configuration model과 builder/validation을 추가했다. 기존 runtime은 아직
  기존 경로를 유지하며 typed configuration 테스트 5개와 전체 unittest 160개가 통과했다.
- `TD-014-S02`에서 명시적 `ConfigurationSource`와 `MotionServerApplication` composition
  root를 도입하고 일반/Windows entrypoint를 같은 1회 configuration 생성 경로로 연결했다.
  복수 application 격리와 runner 경계 테스트를 포함한 전체 unittest 162개가 통과했다.
- `TD-006`에서 file parser, environment overlay와 typed Bus model을
  `configuration` package로 분리했다.
- Motion Server와 Windows packaging이 동일한 `ConfigurationModel` 및 `BusConfig`를
  사용하고, Bus에 포함된 profile의 장치 설정만 공통 parser로 로드하도록 통일했다.
- Linux Compose, Windows PowerShell과 CMMT sync probe의 독자 parser도 제거하고
  공통 configuration CLI/model의 projection을 사용하도록 전환했다.
- ROS의 프로젝트 `.env` 및 Bus 독자 parser를 제거하고 공통 model 연동과 ROS 전용
  설정은 RF-008 후속 범위로 기록했다.
- continuation, indexed axis/I/O Bus, 오류 설정, 우선순위와 Windows parity를 검증하는
  설정 model 테스트 6개를 추가했다.
- TD-006 전체 리뷰 후 unittest 155개, source compile, 공통 configuration CLI,
  PowerShell projection과 Linux shell 문법 검사가 통과했다.

## 2026-08-21

### 완료

- `TD-005-S11C`에서 파일·함수 단위 broad catch allowlist와 Exception mapping, legacy 제거, handler 직접
  송신 금지 정적 검사 4개를 추가했다.
- broad catch 승인 목적과 변경 절차를 API error boundary 계약으로 문서화하고 최초 error point
  inventory를 migration 완료 snapshot으로 전환했다.
- 전체 unittest 149개와 source compile 검사가 통과하여 `TD-005`를 `complete`로 종결했다.
- `TD-005-S11B2B`를 완료하여 Axis motion/state/settings, jog, homing, trajectory와 parameter-save의
  요청 결과를 data 반환/typed Exception/`PartialFailure` 계약으로 통일했다.
- router의 `_RequestCaptureConnection`, legacy 판별과 `_operation_result` 임시 저장을 제거했다.
  요청 handler/control 계층의 직접 송신도 제거되어 request boundary만 최종 envelope를 한 번 송신한다.
- 전체 unittest 145개와 source compile 검사가 통과했다. S11B를 더 세분화하지 않고 다음 단계는
  broad catch 및 정적 계약 검사를 마무리하는 `TD-005-S11C`다.
- `TD-005-S11B2A`에서 router의 unknown/advanced-only/authority/initialization 거부와 command registry의
  selector/미구현 검증을 legacy 송신 대신 typed Exception으로 전환했다.
- server reset/restart, bus reconnect와 I/O output write는 operation data 또는 `PartialFailure`를
  반환하도록 바꿨다. 전체 unittest 145개와 source compile 검사가 통과했으며 다음 단계는 남은 Axis
  command와 request capture를 제거하는 `TD-005-S11B2B`다.
- `TD-005-S11B1`에서 status, EtherCAT/AP/IO-Link parameter 및 authority operation을 순수 data 반환과
  typed Exception 계약으로 전환하고 사용되지 않는 중간 response helper를 제거했다.
- direct handler 계약 테스트를 새 반환 방식으로 갱신했으며 전체 unittest 145개가 통과했다. 다음은
  command 및 authority validation 직접 송신과 임시 request capture를 제거하는 `TD-005-S11B2`다.
- `TD-005-S11A`에서 미배포 프로젝트에는 backward compatibility가 필요 없다는 결정에 따라 client의
  legacy response와 `diagnostics` fallback을 완전히 제거했다.
- Axis/I/O Control Panel과 ROS Bridge는 현재 Success/Fail envelope 및 승인 notification만 해석하며,
  과거 `ok/error`, `command_rejected`와 result 없는 response는 malformed로 거부한다.
- S11A 테스트 6개와 전체 unittest 145개가 통과했다. 다음 단계는 command capture를 제거하는 S11B다.
- `TD-005-S10`을 완료하여 모든 등록 request/response의 실제 서버 송신을 Success/Fail envelope로
  전환했다. 요청당 한 응답, request ID 반환, 빈 비동기 Success와 최상위 예상 밖 오류 비노출을 보장한다.
- status 및 EtherCAT/AP/IO-Link parameter의 legacy 변환 helper와 Axis `diagnostics` 송신 별칭을 제거했다.
  주기 feedback/notification은 독립 payload로 유지하고 command 내부 직접 송신 capture는 S11 정리 대상으로 남겼다.
- S10 live cutover 테스트 6개와 전체 unittest 145개 및 source compile 검사가 통과했다. 다음 단계는 S11이다.
- `TD-005-S09`를 완료하여 Axis/I/O Control Panel과 ROS Bridge 수신 경계에 legacy/new Success/Fail
  공통 decoder를 적용했다.
- 성공 data, Failure code/message와 승인 details를 기존 client view로 안전하게 변환하고 malformed
  응답도 연결 loop를 중단하지 않는 실패로 처리했다.
- Axis 원시 CMMT readback을 정식 `device_diagnostics`로 이관하고 현재 legacy adapter에서만
  `diagnostics` 별칭을 유지했다. 호환 테스트 7개와 전체 unittest 140개가 통과했으며 다음 단계는 S10이다.
- `TD-005-S08D`를 완료하여 기존 server/bus/axis/axes/io status에 source 범위별 공통
  `diagnostic_status` snapshot을 연결했다.
- Definition/Source/History, 범위별 현재 level, 안정적인 Fault 우선 정렬과 UTC timestamp를 직렬화하고,
  내부 예약 `detail/context`와 기존 Axis `diagnostics` 원시 readback은 공개 공통 계약에서 분리했다.
- S08D 테스트 4개와 전체 unittest 134개가 통과했다. S08 전체를 완료했으며 다음 단계는
  Control Panel/ROS dual-read 호환을 구현하는 S09다.
- `TD-005-S08C2`에서 CPX-AP health source를 조사하여 `0x6102 Diagnosis`와 선택형 `0x1AF1 Diag PDO`가
  존재하지만 기본 Sync Manager assignment에는 포함되지 않음을 확인했다.
- PDO 구성에 따라 진단 가능 여부가 달라지는 상태에서 module/channel Diagnostic을 생성하지 않기로
  확정했다. Bus WKC 추정과 단발 AP/ISDU 실패 승격도 제외하고, 선택형 상세 진단은 Optional Item
  `RF-012`로 분리했다. 이로써 S08C를 완료했으며 다음 단계는 S08D다.
- `TD-005-S08C1`을 완료하여 정상 process-data cycle 직후 Bus WKC와 Axis statusword를 평가하는
  runtime Diagnostic monitor를 연결했다.
- 3회 연속 WKC 불일치는 latching Bus Fault, Axis fault bit는 latching Axis Fault, warning bit는
  non-latching Axis Alarm으로 생성하고 조건 해제 시 resolve하도록 구현했다.
- 단발성 WKC 누락과 API timeout은 Diagnostic으로 승격하지 않았으며 runtime 시험 8개와 전체
  unittest 129개를 통과했다. IO health source 판정은 S08C2로 분리했다.
- `TD-005-S08B`를 완료하여 startup 필수 초기화 실패를 latching
  `SERVER_INITIALIZATION_FAILED` Fault와 `SERVER:0` source로 연결했다.
- DiagnosticManager를 runtime 원시 장치 진단과 분리하고 같은 프로세스의 reset/reconnect 재초기화 동안
  유지하여 성공 시 resolve, acknowledge 후 clear되는 lifecycle을 보존했다.
- 기존 degraded server와 `initialization_error`, recovery command 허용을 유지하고 API Fail과
  Diagnostic 독립성을 포함한 S08B 테스트 9개와 전체 unittest 121개를 통과했다.
- `TD-005-S08A`를 완료하여 확정된 Diagnostic Definition/Source/History/Status model과 활성 lifecycle
  저장소를 구현했다.
- detect, acknowledge, resolve, latching/non-latching clear, clear 전 재검출과 clear 후 신규 ID 재발,
  source별 uniqueness 및 FAULT/ALARM/NORMAL 계산을 구현했다.
- 외부 Diagnostic API와 startup/runtime 연결은 확장하지 않았으며 S08A 테스트 13개와 전체
  unittest 112개를 통과했다. 다음 단계는 startup Initialization Fault를 연결하는 S08B다.
- `TD-005-S07C`를 완료하여 server/bus/axis/axes/IO status와 현재 Axis/EtherCAT/IO-Link Catalog
  handler를 공통 request boundary에 연결했다.
- Catalog의 not-ready, 없는 axis/IO/module/port binding, selector validation과 unsupported operation을
  구체 Failure로 분리하고 예상 밖 내부 오류는 `INTERNAL_FAILURE`로 안전하게 숨겼다.
- handler의 직접 `ok: false/error` 생성을 중앙 legacy status adapter로 이동해 S10 전 기존 client
  응답 의미를 유지했으며 S07C 테스트 9개와 전체 unittest 99개를 통과했다.
- `TD-005-S07A/S07B`를 완료하여 request boundary가 `PartialFailure`를 전체 code
  `PARTIAL_FAILURE`, 성공 target과 대상별 안전한 Failure로 encoding하도록 연결했다.
- 축 enable/disable의 대상별 controlword write와 IO output의 단일·복수 module/channel write를
  all-success, all-fail, partial-fail로 구분하고 기존 cycle exchange, target hold와 legacy 응답을 유지했다.
- 축 selector 및 IO output validation을 구체 Exception으로 분류하고 authority/state/limit/device 및
  내부정보 비노출을 포함한 S07A/B 테스트 7개와 전체 unittest 90개를 통과했다.
- `TD-005-S06`을 완료하여 IO-Link ISDU read/write의 I/O, port binding, IODD index/subindex와 access
  right 검증을 구체 Exception으로 구분하고 busy timeout 및 device status 처리를 통일했다.
- ISDU SDO/transport 오류의 broad RuntimeError 포장을 제거하고 S03 backend Exception을 그대로
  request boundary에 전달하면서 기존 `ok/error` 응답은 S10까지 유지했다.
- S06 테스트 10개와 전체 unittest 83개를 통과했으며 제품 source 신규 파일 없이 기존 `iol.py`에서 구현했다.
- `TD-005-S05`를 완료하여 AP parameter API와 startup write의 I/O/module validation, payload 오류,
  busy timeout, device reject 및 S03 backend Exception 전달을 공통 계약으로 migration했다.
- AP parameter catalog가 없는 현재 범위에서는 parameter ID 사전 존재 검증을 RF-004에 유지하고,
  실제 장치의 nonzero status를 `DeviceRejectedException`과 device code로 보존했다.
- S04에서 발견되지 않았던 API package/router 순환 import를 제거하고 임시 handler adapter는 호출
  시점에만 boundary에 연결되도록 수정했다.
- S05 테스트 12개와 전체 unittest 73개를 통과했으며 제품 source 신규 파일 없이 기존 모듈에서 구현했다.
- `TD-005-S04`를 완료하여 Axis/IO EtherCAT parameter read/write를 순수 operation, 구체 validation
  Exception, S03 backend Exception 전달과 S02 request boundary 구조로 migration했다.
- S10 전까지 기존 `ok/error` 응답만 보내는 추적 가능한 legacy adapter를 유지하고, 예상 가능한
  MotionServerException은 간단한 warning으로, 예상 밖 오류만 stack trace로 기록하도록 구분했다.
- S04 테스트 12개와 전체 unittest 61개를 통과했으며 제품 source 신규 파일 없이 기존
  `api/router.py`와 `handlers/parameter_access/ethercat.py` 안에서 구현했다.
- `TD-005-S03`을 완료하여 Mock/PySOEM SDO read/write의 object-not-found, timeout, device reject와
  communication failure를 공통 MotionServerException으로 통일하고 원래 원인을 chaining으로 보존했다.
- Generic MockMaster는 device-specific `KeyError`를 해석하지 않고 Virtual OD Bridge가 OD lookup과
  read-only 의미를 명시적 Exception으로 변환하도록 TD-016 책임 경계를 유지했다.
- SDO parity 테스트 10개, Virtual OD 오류 테스트 2개와 전체 unittest 49개를 통과했으며 예상하지
  못한 backend 및 typed-access 오류가 broad RuntimeError로 숨겨지지 않음을 검증했다.
- S02의 별도 `api/response.py`, `api/boundary.py`가 TD-017의 기존 module 책임과 중복됨을 확인해
  response 기능은 `encoder.py`, request boundary는 `router.py`로 통합하고 두 파일을 제거했다.
- 후속 TD-005 단계는 구현 전에 기존 module 책임과 변경 위치를 대조하고 독립 개념이 아닌 신규
  module을 만들지 않도록 계획 규칙과 구조 검증 테스트를 추가했다.
- `TD-005-S02`를 완료하여 기존 `cmd` 및 신규 `type` 요청을 해석하는 ResponseContext,
  Success/Fail response encoder와 Exception mapping/logging request boundary를 구현했다.
- S02 계약 테스트 13개와 전체 unittest 37개를 통과했으며 `route_message`, handler와 socket 송신
  경로는 변경하지 않아 현재 서버의 legacy API 동작을 유지했다.
- `TD-005-S01`을 완료하여 FailureCode 20개, MotionServerException 계층, 중앙 MRO mapping,
  allowlist 기반 public details, INTERNAL_FAILURE fallback과 PartialFailure 결과 model을 구현했다.
- S01 계약 테스트 9개와 기존 회귀를 포함한 전체 unittest 24개를 통과했으며 API runtime 동작은 변경하지 않았다.
- TD-004를 완료하여 backend staged lifecycle과 device capability 계약을 명시적으로 정의했다.
- MockMaster와 PySOEMMaster startup을 PRE-OP 설정 후 OP 진입 순서로 통일하고 method 존재 여부에
  따른 startup fallback을 제거했다.
- CMMT axis restart의 `AXIS_RESTART` capability 계약을 request/clear-request로 정리하고,
  write-command는 profile 내부 저수준 helper로 분리하여 `0 -> 1` request 전이를 자동 테스트로 고정했다.
- mock 전용 Axis wrapper와 공통 계약이 아니었던 ServoInterface를 제거하고 MockSlave가
  Virtual Servo 및 OD Model/Bridge를 직접 사용하도록 변경했다.
- backend/capability 자동 테스트를 포함한 15개 테스트와 CMMT-AS mock 전체 초기화를 통과했다.
- TD-016을 완료하여 MockMaster의 device-specific SDO index, datatype 및 reset/save 처리를 제거하고
  slave routing과 raw payload 전달만 담당하도록 정리했다.
- MockSlave object access를 Virtual OD Bridge에 위임하고, SDO/PDO가 동일 OD runtime value를
  공유하도록 통일했다.
- SDO datatype 변환과 reset/parameter save 부작용을 profile OD metadata와 role 기반으로 처리하고
  generic slave routing 및 Virtual Servo 회귀 테스트를 포함한 자동 테스트 8개를 통과했다.
- CMMT-AS 1축 mock 전체 초기화에서 CiA402 Operation Enabled 상태 진입을 확인했다.
- TD-015를 완료하여 Virtual Servo의 OD Model을 선택된 profile/ESI 기반의 전체 OD definition과
  runtime value 단일 저장소로 전환했다.
- required OD와 RxPDO/TxPDO metadata 공급을 device profile 계약으로 이동하고 Virtual Servo의
  CMMT 구현 모듈 직접 의존을 제거했다.
- mock과 실축이 동일한 축별 PDO configuration 선택 정책을 사용하도록 통일하고 잘못된 이름은
  startup error로 처리했다.
- OD direct access, RxPDO와 TxPDO가 같은 runtime value를 사용하는 자동 테스트 4개와
  CMMT-AS 1축 mock runtime smoke test를 통과했다.
- TD-003을 완료하고 server, Control Panel, ROS, script와 현재 문서의 사용자 노출 명칭을
  `Motion Server` 또는 `Axis Control Panel`로 통일했다.
- 기존 Linux 설치 호환성을 위해 `ros-cia402-axis-server.service` 식별자는 유지하고 TD-020에서 추적하게 했다.
- `diagnostics/check_legacy_names.py`를 추가해 허용 목록 밖의 과거 명칭이 다시 추가되지 않게 했다.

### 등록

- 가상축 생성 직후 서버 motion limit 설정이 required OD 초기값을 덮어쓰는 실축과의 startup 정책 비대칭을 `TD-023`으로 등록했다.
- 프로젝트·설치 경로 migration을 `TD-019`, legacy 실행 식별자 migration을 `TD-020`으로 등록했다.
- ROS package 식별자는 `RF-008`, 사용자 노출 Axis Server 명칭은 `TD-003`에서 처리하도록 범위를 분리했다.
- Windows launcher의 `PYTHONPATH` 중복 누적과 과도한 진단 출력을 `TD-021`로 등록했다.
- Motion Server 초기화 로그의 조건부 설정 출력과 device 상태 분리를 `TD-022`로 등록했다.
- Windows Service 자동 실행과 운영 로그 파일 보존 옵션을 `RF-011`로 등록했다.

### 문서 및 운영

- TD-005의 S01-S11 전체 세부 계획에 각 단계의 목표, 주요 변경, 필수 계약, 제외 범위,
  완료 조건과 다음 단계 인계 기준을 추가하고 현재 완료 단계와 다음 시작점을 재개 체크포인트로 기록했다.
- 기존 exception 관련 74개 파일, broad catch 85곳과 generic RuntimeError 42곳을 API Fail, Alarm,
  Fault와 Internal only로 분류하고 기능 경로별 migration boundary와 우선순위를 확정했다.
- EtherCAT SDO 수직 경로를 표준 패턴으로 확정하고 전체 분류에서 발견된 ConfigurationException과
  SdoObjectNotFoundException을 `DEC-019` 계층에 추가했다.
- `DEC-019`의 구체 Exception 계층과 failure code mapping을 확정하고, 구조화 속성 allowlist,
  Python exception chaining 및 별도 PartialFailure 집계 객체 원칙을 추가했다.
- `DEC-019`로 내부 Exception과 API Failure를 중앙 mapping table에서 연결하고 별도
  Failure Definition Registry 없이 FailureCode Enum과 mapper만 사용하는 구조를 확정했다.
- `DEC-018`로 client 대응 기준의 초기 20개 API failure code와 Exception 변환·내부정보 비노출
  원칙을 확정하고 command/argument별 code 증가를 제한했다.
- `DEC-017`로 요청과 같은 type, Success/Fail result, optional request_id 및 data/failure를 사용하는
  공통 API response envelope를 확정하고 기존 응답 필드를 TD-005 migration 대상으로 명시했다.
- API 요청의 실패 결과 명칭을 `Error`가 아닌 `Fail`로 확정하고 관련 계약과 설계 순서의
  표기를 Success/Fail로 통일했다.
- `DEC-016`으로 DiagnosticStatus를 Definition, Source와 History의 조합으로 구성하고
  latching 여부에 따른 acknowledge/resolve/clear 및 재발 규칙을 확정했다.
- Source를 `SERVER`, `BUS`, `AXIS`, `IO` type과 종류별 설정 index의 조합으로 식별하고,
  recovery policy는 RF-005에서 별도 설계하도록 DiagnosticDefinition에서 제외했다.
- `DEC-015`를 개정하여 API 요청 결과를 Success/Fail로, 지속되는 Diagnostic 상태를
  NORMAL/ALARM/FAULT로 분리하고 요청 실패를 Diagnostic level에서 제외했다.
- 관련 문서를 `docs/api/`와 `docs/diagnostic/`으로 분리하고 기존 전수 조사 자료를 분류 전
  중립 inventory인 `diagnostic/error_point_inventory.md`로 변경했다.
- TD-005의 Python 오류 발생·catch 지점을 전수 조사하여 catch 144곳, broad catch 85곳,
  명시적 raise 233곳과 generic `RuntimeError` 42곳을 별도 inventory 문서에 기록했다.
- 오류 inventory는 TD migration 자료로 유지하고, 확정된 장기 계약은 API 결과와 Diagnostic 상태의
  책임에 따라 각각의 문서 폴더에서 관리하는 원칙을 정했다.
- 공개 계약과 내부 helper의 경계를 `DEC-014`로 확정하고, TD 계약표·추적표 작성 규칙과
  최소 구현체/누락/내부 helper 부재 테스트 원칙을 문서 가이드에 추가했다.
- Codex가 구현 전에 계약 범위와 제외 범위를 확인하고 합의 없는 계약 확대를 중단하도록
  저장소 루트 `AGENTS.md`에 구현 규칙을 추가했다.
- TD-023의 MotionController 제한 기준을 device OD readback으로 확정하고 기존
  `MOTION_SERVER_MAX_VELOCITY`, `ACCELERATION`, `DECELERATION` fallback 제거와
  필수 readback 실패의 initialization error 처리를 완료 조건에 반영했다.
- profile/ESI 기반 OD Model을 SDO, PDO와 Virtual Servo의 단일 상태 경계로 사용하는 구조를
  `DEC-013`으로 확정하고 TD-004/015/016의 공통 정리 방향으로 연결했다.
- staged startup을 모든 backend의 필수 lifecycle 계약으로, device별 선택 기능만 capability로 다루는
  원칙을 `DEC-012`와 TD-004 상세 명세에 확정했다.
- TD-004의 axis restart capability를 `AXIS_RESTART`로 확정하고 상위 request/clear-request와
  저수준 command write의 명칭 및 책임을 상세 명세에 기록했다.
- `docs/README.md`를 추가하여 프로젝트 문서의 진입점, 문서별 책임과 갱신 규칙을 정리했다.
- `decisions.md`를 추가하여 기존 구현과 문서에서 확인되는 핵심 설계 결정을 `DEC-###` 형식으로 기록했다.
- 프로젝트 README에서 설계, API, 시험, 결정, 작업 목록과 작업 이력 문서로 바로 이동할 수 있게 연결했다.
- 공식 프로젝트명을 Motion Server로 확정하고 RF/TD 단위의 작업 브랜치 운영 원칙을 기록했다.
- `remaining_tasks.md`의 TD 항목을 상태, 우선순위, 요약, 강화된 완료 조건과 상세 링크 중심으로 간소화했다.
- TD별 현재 구조, 위험, 구현 범위와 검증 계획을 `docs/tasks/td` 상세 문서로 분리했다.
- `remaining_tasks.md`의 RF 항목도 동일한 형식으로 통일하고 완료 조건을 검증 가능한 결과로 강화했다.
- RF별 사용자 가치, 구현 범위, 제약과 검증 계획을 `docs/tasks/rf` 상세 문서로 분리했다.
- Work Log를 최신 날짜 우선으로 정렬하고 당일 기록을 완료, 등록, 문서 및 운영으로 구분했다.
- Work Log의 주요 설계 결정 요약을 `decisions.md`의 정식 DEC 항목으로 통합했다.

## 2026-08-20

- Axis Control Panel Diagnosis SDO Read/Write에 parameter catalog loading 기능 추가.
- 새 API `system/axis/param_catalog` 추가.
- Axis catalog는 선택된 축의 device profile과 CMMT ESI catalog를 기준으로 반환하도록 구현.
- Axis Control Panel Diagnosis 탭에 다음 UI 추가:
  - Catalog dropdown
  - Load Catalog 버튼
  - parameter 상세 정보 표시창
  - string SDO 접근용 Length 입력칸
- Catalog 항목 선택 시 `Index`, `Subindex`, `Type`, `Length`가 자동 입력되도록 구현.
- CMMT ESI parser 문제 수정:
  - 기존 parser는 `Object 0x1600`의 root object를 `SubIdx 0` 정보로 덮어써서 catalog 표시가 잘못되는 문제가 있었음.
  - `root_objects`와 `objects[(index, subindex)]`를 분리.
  - Catalog 표시는 root object 기준으로, 실제 SDO subindex 조회는 `object_info(index, subindex)` 기준으로 유지.
  - 예: 0x1600은 `receive PDO Mapping / DT1600 / 17 subitems`로 정상 파싱됨.
- Work Log에서 미완료 작업을 `remaining_tasks.md`로 분리.
- Remaining Feature와 Tech Debt에 안정적인 식별자를 부여하고, 임시 호환 코드의
  `TECH_DEBT[TD-*]` 표식 규칙을 도입.
- `tmp_test_logs/`를 Git ignore 대상에 추가하여 로컬 시험 산출물이 작업 트리에 나타나지 않게 정리.
- `TD-001 Legacy 환경변수와 설정 계층 혼재` 정리 완료:
  - 실행 코드, Docker Compose, Windows/Linux script, packaging runtime, ROS 설정 경로에서
    `AXIS_SERVER_*`, `PYSOEM_BUS`, `PYSOEM_DEVICE_CONFIG_ROOT` legacy fallback을 제거.
  - 서버 레벨 설정은 `MOTION_SERVER_*`로 통일하고, EtherCAT master 고유 설정인
    `PYSOEM_INTERFACE`, `PYSOEM_CYCLE_TIME`, DC/Sync 관련 설정은 유지.
  - `TD-001` 항목과 코드의 `TECH_DEBT[TD-001]` 표식을 제거.
  - 후속 전수 점검에서 발견한 Windows runtime의 `.env` fallback과
    `PYSOEM_CONTAINER_NAME`도 제거하여 `config.txt` 및
    `MOTION_SERVER_CONTAINER_NAME`으로 최종 통일.
- `TD-002 수동 CSP Count Scale 경로 잔존` 정리 완료:
  - `MOTION_SERVER_CSP_COUNTS_PER_UNIT`, `PYSOEM_CSP_COUNTS_PER_UNIT`,
    `ROS_BRIDGE_POSITION_COUNTS_PER_UNIT` 설정 경로를 제거.
  - Motion Server는 실축의 `0x216E`, `0x2194` readback과 virtual servo profile/config로
    축별 `axis_position_counts_per_api_unit`를 계산하도록 통일.
  - CSP trajectory generation, trajectory validation, diagnostic logging이 global scale 대신
    축별 scale을 사용하도록 수정.
  - ROS Bridge는 Motion Server API 단위를 다시 count로 변환하지 않고 direct API unit으로 처리.
  - README의 manual CSP scale 설정 예제를 제거하고 자동 scale 정책 설명으로 교체.
- Virtual Servo Drive 파일명 정리:
  - `drive.py`를 `servo_model.py`로 변경하여 가상 서보 동작 모델 역할을 명확히 함.
  - `object_dictionary.py`를 `od_model.py`로 변경하여 virtual OD model/storage 역할을 명확히 함.
  - `pdo_adapter.py`를 `od_bridge.py`로 변경하여 MockSlave와 servo model 사이의 OD/PDO bridge 역할 확장 의도를 명확히 함.
- `TD-013 Common Object Dictionary 패키지 명칭 부정확` 정리 완료:
  - `device/common_object_dictionary`를 `device/pdo_metadata`로 변경.
  - `ObjectDictionaryEntry`, padding, PDO mapping entry, data type metadata helper import를 새 패키지로 갱신.
  - README와 Motion Server architecture 문서의 폴더 설명을 새 이름과 실제 역할에 맞게 수정.
- `TD-012 IO-Link API Namespace 불일치` 정리 완료:
  - 공개 IO-Link parameter API를 `system/io/iol/param_catalog`,
    `system/io/iol/param_read`, `system/io/iol/param_write`로 통일.
  - 기존 `system/io/iolink/isdu_read/write` route와 Panel 호출부를 제거.
  - 내부 구현 파일을 `io_link_parameters.py`로 변경하고, ISDU는 내부 CPX access protocol 용어로만 유지.
  - API 문서와 test procedure의 IO-Link 명령 목록을 새 namespace로 갱신.
- `TD-011 API Command Registry 중복` 정리 완료:
  - command/status/authority, advanced-only, initialization-error 허용 여부를
    하나의 command spec에서 정의.
  - dispatcher의 command/status 분류 set을 command spec에서 생성하도록 변경.
  - routes와 command spec 간 누락/오타를 import 시점에 검증하도록 추가.
- `TD-017 Motion Server API Layer 구조 정리` 정리 완료:
  - API 처리 흐름을 `decoder -> validator -> router -> handler -> encoder` 구조로 재배치.
  - `api/decoder.py`, `api/validator.py`, `api/router.py`, `api/encoder.py` 중심으로 정리.
  - 기존 `motion_server/commands` command handler를 `motion_server/handlers/command`로 이동.
  - status handler와 authority handler를 `motion_server/handlers/status`,
    `motion_server/handlers/authority` 하위 폴더로 분리.
  - authority, status, command handler entrypoint를 모두 `registry.py` 기준으로 통일.
  - 외부 entrypoint 함수 이름을 `handle_authority`, `handle_status`, `handle_command`로 통일.
  - parameter read/catalog handler는 status 계층으로, parameter write/save handler는 command 계층으로 분류.
  - parameter 관련 파일명을 `<api target>_<api operation>.py` 기준으로 정리.
  - command handler 파일명을 `axis_state.py`, `axis_settings.py`, `io_output_write.py`,
    `axis_parameter_write.py`, `axis_parameter_save.py`, `io_ethercat_parameter_write.py`,
    `io_ap_parameter_write.py`, `io_iol_parameter_write.py`처럼 API target/operation 기준으로 정리.
  - status handler 파일명을 `axis_status.py`, `bus_status.py`, `server_status.py`,
    `io_status.py`, `io_input_read.py`, `io_ethercat_parameter_read.py`,
    `io_ap_parameter_read.py`, `io_iol_parameter_read.py`, `io_ethercat_parameter_catalog.py`,
    `io_ap_parameter_catalog.py`, `io_iol_parameter_catalog.py`처럼 API target/operation 기준으로 정리.
  - 공통 SDO/AP/IOL 접근 구현은 `handlers/parameter_access/ethercat.py`,
    `handlers/parameter_access/ap.py`, `handlers/parameter_access/iol.py`로 분리.
  - CPX-specific ESI/IODD catalog 해석은 공개 API 파일인
    `handlers/status/io_ethercat_parameter_catalog.py`와
    `handlers/status/io_iol_parameter_catalog.py`에 흡수하고,
    별도의 CPX 전용 handler 파일은 제거.
  - authority/status/command registry 모두 API specification과 handler 목록을 import 시점에 검증하도록 정리.
  - 기존 serializer 역할은 `api/encoder.py`에 통합.
  - `system/axis/param_read` command spec 누락을 보완하여 registry/spec 검증 기준을 맞춤.
- `TD-018 Runtime 생성 단계 Initialization Error 처리` 등록:
  - `initialize_drive()` 이전의 `create_axis_runtime()` 단계에서 CPX layout/ESI 검증 실패가 발생하면
    현재는 Motion Server 프로세스가 종료되는 문제를 기록.
  - 향후 설정/profile/catalog 검증 실패도 degraded server 상태로 노출하여 Panel/API에서 확인하고
    reset/restart/reconnect 명령을 보낼 수 있도록 정리 예정.

## 2026-08-19

- CMMT 관련 hard-coded OD/PDO 설정을 ESI + device 설정 기반으로 전환하는 작업 시작.
- CMMT-AS / CMMT-ST ESI catalog parser 추가.
- `.env`와 `device/cmmt/.env`에서 CMMT variant와 축별 PDO configuration을 읽는 구조 추가.
- CMMT profile identity를 실제 slave identity와 비교하는 로직 추가.
- Motion Server가 CMMT PDO mapping을 항상 remap하고, remap 후 실제 PDO mapping을 다시 읽어 설정과 비교하는 정책으로 변경.
- CMMT PDO configuration을 `motion_server_default`, `profile_position_basic`, `csp_basic` 등의 predefined configuration으로 분리.
- `required_non_pdo_od.py`를 추가하여 PDO가 아닌 Motion Server 필수 OD를 별도 관리하는 방향으로 변경.
- 기존 `device/cia402/object_dictionary.py`, `device/common_object_dictionary/ethercat.py`, `device/cmmt/object_dictionary.py`, `device/cpx_ap_i_ec/object_dictionary.py` 제거 방향으로 정리.
- Virtual Servo도 CMMT 설정과 ESI/PDO configuration을 따라가도록 구조 조정.

## 2026-08-18

- CPX IO catalog configuration support 추가.
- CPX-AP-I-EC ESI 파일을 device 폴더 아래로 이동하고, ESI 파일명 matching 규칙을 정리.
- ESI 파일명은 대소문자, underscore, dash 차이를 구분하지 않고 prefix matching하도록 정리.
- CPX module catalog와 ESI parser를 정리.
- CPX-AP-I-EC interface ident와 AP module ident를 비교하여 실제 구성과 설정 구성이 맞는지 검증.
- IO-Link variant 설정과 IOL process data size 관련 처리를 개선.
- IO Control Panel에서 module 구성 표시, IOL channel 표시, parameter catalog dropdown 표시를 개선.

## 2026-08-14

- CPX IO-Link parameter support 추가.
- AP Parameter Access와 IO-Link ISDU Access API 구현.
- `system/io/ap/param_read`, `system/io/ap/param_write` 구현.
- `system/io/iolink/isdu_read`, `system/io/iolink/isdu_write` 구현.
- IO Control Panel에 EC Parameter, AP Parameter, IOL Parameter UI를 분리.
- IO-Link IODD 기반 parameter catalog 방향을 정리.
- IO-Link port별 IODD device binding 구조 추가.

## 2026-08-13

- CPX-AP-I-EC remote I/O 지원 추가.
- `.env`에서 EtherCAT bus layout과 CPX-AP-I-EC I/O station 구성을 선언하는 구조 도입.
- CPX AP module layout parser 구현.
- DI/DO/AI/AO/IO-Link 모듈 선언을 기반으로 CPX RxPDO/TxPDO layout을 생성하는 구조 구현.
- IO Control Panel 초기 구조 추가.
- IO 상태를 `system/feedback`에 포함하고, IO Panel은 주기적 `system/io/status` polling 대신 feedback을 수신해 표시하는 방향으로 정리.

## 2026-07-27

- Axis Panel config formatting 정리.
- Motion Server feedback period 설정 추가.
- 전체 API namespace를 `system/*` 구조로 재정리.
- API command 구조를 다음 방향으로 정리:
  - `system/authority/*`
  - `system/server/*`
  - `system/bus/*`
  - `system/axis/*`
  - `system/axes/*`
  - `system/io/*`
- `axis/*`는 단축 명령, `axes/*`는 다축 명령으로 분리.
- `system/server/reset`, `system/server/restart`, `system/bus/reconnect`, `system/axis/restart` 구현 및 Panel 버튼 추가.

## 2026-07-23

- Axis Control Panel 리팩토링.
- 거대한 단일 모듈을 client, diagnosis, motion, motion_limits, trace, panel_update_data, ui_builders 등으로 분리.
- Single-axis view, panel layout, connection 관련 UI builder를 분리.
- Update GUI 흐름을 보조 메서드로 나누어 유지보수성을 개선.
- Packaging docs와 사용자 문서 갱신.

## 2026-07-22

- Windows Motion Server package 개선.
- 설정 파일명을 `.env` 대신 Windows 사용자에게 더 익숙한 `config.txt`로 사용하는 방향으로 변경.
- 패키지 산출물 폴더 이름을 `Motion Server`로 정리.
- Manual 문서를 패키지에 포함하는 규칙을 정리.

## 2026-07-21

- Motion Server API와 Virtual Servo 동작 보강.
- Virtual Servo software limit, warning bit, moving bit, homing 상태 동작을 개선.
- `system/feedback`, `system/axis/status`, `system/axes/status`의 역할을 정리.
- Feedback message는 주기적으로 TxPDO 대응 값 중심으로 보내고, full snapshot은 status command로 요청하는 방향을 정리.

## 2026-07-20

- Device profile 구조 리팩토링.
- CPX-AP-I-EC remote I/O 지원의 초기 기반 추가.
- CMMT와 CPX-AP-I-EC를 device profile로 분리.
- EtherCAT bus layout에서 motion axis와 I/O device를 함께 선언하는 구조 도입.
- CPX-AP-I-EC ESI 기반 module ident 검증 방향을 정리.

## 2026-07-16

- Motion Server architecture 리팩토링.
- Axis Server라는 이름에서 Motion Server 개념으로 확장하는 방향을 정리.
- Server, runtime, device manager, command routing, API response 구조를 더 명확히 분리.
- Axis Control Panel 설정 파일과 Motion Server 설정 파일을 분리하는 방향으로 정리.

## 2026-07-09

- Windows runtime packaging 작업 시작.
- Windows 실행 패키지에 Motion Server와 Axis Control Panel 실행 파일을 포함하는 방향으로 구성.
- Npcap installer와 NIC discovery tool 추가.
- Windows EtherCAT NIC 이름 지정 방식 정리.
- Connection 기반 command authority API로 변경.
- Client가 command authority를 request/release하고, 권한이 없을 때 명령이 거부되는 흐름 정리.

## 2026-07-08

- Axis Server motion control 개선.
- PP/PV/CSP mode 처리 보강.
- PV mode 지원을 Axis Control Panel에 추가.
- Basic mode에서는 CSP를 숨기고, PP/PV 중심의 실축 운용 흐름을 정리.
- Virtual Servo에서 homing, referenced bit, software limit, stop/jog 동작을 실제 servo에 가깝게 조정.

## 2026-07-07

- Axis Server command API와 motion module 구조 리팩토링.
- 기존 axis/control 흐름을 보다 명확한 command handler 구조로 나눔.
- command authority 구조에 대해 논의하고, 다중 client 상황에서 제어권 개념을 정리.

## 2026-07-06

- EtherCAT CSP diagnostics와 setpoint feedback 개선.
- CMMT device profile과 runtime environment 설정 구조를 리팩토링.
- CMMT 단위 변환 관련 SDO read, user position unit, converting unit exponent 처리 방향 정리.
- API 단위 정책을 linear=mm, rotary=deg 기준으로 잡고 drive unit과 API unit 사이 변환 로직을 조정.

## 2026-07-02

- EtherCAT sync 및 ROS Bridge configuration 보강.
- CSP 동작 안정성, interpolation 설정, DC/free-run 운용 관련 실험 진행.
- Linux Docker 및 Windows 실행 환경을 오가며 EtherCAT master 실행 구조를 정리.

## 2026-06-29

- Axis Control Panel에 motion limit 관련 기능 추가.
- CSP feedback 표시 및 trace 관련 기능 보강.
- 실제 EtherCAT/CMMT-AS 연결 테스트를 진행하며 PDO mapping, CiA402 state transition, fault reset, mode display 관련 문제를 조사.
- Festo CMMT-AS-C4의 RxPDO/TxPDO mapping을 실제 장치에서 확인하고 서버 쪽 PDO codec/parser를 맞춤.

## 2026-06-26

- Axis Server와 ROS Docker control stack 구조 정리.
- Axis Control Panel과 ROS 관련 실행 흐름을 Docker 기준으로 정리.
- 초기 GUI 기반 축 설정/명령/피드백 표시 구조를 다듬기 시작.

## 2026-06-25

- Virtual EtherCAT 프로젝트 초기 구조 생성.
- CiA402 기반 가상 EtherCAT 구동 실험을 위한 기본 코드 구성.
- 초기 Axis Server, mock/virtual servo, ROS 연동 실험의 출발점 마련.
