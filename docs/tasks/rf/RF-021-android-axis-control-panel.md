# RF-021 Android Axis Control Panel

## 현재 상태

- 등록일: 2026-12-07
- 상태: `planned`
- 우선순위: 미정
- 진행: Android 지원 요구 등록. 구현 방식·초기 기능 범위 확정 전이며 코드 변경은 시작하지 않았다.

## 사용자 가치

Android 단말에서 Motion Server에 연결하여 축 상태를 확인하고 수동 운전·설정을 수행한다.
Motion Server가 설치된 PC의 화면을 원격 조작하는 방식이 아니라, 기존 API를 사용하는
Android용 Axis Control Panel을 제공하는 방향을 검토한다.

## 배경

- 현재 `control_panel/axis_control_panel/control_panel.py`는 Python/Tkinter GUI다.
  기존 화면을 그대로 APK로 패키징하는 방식으로 추진하지 않는다.
- `control_panel/axis_control_panel/client.py`는 TCP/JSON 통신과 Feedback 처리를 담당한다.
  GUI에 의존하지 않는 통신·응답 처리·단위 변환 코드는 재사용 가능성을 먼저 검토한다.
- Android 지원을 위한 실제 기기 실행·패키징 검증은 아직 수행하지 않았다.

## 책임 경계

- Android Panel은 기존 Motion Server TCP/JSON API를 사용하는 client다.
  Motion Server의 운전·권한·Fault·Homing·limit 판정 책임을 client에 중복 구현하지 않는다.
- Motion Server는 기존처럼 Windows/Linux에서 실행한다. Android에 Motion Server나
  EtherCAT Master를 이식하는 요구가 아니다.
- 실축·Soft ESC·서버 내부 Mock을 client 전용 계약으로 구분하지 않고 기존 API 응답을 따른다.
- 기존 request_id, Success/Fail, Feedback, Heartbeat와 제어권 계약을 유지한다.
  연결 복구 후 제어권은 명시적으로 다시 요청하며 이전 운전을 자동 재개하지 않는다.
- Android 지원만을 이유로 서버 API·장치 profile·PDO/SDO 계약을 확장하지 않는다.
- 재사용 코드 분리가 필요하면 통신·데이터 처리에 한정하고 기존 Windows/Linux Panel을 검증한다.

## 초기 구현 범위 초안

- Host/Port 설정, 연결/해제, 연결 상태와 서버 상태 표시.
- 제어권 요청/해제 및 현재 소유 상태 표시.
- 최초 Feedback 기반 축 구성 확인과 축 선택.
- Enable/Disable, 이동, Stop, Jog와 기존 API의 결과 표시.
- 선택 축의 위치·속도 그래프, Statusword 및 오류 정보 표시.
- Android 터치 화면에 맞는 버튼·입력창·탭 구성.
- APK 생성·설치·업데이트 절차와 사용 안내.

위 목록은 초기 제안이다. Homing, Fault Reset, Bus Reconnect, 상세 Diagnostic,
Soft/Motion limit·Profile 설정, OD catalog/read/write/save 및 다축 화면을
첫 배포에 포함할지는 구현 전에 확정한다. 기존 Panel 전체 기능의 동시 이식을 전제하지 않는다.

## 구현 방식 검토안

- Python 코드 재사용을 위해 Kivy와 Android APK 패키징을 우선 후보로 검토한다.
  프레임워크 선정은 아직 확정하지 않았으며, TCP 연결·Feedback·터치 조작·패키징의
  작은 실기기 검증 후 결정한다.
- 화면은 Android용으로 새로 작성하고, 기존 통신 코드의 GUI 의존성을 확인한 뒤 분리·재사용한다.
  기존 client 전체가 수정 없이 재사용된다고 가정하지 않는다.
- 태블릿 가로 화면을 초기 대상으로 제안한다. 휴대폰·세로 화면 지원 여부는 별도 결정한다.

## 구현 전 결정 사항

- 지원 단말 종류·Android 최소 버전·화면 방향과 해상도.
- UI 프레임워크 및 기존 Python client/common 모듈의 재사용 경계.
- 초기 기능 범위와 기존 Axis Control Panel 대비 기능 대응표.
- Jog의 터치 해제·터치 취소·복수 터치, 화면 전환·앱 백그라운드·화면 꺼짐 시 처리.
  연결 유지/해제 및 정상 종료 시 Stop·제어권 반납 정책을 기존 서버 계약에 맞춰 확정한다.
- 네트워크 전환·연결 단절·재연결 때 표시와 미완료 요청 처리. 기존 연결 해제 계약을 우회하지 않는다.
- APK 서명·배포·업데이트 방식과 설정값 저장 위치.
- 최초 실기기 시험 환경과 실축 시험 범위.

## 검증 계획 및 완료 조건

- 선정한 Android 기기에서 APK를 설치하고 기존 Motion Server에 TCP로 연결할 수 있다.
- 확정된 초기 기능 대응표의 명령과 상태 표시가 기존 API/Schema와 일치한다.
  숫자 입력은 JSON 숫자로 전송하고 API Fail을 숨기거나 성공으로 표시하지 않는다.
- Feedback 수신 중 UI 조작·그래프 갱신이 유지되며 통신 처리가 화면을 장시간 멈추지 않는다.
- request_id 응답 대응, Heartbeat, 제어권 경쟁·해제·재접속 및 연결 단절을 검증한다.
- 확정된 Jog/백그라운드/화면 꺼짐 정책을 실제 Android 단말에서 검증한다.
- 공통 코드 변경 시 기존 Windows/Linux Axis Control Panel 회귀가 통과한다.
- Mock으로 기능을 먼저 검증한 뒤 승인된 실축 시험 결과와 미실시 항목을 구분해 기록한다.
- 설치 안내와 지원 범위·제약을 문서화한다.

## 제외 범위

- 이번 등록에서의 구현·기존 GUI 교체·패키지 생성·운영 서버 변경.
- Android에서 EtherCAT 직접 제어 또는 Motion Server 자체 실행.
- iOS 지원, Web Panel/별도 통신 gateway, Node-RED 변경·시험.
- DT Demo 및 Soft ESC 코드 수정.
- Gamepad/DualSense 기능 이관. 해당 기능은 RF-018/RF-020의 기존 범위 결정을 따른다.

## 참고

- [기존 API 매뉴얼](../../motion_server_api_basic.md)
- [Kivy Android 패키징 지원](https://kivy.org/doc/stable/guide/android.html)
