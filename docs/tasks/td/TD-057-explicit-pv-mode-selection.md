# TD-057 명시적 PV 모드 전환과 속도 지령 분리

## 현재 상태

- 등록일: 2026-12-10
- 상태: `complete`
- 완료일: 2026-12-10
- 우선순위: 높음
- 관련: DEC-059, [TD-034 속도 지령](TD-034-linear-rotary-velocity-command.md),
  [TD-046 정지 접수](TD-046-motion-command-standstill-admission.md),
  [TD-053 PV 자동 진입](TD-053-pp-setpoint-handshake.md),
  [TD-055 공통 정지 판정](TD-055-axis-standstill-motion-state.md).

## 계약

- 사용자가 `system/axis/mode`로 축의 PV 모드를 선택하고, 모드 확인 Success를 받은 뒤 속도를 보낸다.
- `system/axis/move_vel`과 `system/axes/move_vel`은 유효한 PDO에서 모든 대상 축의 PV
  Mode Display가 확인되고 서버 모드 및 PDO 출력 모드와 일치할 때 접수한다. 속도 0인 축도 동일하다.
  하나라도 미확인이면 `INVALID_STATE`/`pv_mode_unconfirmed`로 전체 요청을 거부한다.
- 속도 지령은 모드와 Controlword를 변경하지 않는다. 확인된 PV에서 연속 속도 갱신, 송신 확인 후
  Success, 제어권·Servo On·Fault·속도 한계와 명시적 Stop 이후의 정지 보호를 유지한다.
- 명시적 모드 전환 로그는 새 Mode Display 확인 후 성공을 남기고, 시도한 전환이 실패하면 사유를
  남긴다. 속도 갱신 결과는 기존 요청과 응답으로 추적한다.

## 완료 조건

- PP 단축, PP/PV 혼합 다축, PV 표시 지연에서 속도 지령이 거부되고 축 상태·모드·속도가 보존된다.
- 명시적 전환 확인 뒤 선형·회전축의 속도 갱신과 0속도 처리, Stop·Disable·취소 경계가 회귀를 통과한다.
- Axis Control Panel은 모드 선택에서 명시적으로 요청하고 확인된 모드에서 Run을 보낸다.
- API 문서·스키마와 기존 TD의 대체 관계를 정리하고 자동 검증 결과를 기록한다.

## 범위

- Motion Server의 PV 진입과 속도 지령을 다룬다. Jog/Homing, CSP 전용 동작과 DT Demo는 이번 작업 범위 밖이다.

## 구현과 검증 결과

- 명시적 모드 전환과 PV 속도 출력 확인을 분리했다. 속도 지령은 대상 전체의 모드를 검사한 뒤
  목표 속도를 반영하며, 송신과 새 유효 PDO 확인 후 응답한다.
- 명시적 모드 변경 성공·실패 상태 로그를 복원했다. Axis Control Panel은 다축 Run 및 반복
  운전에서 이미 확인된 축 모드를 사용한다.
- 격리 기능 회귀 147건 통과. Mock TCP에서 단축 PP와 PP/PV 혼합 벡터의 전체 거부,
  명시적 모드 전환 후 6축 연속 갱신 및 Stop 후 재접수 경계를 확인했다.
  Mode Display 지연·타임아웃과 Axis/Gamepad Control Panel 단위 테스트를 포함한다.
- API 문서 검사 57개 명령, 61개 JSON 예제, 오류 0건. 별도의 예외 처리 정적 검사에서
  기존 allowlist 불일치 1건이 기준 커밋과 변경본에서 같은 항목으로 재현됐다.
- 실장비 시험 및 운영 적용은 이번 검증에 포함하지 않았다.
