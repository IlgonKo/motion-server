# TD-052 Servo Off 시 운전 지령 정리 및 재인가 후 이전 동작 방지

## 현재 상태

- 등록일: 2026-12-08
- 상태: `complete`
- 우선순위: 높음
- 진행: 공통 Disable 구현, 자동 회귀, 격리 Soft ESC 및 실장비 인수 완료.
- 관련: [TD-038](TD-038-authority-release-motion-shutdown.md), [TD-046](TD-046-motion-command-standstill-admission.md),
  [TD-051](TD-051-homing-mode-confirmation.md), DEC-050, DEC-052

## 발생 조건 및 근거

- Motion Server `f94580d`, DT Demo `84d6a97`. Sync 모드에서 Pendant 1 → 2 전환 후 Servo On했을 때
  실제 Y축 1이 +방향 한계까지 이동하고 Fault가 발생했다는 사용자 보고. 가상 Y축은 4번이다.
- 17:43:55.663 KST `dt-demo-125`에서 두 Y축에 `+99.996 mm/s`를 지령했다. 17:43:56.563
  `dt-demo-126`에서 6축 Disable, 17:44:00.236 `dt-demo-127`에서 Enable이 접수됐다.
  이후 한 차례 더 Disable/Enable이 있었고 실축 1에서 17:44:01.790 Warning, 17:44:03.817
  Fault가 검출됐다. 이 사이 추가 `move_vel` 요청은 없다.
- `move_vel`은 RxPDO의 `0x60FF`에 목표 속도를 쓴다. 직접 Disable API는 현재 위치 유지와
  `0x0007`을 적용하고 내부 생성기의 `command_velocity`도 위치 유지 과정에서 0으로 만들지만,
  RxPDO `target_velocity`는 유지한다. Enable은 `0x000F`만 설정하므로, PV에서 남은 목표 속도가
  재인가 후 사용될 수 있다. 사고 순간 PDO 캡처와 드라이브 Fault 상세 코드가 없어 실제 장치의 재개
  조건 및 최종 Fault 상세 원인은 미확정이다.

## 모드별 변경 전 동작

| 운전 모드 | 직접 Disable 경로의 처리 | 통합 시 확인할 사항 |
| --- | --- | --- |
| PV | 위치 목표를 현재 위치로 맞추고 내부 생성기를 초기화한다. RxPDO `0x60FF`를 지우는 처리가 없다. | 실제 Disable PDO에서 `0x60FF=0`과 `0x0007`을 확인하고, 새 속도 없이 Enable해도 위치가 변하지 않아야 한다. |
| Jog | 진행 중 전이를 취소하고 `0x0007`로 Jog 방향·속도 비트를 끈다. `jog_stop`의 이전 모드 복원 대기는 수행하지 않는다. | 준비·운전·복원 중 Disable 이후 지연된 Start 또는 복원이 출력을 덮어쓰지 않고, 재인가만으로 Jog가 시작되지 않아야 한다. |
| Homing | 대상이 진행 중 Homing에 포함되면 `finish_homing()`이 Start 비트를 해제하고 세션의 이전 모드를 복원한 뒤 대상 축 `0x0007`을 보낸다. | 이전 모드 복원 PDO는 최종 Disable 전에 전송될 수 있다. 이전 모드가 PV이고 0이 아닌 목표 속도가 남아 있으면, 최종 Servo Off 전에 복귀 지령이 나가는 위험을 확인한다. 준비 중/실행 중 취소와 다축 Homing 범위도 확인한다. |
| PP | 현재 위치를 PDO 목표로 쓰고 내부 생성기를 초기화한다. `0x0007`은 PP 새 목표 비트를 끄며, Enable은 새 목표 핸드셰이크를 실행하지 않는다. | 이전 목표를 재개하지 않으며 새 명시적 PP 명령만 움직임을 시작하는지 확인한다. |
| CSP | 대상 축 목표를 현재 위치로 맞추고 내부 궤적 생성기를 초기화한다. 활성 궤적과 대상이 겹치면 공통 궤적 상태를 비활성화한다. 이후 정상 CSP PDO 준비에서 정지 지령의 `velocity_offset`을 반영한다. | 대상의 기존 궤적과 매핑된 velocity offset이 재인가에 남지 않고, 기존 다축 궤적 취소 범위를 보존하는지 확인한다. |

## 수정 방향과 책임 경계

- 단축·다축 Disable은 현재 같은 API handler `disable()`을 사용한다. handler는 대상 선택,
  Homing·궤적 정리 및 API 응답을 담당하고, 축별 지령 정리와 비활성화는 이미 연결 단절 및 정상
  제어권 해제 실패에 쓰는 `disable_motion_axes()`로 통합한다. 내부에서 `disable_axis_motion()`이
  `stop_axis_motion()`으로 모드별 지령을 정리하고 `0x0007`을 설정한다.
- 제어권 정상 해제의 controlled Stop과 실제 Disable의 차이는 DEC-050을 따른다. 공개 API,
  Homing 완료 판정, Jog 정상 Stop의 3사이클·복원 계약과 일반 모션 접수 제한은 별도 변경 대상이다.
- Homing 중 Disable은 이전 모드로 전환하는 첫 PDO부터 잔류 PV 지령이 적용되지 않도록
  정리 순서를 확인한다. 단순히 마지막 단계에서 공통 helper를 호출하는 것만으로 이 구간이
  보장되는지 검증하고, 필요하면 Disable 경로의 모드 복원 순서를 조정한다.
- 한 축의 지령 정리에 실패해도 해당 축과 다른 대상 축의 비활성화 시도 및 기존 부분 실패
  보고를 보존한다. 지정하지 않은 축의 출력과 기존 Homing/Trajectory 작업 단위의 취소 범위를
  검증한다. DT Demo와 Soft ESC 구현 변경은 이 TD의 범위에서 제외한다.

## 구현 결과

- 단축·다축 Disable은 `disable_motion_axes()`를 호출한다. 활성 모드와 관계없이 매핑된
  `0x60FF`(Target velocity)와 `0x60B1`(Velocity offset), 서버 속도 지령을 0으로 정리한다.
  현재 위치를 유지하도록 목표와 궤적 생성기를 갱신하고 `0x0007`로 비활성화한다.
- Disable 대상과 겹치는 Homing 작업은 대상 축의 `0x0007`을 준비한 다음 취소한다.
  지연된 Homing Start를 취소하고, 작업에 포함된 축의 Start 비트·잔류 지령을 지운 상태에서
  이전 모드로 복원한다. Disable 대상으로 지정하지 않은 Homing 축은 Enable 상태를 유지한다.
- Jog 전이 도중 Disable은 대기 중 요청을 취소한다. PP와 CSP는 현재 위치를 목표로 잡고
  기존 CSP 궤적 취소 범위를 적용한다.
- 한 축의 지령 정리에 실패해도 모든 대상의 `0x0007` 설정을 시도한다. 다축 명령은 성공한 축과
  실패한 축을 부분 실패 응답에 담는다.

## 검증 · 2026-12-08

- 운영 EtherCAT과 분리된 두 가상 CMMT 축에서 PySOEM으로 Soft ESC와 통신했다. 두 축을 PV에서
  `+8/-8 mm/s`로 이동시키고 Servo Off 후 새 속도 지령 없이 Servo On했다.

| 관측값 | 기존본 `f94580d` | 수정본 |
| --- | --- | --- |
| Servo Off PDO의 `0x60FF` 원시값 | `+8 / -8` | `0 / 0` |
| Servo On PDO의 `0x60FF` 원시값 | `+8 / -8` | `0 / 0` |
| Servo On 뒤 실제 위치 변화(0.35초) | `0 / 0 mm` | `0 / 0 mm` |

- 기존본은 잔류 값을 송신했으며, 시험한 Soft ESC 모델에서는 실장비에서 보고한 재이동이 재현되지 않았다.
  수정본의 서버 속도 지령과 실제 속도는 모두 0이었고, 새 `-8/+8 mm/s` 지령을 보내자 두 축이 이동했다.
- Python 회귀 147건 통과. 단축·다축 Disable, 비대상 축, 부분 실패, 제어권 해제·연결 단절,
  Jog 준비·운전·복원, Homing 준비·실행 중 취소와 첫 PV 복귀 PDO, PP와 CSP를 확인했다.
- 격리 시험의 원시 PDO와 절차는 작업 증적 `.codex_output/td052-softesc-20261208/`에 있다.

### DT-Demo 실장비 인수 · 18:13 KST

- 수정본을 적용한 8-slave EtherCAT Bus에서 실제 Y축 1과 Soft ESC Y축 4를 PV로 시험했다.
  두 축에 `+2 mm/s`를 약 210 ms 지령한 뒤 Stop 요청 없이 Servo Off하고, 새 속도 지령 없이 Servo On했다.
- 송신 PDO에서 이동 중 `0x60FF=2/2`, Servo Off `0x0007`의 18프레임과 Servo On `0x000F`의
  148프레임 모두 `0x60FF=0/0` 및 `0x60B1=0/0`을 확인했다. 서버 속도 지령도 양쪽 모두 0이었다.
- Servo On 확인 후 1초간 피드백을 관측했다. 최대 속도는 두 축 모두 `0 mm/s`였고, 정지 확인
  위치 대비 최대 위치 변화는 실제 `0.016 mm`, 가상 `0 mm`였다. 이전 PV 이동은 재개되지 않았다.
- 새 `-2 mm/s` 지령에서 두 축의 실제 속도가 `-2 mm/s`에 도달했다. 시험 후 두 축을 Servo Off하고
  제어권을 반납했다. 서버 상태는 정상이며, 다른 축의 Controlword와 목표 속도 유지도 송신 PDO로 확인했다.
- 서버 요청 ID `python-e418fa-5`~`-12` 및 증적 `.codex_output/td052-softesc-20261208/physical-result.log`.

## 완료 조건

- `system/axis/disable` 및 `system/axes/disable`의 축별 Disable 처리와 연결 단절·해제 fallback이
  공통 지령 정리 경로를 사용한다.
- 격리 Soft ESC에서 기존본의 `PV에서 0이 아닌 속도 지령 → Servo Off → 새 속도 없이 Servo On`을 먼저
  재현하고, 수정본에서 실제 송신 `0x60FF=0`, 서버 속도 지령 0, 재인가 후 이동 없음을 확인한다.
  최신 속도 지령을 새로 보내면 정상 동작하는지 확인한다.
- Jog 준비·운전·복원, Homing 준비·진행 중 Disable, PP 재인가 및 CSP 궤적 취소를 회귀 검증한다.
  특히 Homing 종료 중 PV 복귀 첫 PDO에 0이 아닌 목표 속도가 함께 전송되지 않는지 확인한다.
- 단축/다축, 대상 외 축, 부분 실패, 연결 단절 및 정상 제어권 해제의 동작을 비교 기록한다.
  운영 혼합 EtherCAT Bus에서 사고 조건을 재현하는 시험은 별도 승인과 장비 확인 후에만 다룬다.
