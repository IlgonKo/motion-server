# TD-061 Homing 종료 및 이전 모드 복원 기준을 드라이브 상태로 판단

- 등록일: 2026-12-21
- 상태: `in_progress`
- 진행: 2026-12-21 Motion Server·내장 가상축 구현, Windows Mock 검증 및 Linux FMU v2 연동 16건 통과. 실축·M3 전체 경로 검증 대기.
- 우선순위: 높음
- 관련: [DEC-042](../../decisions.md#dec-042-api-schema와-외부-시퀀스-작성-가이드의-책임-분리),
  [TD-049 Halt 해제](TD-049-homing-halt-clear.md), [TD-051 모드 확인](TD-051-homing-mode-confirmation.md),
  [TD-056 비동기 Homing 처리](TD-056-axis-fault-reset-heartbeat.md)

## 배경과 변경 전 문제

Soft ESC M3에서는 EtherCAT, DTC와 Omniverse 간 UDP 통신, CMMT FMU 계산이 독립 주기로 동작한다.
Time Gearing으로 모델 시간이 빨라지면 재Homing 중 B15(Referenced)가 한 번의 수신 간격 안에
`1 → 0 → 1`로 바뀔 수 있다. 드라이브가 정상 종료해도 DTC 또는 Motion Server에는 계속 1로 보인다.

`c23f6bc`의 [homing.py](../../../motion_server/handlers/command/homing.py)에서는 시작 직전 B15가
0이면 이후 1을 확인하고, 이미 1이면 `referenced_seen_low`에 OFF 관측을 기록한 뒤 1을 확인한다.
`running` 진입 후 50 ms는 완료 판정을 시작하는 최소 시간이다. 실행 중 별도 제한 시간이 없어
OFF를 놓치면 B4 해제와 이전 모드 복원이 계속 보류될 수 있다.

## 합의한 책임과 처리 방향

- 드라이브와 FMU가 Homing을 수행하고 현재 상태를 제공한다. DTC는 지령과 상태를 전달한다.
  상위 애플리케이션은 다음 시퀀스 진행 여부를 결정한다.
- Motion Server는 현재 축 상태로 명령 수용 여부를 판단하고 Controlword와 운전 모드를 관리한다.
  현재의 원점 참조가 어느 요청으로 생성됐는지 추적하는 기능은 추가하지 않는다.
- 기존 API와 상태 조회 형식, TD-049·051·056의 시작 절차 및 비동기 처리를 유지한다.
  최초 Homing과 재Homing에 같은 종료 기준을 적용한다. B15는 축의 원점 참조 유효성에 사용한다.
  정상 종료 조건에서 B15 값과 OFF 전이 관측 의존성(`referenced_seen_low`)을 제거한다.

### 확정한 정상 처리 순서

1. 기존 접수 조건을 확인하고 이전 운전 모드를 보존한다.
2. B4=0을 송신하고 Homing 모드로 전환한다. 실제 Mode Display(`0x6061=6`)를 확인하고
   B8(Halt)=0, B4=0에서 시작 가능 상태를 다시 확인한다.
3. B4를 1로 올린다. Start 송신 확인 시 `system/axis/home`에 `Success`를 한 번 반환한다.
4. **정상 종료를 확인할 때까지 B4=1을 유지한다.** Start 송신 이후의 유효한 Homing 모드 피드백에서
   Statusword `B13=0, B12=1, B10=1`을 확인한다. 진행 중 비트 조합의 관측을 요구하지 않는다.
5. Homing 모드에서 B4=0을 송신하고 기존 PDO 송신 확인 절차를 거친다.
6. 이전 모드를 요청하고 실제 Mode Display가 복원된 뒤 `complete`로 표시한다.

오류·Stop·Disable·Fault·제어권 상실 시에는 정상 완료를 기다리지 않고 기존 정지·취소 절차를 우선한다.

## CiA 402와 CMMT의 Homing 제어 비교

[CiA 402-2와 IEC 표준의 관계](https://www.can-cia.org/can-knowledge/cia-402-series-canopen-device-profile-for-drives-and-motion-control)에
따라 [IEC 61800-7-201:2015 §11.4 표 120·121](https://www.elecenghub.com/NewSamples/AENOR/192178481/UNE-EN-61800-7-201-2016-2.pdf#page=1)을
대조했다. 2024년 개정 CiA 402-2의 해당 조항은 별도로 확인하지 않았다.

| 근거 | Controlword B4와 B8의 의미 |
|---|---|
| IEC 표 120 | B8=0일 때 B4가 유효하다. B4=0은 시작하지 않음, B4=1은 시작 또는 계속이다. B8=1이면 Halt option code(`0x605D`)에 따라 정지한다. B4 하강 에지의 효과는 별도로 명시하지 않는다. |
| CMMT-AS 335쪽 표 475 | B8=0에서 B4 상승 에지로 시작한다. 진행 중에는 B8=0, B4=x로 표시하고 취소는 B8=1, B4=1로 표시한다. |
| CMMT-AS 336쪽 표 476 | 미참조·중단 상태의 설명에 B4 하강 에지에 의한 중단을 포함한다. |
| 사용자 실축 시험 | B8=0에서 Homing 시작 후 B4를 내려도 동작이 계속됐다. 표 475의 진행 중 조건과 일치한다. |

표 476의 하강 에지 설명은 시험한 장치의 동작과 달라 오기 가능성이 있다. 제조사 정정 여부는 미확인이다.
정상 처리에서는 어느 해석에서도 시작 직후 B4를 내릴 필요가 없다.
취소 시에는 B4 해제만으로 정지를 판단하지 않고 Halt 등 장치별 취소 조건과 실제 정지 응답을 검증한다.

## 상태 확인과 이전 모드 복원

IEC 표 121은 Homing 모드에서 Statusword B13·B12·B10으로 상태를 구분한다. `0·1·0`은 원점을
획득했지만 목표 미도달인 상태이므로 복원하지 않는다. `0·1·1`은 정상 종료다. B15 전이는
이 표의 완료 조건에 포함되지 않는다.

아래 조합은 [Festo CMMT-AS-S1 2026-02o, 335~336쪽 표 475·476](../../../Reference/CMMT-AS-S1.pdf#page=335)을 따른다.
B15 열은 제조사가 기재한 참조 상태다. Homing 모드에서 B12는 Homing attained이고 PP 모드에서는
Set-point acknowledge이므로 실제 Mode Display와 함께 해석한다.

| B15 | B13 | B12 | B10 | 드라이브 상태 | 처리 방향 |
|---|---|---|---|---|---|
| 0 | 0 | 0 | 1 | 미참조 또는 중단 | 시작 준비·취소 단계와 함께 판단 |
| 0 | 0 | 0 | 0 | Homing 진행 중 | 이전 모드 복원 보류 |
| 1 | 0 | 1 | 1 | 참조 완료 및 정지 | 유효한 종료 상태와 B4 해제 송신 확인 후 이전 모드 복원 |
| 0 | 1 | 0 | 0 | Homing 오류, 이동 중 | 정지 처리 우선 |
| 0 | 1 | 0 | 1 | Homing 오류, 정지 | 오류로 종료 |

## 재Homing 직후 조기 복원 위험 평가

중간 진행 상태를 놓쳐도 드라이브가 이미 정상 종료했다면 복원 절차를 시작할 수 있다. 주의할 경우는
**시작 직전부터 완료 조합이 유지되고, Start 처리 전의 상태가 송신 확인 뒤에도 전달되는 경우**다.
예를 들어 [Homing 방법 37](../../../Reference/CMMT-AS-S1.pdf#page=326)에서 축을 이동한 뒤 현재 위치를
새 원점으로 지정하려면 기존 참조가 유효해도 드라이브가 새 시작 지령을 처리해야 한다.
이전에 완료된 상태만 보고 모드를 복원하면 새 원점이 적용되지 않은 채 다음 지령을 받을 수 있다.

- 기존 Start 송신 확인은 해당 Controlword와 모드가 실린 PDO 교환을 확인한다.
  [M3 ADR-012](https://github.com/IlgonKo/ethercat-device-simulator/blob/fa9f419/Doc/Design/ADR-012-external-model-interface.md)에서
  새 EtherCAT 응답에 직전 모델 출력이 사용될 수 있다. 송신 확인이나 고정 50 ms 경과만으로
  FMU가 Start를 처리했는지는 보장되지 않는다.
- **검증은 포함하되 별도 요청 추적이나 고정 지연을 선제적으로 추가하지 않는다.** 시작 준비 단계에서
  이전 완료 조합이 해제되고 실제로 새 Homing이 끝날 때까지 해제 상태가 유지된다면 기존 시작 절차로 충분하다.
  Start 처리 전에 이전 완료 조합이 계속 노출되는 경로가 확인되면 그 경로의 준비 상태 또는
  피드백 갱신 조건을 보완한다. B15 OFF 관측을 다시 필수로 만들지 않는다.

## Motion Server 구현

- [Homing 처리](../../../motion_server/handlers/command/homing.py)는 Start 송신 확인 이후 새 유효 PDO와
  송신 모드·Controlword를 대조한다. 실제 모드가 Homing이고 Operation Enabled인 대상 전체에서
  같은 주기의 B13·B12·B10이 정상 종료 조합일 때만 B4를 내린다. B15 이력은 저장하지 않는다.
- 실축과 M3의 시작 직후 피드백 지연을 아직 확인하지 못해 기존 `running` 진입 후 50 ms 유예를
  유지했다. B13 오류는 즉시 정지 처리하고, B13=1·B10=0이 유지되는 동안 모드 복원을 보류한다.
  기존 시작·복원 제한 시간은 각각 2초다. 실행 시간에 대한 새 제한은 추가하지 않았다.
- [내장 가상축](../../../device/virtual_servo_drive/servo_model.py)은 모드 진입 시 이전 B12를 지우고
  PP에서는 ACK, Homing에서는 원점 획득을 표시한다. B15는 모드 전환 뒤에도 보존한다.
  Homing 오류는 B13으로 표시하며 B3 Drive Fault와 구분한다. Halt·Disable 중에는 지연된 원점 설정이 실행되지 않는다.

## 남은 연동 검증

- 실축과 M3에서 B4=0인 준비 구간부터 Start 반영까지 B13·B12·B10을 대조한다. 새 원점이 적용되기
  전에 이전 완료 상태가 50 ms 유예 이후까지 남는 경우 현재 값만으로는 두 상태를 구분할 수 없다.
- M3는 아래 시험에서 확인한 FMU v2를 DTC·UDP·Omniverse 경로에 연결해 시험한다.
  B10·B15만 제공하면 정상 종료를 판정할 수 없다. 실행 중 완료·오류가 모두 확인되지 않으면
  기존처럼 정지·취소 전까지 대기가 지속될 수 있다.
  Soft ESC·DTC·Omniverse 구현 변경은 별도로 진행한다.

## 완료 조건

- 최초 Homing과 재Homing 모두 한 번의 요청으로 시작한다. 중간 B15 OFF가 보이지 않아도
  정상 종료를 확인하면 B4 해제 송신 후 이전 모드로 복원한다. B12=1, B10=0에서는 복원하지 않는다.
- 지연된 Start와 한 주기 안에 끝난 Homing을 구분해 시험한다. 원점이 달라지는 재Homing에서
  새 기준 좌표가 적용됐는지 시험 결과로 확인한다. 서버에 위치 비교 조건을 추가하지 않는다.
- 진행 중 중복 Home과 충돌하는 운전 지령을 차단한다. 오류·Stop·Disable·Fault·제어권 상실·통신 이상 시
  정지·취소를 우선하고 늦은 피드백이 정상 완료나 자동 재시작을 유발하지 않는다.
- 내장 Mock에서 지연·중간 상태 누락·오류를 재현하고 실축과 M3 가상축에서 상태 조합과 복원 순서를
  대조한다. 기존 응답 시점, 상태 조회, Heartbeat·Feedback 유지와 PP의 B12 동작을 회귀 검증한다.

## 2026-12-21 Windows 검증

- 단위 시험에서 B15 값과 무관한 완료, B12 또는 B10 누락, 유효하지 않은 PDO, PP의 B12,
  시작 직후 이전 완료 상태가 40 ms까지 보이는 경우, 오류와 Stop 우선순위를 확인했다.
- 내장 Mock TCP 시험에서 모드 전환을 0.8초 지연해도 다른 클라이언트가 상태와 Feedback을 받았다.
  첫 Homing 후 PV로 복귀하고 PP로 2 mm 이동한 뒤, 두 번째 Homing은 모델 한 주기에 완료되도록 했다.
  B15 OFF 관측 없이 실제 좌표가 0 mm로 바뀌고 PP로 복귀했으며 Homing의 B12가 PP ACK로 남지 않았다.
- Windows 전체 회귀 845건 중 844건 통과, Bash 전용 인자 검사 1건 제외. API 문서 검사에서
  명령 57개와 JSON 예제 61개 오류 0건. 이 Windows 시험에서는 Node-RED, 실축, 외부 Soft ESC를 사용하지 않았다.

## 2026-12-21 FMU v2 연동 검증

로컬 Linux 컨테이너에서 Motion Server의 TCP API와 Mock Master·Slave의 PDO 경로를 사용했다.
시험용 어댑터가 내장 서보의 계산을 대신해 Soft ESC의 직선축·회전축 FMU v2 바이너리를 FMI 3.0으로 실행했다.
FMU 계산 간격은 2 ms로 고정했다. 두 모델에서 PDO 주기 2 ms와 10 ms로 아래 네 시나리오를
각각 실행해 **16건 모두 통과**했다.

| 시나리오 | 관측 결과 | 통과 |
|---|---|---|
| 최초 Homing | PV에서 시작해 정상 종료 후 B4를 내리고 Mode Display 3으로 복원했다. | 4/4 |
| 가속 재Homing | PP로 직선축 5 mm, 회전축 0.005 rad까지 각각 이동했다. Start 직후 FMU를 50회 계산해 마지막 출력만 전달했다. 서버가 B15 OFF를 놓쳐도 두 모델 모두 새 좌표 0과 PP 복귀를 확인했다. | 4/4 |
| Start 전달 120 ms 지연 | FMU 입력의 B4만 늦췄다. 대기 중에는 기존 좌표와 `0x8427`이 유지됐고 50 ms 유예 후에도 조기 복원되지 않았다. Start 반영과 원점 설정 후 PP로 복귀했다. | 4/4 |
| 진행 중 Stop | 원점 설정을 취소하고 Homing 시작 시점의 좌표를 유지했다. PP로 복귀한 뒤에도 상태는 `stopped`였다. | 4/4 |

가속 재Homing에서 FMU 내부의 B15는 일시적으로 0이 됐지만 서버에는 계속 1로 전달됐다.
서버가 받은 Statusword는 준비 `0x8427` → 완료 `0x9427` → B4 해제 후 `0x8427` → PP 복귀 `0x8027` 순이었다.
정상 종료 시 Homing 모드에서 B4=0을 두 PDO 주기 송신한 뒤 이전 모드로 복원했다.
각 시험 구성에서 제어용·조회용 TCP 연결이 재접속 없이 유지됐다. Start 지연 중에도 상태와 Feedback을
수신했고 중복 Home은 `OPERATION_CONFLICT`로 거부됐다.

이 조건에서는 B15 OFF를 별도로 보존할 필요가 없었다. 지연 시험 중 FMU가 제공한 준비 상태는 B12=0이었다.
M3에서 이전 완료 출력 `0x9427`이 그대로 남는 경우와 실축 동작은 아직 검증하지 않았다.

시험한 파일의 SHA-256은 Soft ESC TD-010의 검증 기록과 일치한다.

| FMU | SHA-256 |
|---|---|
| `FKrCmmtLinear-v2-linux.fmu` | `7ca1f823477e6df1d24c49ed5c90acc2e535ce28b380a87f32e07abce637666b` |
| `FKrCmmtRotary-v2-linux.fmu` | `c8f706aeb25710305ab65af6b22f6bc263411909d5a062d8bec61944fbfdc7c8` |
