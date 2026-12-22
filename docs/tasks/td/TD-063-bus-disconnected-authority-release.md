# TD-063 EtherCAT 단절 시 제어권 반납 대기 해소

- 등록일 및 완료일: 2026-12-22
- 상태: `complete`
- 우선순위: 높음
- 관련: [TD-038 제어권 반납과 모션 종료](TD-038-authority-release-motion-shutdown.md), DEC-050, RF-005

## 발생 상황

2026-12-22 16:19:30 KST에 EtherCAT WKC가 0/16으로 떨어지고 `BUS_CONNECTION_LOST`가 발생했다.
16:22:08에 DT Demo가 HMI1의 제어권 반납(`dt-demo-8234`)을 요청했다. 이후 재시작 요청
`dt-demo-8236`, `dt-demo-8238`이 거부됐다. 서버는 `bus_disconnected` 상태였고 owner는 1이었다.

정상 반납은 Stop 뒤의 새 PDO로 정지를 확인한다. 버스가 끊겨도 runtime과 축 목록이 남아 있어
같은 대기를 시작했지만, 단절 상태의 서버 루프에서는 반납 완료와 제한 시간을 처리하지 않았다.
버스 단절 전부터 대기 중이던 반납도 같은 이유로 끝나지 않았다. 이 상태에서는 제어권이 필요한
재시작·재연결이 `INVALID_STATE`의 `authority_releasing` 사유로 거부된다.

## 처리 기준과 완료 조건

- `bus_disconnected`에서 owner가 반납하면 서버 내부의 축 지령과 예약을 정리하고 즉시 반납한다.
  새 PDO나 2초 제한 시간을 기다리지 않으며 Stop, Disable, Quick Stop 전송을 가정하지 않는다.
- 반납 대기 중 단절되면 기존 요청 ID로 한 번만 응답한다. 마지막 PDO를 정지 근거로 쓰지 않는다.
- `release_mode=bus_disconnected`는 제어권 반납 성공과 축 정지 미확인을 함께 알린다.
  버스 진단과 무효 피드백 상태를 유지한다. 반납 자체가 재연결이나 재시작을 실행하지 않는다.
- 단절 자체로는 연결 중인 owner의 제어권을 회수하지 않는다. 반납 후에는 제어권을 다시 획득해야
  `system/bus/reconnect` 또는 `system/server/restart`를 실행할 수 있다.
- 정상 통신 시 정지 확인, 시간 초과 처리, 비소유자 거부와 TCP 연결 종료 정책은 유지한다.

## 구현 및 검증

- `app/authority_release.py`에서 단절 시 명시적 반납과 대기 중이던 반납을 같은 경로로 처리한다.
  단절 처리에서 취소한 Jog·Homing에 이어 서버의 모션 예약, 궤적, Controlword, 목표 속도,
  속도 오프셋과 내부 속도 지령을 초기화한다. 마지막 수신 위치는 서버 내부의 목표 위치 정리에만 사용한다.
- `server.py`의 단절 상태 루프에서 owner의 다음 요청을 처리하기 전에 기존 반납을 완료한다.
  명령 검증과 복구 권한 조건은 변경하지 않았다.
- `tests/test_authority_release_shutdown.py`에서 단절 후 반납, 비소유자 거부, 지령 정리, 버스 진단 유지,
  대기 기한 경과 후에도 원래 요청 ID로 한 번만 응답하는 동작과 응답 Schema를 검증했다.
- `tests/test_server_restart_tcp.py`에서 Windows 내장 Mock에 버스 단절을 주입했다.
  단절 후 반납 → 제어권 재획득 → Bus Reconnect 및 반납 중 단절 → 제어권 재획득 → Server Restart에 성공했다.
  두 경우 모두 재획득 전에는 복구 요청이 `AUTHORITY_REQUIRED`로 거부됐다.
  반납 후 단절 상태의 피드백에서 `process_data_valid=false`, `motion_idle=[false]`를 확인했다.
- Python 회귀 시험 857건 중 856건 통과, Bash 전용 1건 제외. API 문서 57개 명령과 JSON 예제 61개 검증 통과.
  이번 검증은 로컬 Mock에서 진행했으며 운영 서버 배포와 실장비 시험은 포함하지 않았다.
