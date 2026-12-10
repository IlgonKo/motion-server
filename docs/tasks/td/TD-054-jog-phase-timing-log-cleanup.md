# TD-054 Jog 단계 시간 측정 로그 제거

## 현재 상태

- 등록일: 2026-12-10
- 상태: `complete`
- 우선순위: 낮음
- 관련: [TD-046 Jog 비동기 상태 전이 및 실장비 전이 시간 측정](TD-046-motion-command-standstill-admission.md)

## 배경

- TD-046 실장비 시험에서 Jog 정지·모드 복원 시간을 측정하기 위해 추가한 `Jog phase timing` 로그가
  정상 운전 중에도 출력된다. DT Demo 요청 `dt-demo-7552`(축 0)와 `dt-demo-7551`(축 3)의
  `jogging → stopping` 및 `stopping → restoring` 출력에서 확인했다.
- `motion_server/handlers/command/jog.py`의 `JogTransition._log_phase()`가 `arm()`과 `finish()`에서
  축, 요청 ID, 단계, 경과 시간 및 첫 PDO 송신 시점을 출력한다.

## 수정 범위

- `Jog phase timing` 출력을 제거한다. 정상 Jog의 상태 전이, PDO 전송, 정지 확인, 모드 복원 및
  타임아웃 판정에 사용하는 시각·주기 추적을 보존한다.
- 복원 모드 확인 시점을 측정하던 `Jog restore mode confirmed` 임시 로그도 제거한다. Jog 완료·실패·타임아웃을 기록한다.

## 완료 조건

- 정상 Jog Start·Stop과 이전 모드 복원, 두 축 Sync Jog Stop에서 `Jog phase timing`과 `Jog restore mode confirmed`가 출력되지 않는다.
- 기존 Jog 전이 테스트에서 정지 확인·모드 복원·타임아웃과 요청 응답이 유지되고, 타임아웃 시 실패 진단을 확인한다.

## 검증 · 2026-12-10

- `Jog phase timing` 출력 제거를 로그 회귀에서 확인했다. 별도 모드 복원·타임아웃 진단과 타이밍 검사는 유지했다.
- 격리 TCP에서 2축 Jog Stop 8쌍의 정지·PP 복원 및 두 세션 유지를 확인했다.
