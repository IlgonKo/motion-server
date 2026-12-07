# TD-049 Stop 이후 Homing 시작 시 Halt 해제 누락

## 현재 상태

- 등록일: 2026-12-01
- 상태: `complete`
- 완료일: 2026-12-02
- 진행: 수정·회귀 검증 및 운영 적용 확인 완료. 기존 운영 로그에서 가상축 3/4/5의 Homing 완료와 PP 복원을 확인했다.
- 우선순위: 높음
- 작업 저장소: DT-Demo `/home/festo/Documents/motion-server`
- 관련: DEC-048, DEC-052, DEC-058, TD-047. TD-046의 운전 중 명령 접수 정책과 별개다.

## 문제와 근거

- DT Demo State Alignment의 PP 절대이동은 가상축 3/4/5의 Referenced 미설정으로 거부됐다.
  이후 Stop이 남긴 Halt(Bit 8)를 Homing 시작이 해제하지 않아 Controlword 0x011F가 전송됐다.
- 실제 조회: axis 3 mode_display=6, statusword=0x0027, referenced=false,
  actual_velocity=0, server homing=running. DT Demo는 완료를 기다리며 0.1초마다 조회한다.
- start_homing은 기존 Controlword의 Bit 4만 0→1로 만들며 Bit 8을 보존했다.
  실축 PySOEM과 가상축 모두 같은 handler 및 CMMT profile을 사용하므로 출력 결함은 공통이다.
- 제조사 Reference/CMMT-AS-S1.pdf (2026-02o), 335쪽 표 475:
  준비는 Bit 8=0 / Bit 4=0, 시작은 Bit 8=0 / Bit 4의 상승 에지다.
  Bit 8=1 / Bit 4=1은 Homing 취소다. 따라서 실축도 같은 시작 조건을 위반한다.
  물리 축을 움직여 현장에서 재현한 결과와 구분한다.

## 변경 이력

| 저장소 | 날짜(KST) / 커밋 | 확인 내용 |
|---|---|---|
| Motion Server | 2026-07-16 / 0627e741 | Homing에서 기존 Controlword를 보존하며 Start bit를 설정하는 코드 확인 |
| Motion Server | 2026-07-21 / 955170b4 | PP/CSP Stop에 Halt bit 설정 도입. Homing은 Start bit만 내렸다 올림. Stop→Home 결함 조합이 이때 존재 |
| Soft ESC | 2026-11-26 / 88d7f40 | F-KR 모델이 Halt 활성 시 Homing handler 실행을 차단하도록 변경. 이전 모델은 Homing에서 Halt를 검사하지 않아 서버 누락을 드러내지 않았음 |
| Motion Server | 2026-12-01 / c1fe2d5 (TD-047) | 기동·복구 준비 전이 수정이며 Homing/Stop handler 변경 없음. 이번 누락의 도입 커밋이 아님 |

- 위 이력은 원인 조건이 코드에 존재한 시점이다. 과거 모든 실장비 시험에서 실제 발생했다고 단정하지 않는다.
  Enable 등으로 Controlword가 0x000F로 재설정된 뒤의 Home은 기존 코드에서도 성공할 수 있다.

## 수정 계약과 책임 경계

- 기존 system/axis/home 및 system/axes/home 요청 계약을 유지한다.
- 대상 축의 기존 Enable 검사 후, 모드 전환 전에 Start bit를 내린다.
- Homing 모드 설정 후 대상 축의 Halt를 해제하고 Start=0인 PDO 주기를 전달한 뒤,
  Start=1의 새 상승 에지를 전달한다.
- 다른 축과 나머지 Controlword 비트는 보존한다. 자동 Enable/Fault Reset을 추가하지 않는다.
- 완료·Stop·Fault 처리에서 Halt를 임의로 해제하지 않는다. 정상 완료의 이전 모드 복원은 유지한다.
- 내부 Homing 시작 처리만 변경한다. 신규 API/configuration/capability는 없다.

## 구현 및 검증 계획

1. TD 등록 및 이력·제조사 근거 기록.
2. 수정 전 Stop→Home과 Halt/Start 동시 설정을 회귀 테스트로 재현.
3. Homing 시작의 bit 정리·전송 순서 수정.
4. CMMT-AS/ST 공통 경로, 대상 축 한정, Start 잔류, 미Enable 거부,
   정상 완료·정지 후 재실행 및 기존 Fault/Stop/준비 전이 회귀 검증.
5. 결과와 운영 적용 여부, 실제 장비 시험 여부를 구분해 기록.

## 완료 조건

- Stop 뒤 Home이 Halt=0/Start=0을 전송한 뒤 Halt=0/Start=1을 전송한다.
- Homing 진입 시 이전 모드의 잔여 Start로 조기 실행하지 않는다.
- 비대상 축 및 나머지 비트 보존, Disabled/Fault 축 자동 Enable/Reset 없음.
- 완료·Stop·Fault 회귀 및 CMMT-AS/ST 출력 검증이 통과한다.
- 적용 대상과 수동 확인 범위를 문서에 명시한다.

## 제외 범위

- Soft ESC 모델 변경, DT Demo polling 변경, Homing 자동 실행·자동 Enable.
- Homing timeout 정책, OperationException 상세 개선, TD-046 접수 정책 변경.
- 운영 서버 재시작/배포, 물리 축 Homing 이동, Node-RED 시험.

## 2026-12-01 구현 및 검증 결과

- Homing 모드 설정 전에 대상 축의 Start bit를 내린다. 모드 설정 후 Halt bit만
  해제하고 기존 2 PDO 주기의 Start=0 단계를 유지한 후 Start 상승 에지를 만든다.
- Enable/Fault Reset/기타 비트와 비대상 축을 유지한다.
  finish_homing과 Stop의 Halt 동작은 변경하지 않았다.
- 신규 tests/test_homing_command_contract.py의 7개 테스트에서 수정 전 8개 실패 항목
  (AS/ST·잔여 Start 서브케이스 포함)을 재현했다. 수정 후 전부 통과했다.
- CMMT-AS/ST 실제 profile의 mode 설정 경로와 주기별 Controlword를 기록하는
  격리 fixture로 검증했다. 물리 CMMT에 명령을 보낸 시험은 아니다.
- Stop→Home, Start 잔류, 대상 축 한정/기타 비트 보존, 다축 Home,
  Disabled/Fault 거부, 완료→Stop→재Home, 종료 시 Halt 보존을 확인했다.
- Homing·Stop·Drive Fault·기동 준비·Mock/PySOEM PDO parity **39개 통과**.
- 별도 Mock 서버와 실제 TCP를 사용하는 Pick & Place 정상 통합 **1개 통과**.
  사전 Enable/Homing 및 PP 시퀀스와 기존 API 응답을 함께 검증했다.
- 모두 별도 Docker 컨테이너에서 network=none, cap-drop=ALL,
  저장소 read-only mount로 실행했다. 운영 EtherCAT 인터페이스에는 접근하지 않았다.
- 실행 명령:
  - python3 -B -m unittest tests.test_homing_command_contract tests.test_stop_command_contract tests.test_drive_fault_response tests.test_axis_preparation tests.test_pdo_transport_parity
  - python3 -B -m unittest tests.test_ai_pick_place_tcp.PickPlaceTcpTests.test_normal_actual_tcp_and_mock_motion
- 변경 파일: homing.py, 신규 회귀 테스트, 본 TD, Remaining Tasks, Work Log 및 Basic API 설명.
- 구현 당시 운영 프로세스는 기존 모듈을 사용 중이었다. 소스 mount 기반 운영 컨테이너 재시작이 필요하며,
  동일 프로세스의 system/server/restart만으로 Python 코드가 다시 import되지는 않는다.
- 구현 검증 단계에서는 커밋·푸쉬·패키지 생성·운영 재시작 및 실제/Soft ESC 축 조작을 수행하지 않았다.
  이후 커밋·운영 적용 확인은 아래 2026-12-02 기록에 정리한다.
  Soft ESC 저장소는 이력·매뉴얼 대조만 수행했고 수정하지 않았다.

## 구현 당시 수동 확인 계획

- 적용 후 정지한 Enable 축에 Stop→Home을 요청하면, 로그 Controlword는
  기본 비트 구성에서 0x001F이며 0x011F가 아니어야 한다.
- 가상축의 Referenced=True와 Homing complete, 이전 모드 복원을 확인한 뒤
  State Alignment의 PP 이동이 완료되는지 확인한다.
- 실제 CMMT는 설정된 Homing method에 따라 이동하거나 좌표가 변경될 수 있다.
  사용자 운전 준비 후 별도 수동 시험한다. 아래 재평가는 기존 운영 기록 확인이며
  이번 작업에서 물리 축 Homing을 새로 실행한 시험과 구분한다.


## 2026-12-02 재평가 및 완료 근거

- 구현 커밋 aab401cdd9e62482399f80f781ad9f9733c646c7
  (fix: clear Halt before starting axis homing)은 main에 커밋·푸쉬됐다.
- 운영 컨테이너 시작은 2026-12-01 20:56:10 KST로, homing.py 수정
  20:49:28 KST보다 이후다. 기존 프로세스 미적용 상태는 해소됐다.
- 기존 운영 로그에서 다음 가상축 Homing 기록을 확인했다.
  모든 시작은 initial_referenced=false, Controlword=0x001F이며,
  완료는 Axis referenced / state=complete / Controlword=0x000F / mode=pp다.

| 축 | 시작(KST, 2026-12-01) | 완료(KST) | 결과 |
|---|---|---|---|
| 3 | 20:56:29.759 | 20:56:29.916 | Referenced 확인 및 PP 복원 |
| 4 | 20:56:35.219 | 20:56:35.376 | Referenced 확인 및 PP 복원 |
| 5 | 20:56:38.829 | 20:56:38.987 | Referenced 확인 및 PP 복원 |

- 2026-12-02 상태 조회에서도 가상축 3/4/5는 statusword=0x8023,
  mode=pp로 Referenced bit가 유지된다.
- 기존 물리 축 운전 기록에서는 축 1/2의 Homing complete도 확인했다.
  축 2의 앞선 시도는 authority_release로 stopped였고, 축 0은 시작 기록만 있어
  모든 물리 축의 Homing 성공이나 전체 State Alignment 완료를 주장하지 않는다.
- 이번 재실행: TD-048과 공통인 PDO parity를 중복 제외한 관련 회귀 72개,
  별도 Mock 서버/실제 TCP의 Pick & Place 통합 1개 모두 통과.
- Stop→Home의 Halt 해제와 Start 에지 순서, 잔여 Start 정리, 비대상 축·기타 비트 보존,
  Disabled/Fault 거부, 완료·Stop·Fault 회귀 및 AS/ST 공통 출력 검증을 다시 확인했다.
  현장 로그의 개별 PDO 주기 순서는 추정하지 않고 격리 회귀 시험으로 검증한다.
- 위 구현·자동 검증·운영 적용 및 가상축 완료 기록이 명시한 완료 조건을 충족하여
  complete로 종료한다. 운영 적용/가상축 확인 대기는 해소됐다.
- 이번 작업에서 운영 재시작이나 축 명령을 보내지 않았다. 기존 운전 기록을 읽었으며,
  CMMT-ST 실장비, 전체 State Alignment 및 모든 물리 축의 동작을 새로 인수한 것은 아니다.


## 후속 보완 (2026-12-07)

- TD-049의 Halt/Start 비트 처리와 별도로, 실제 Mode display 확인 누락 및 중복 Home의
  복귀 모드 덮어쓰기는 [TD-051](TD-051-homing-mode-confirmation.md)에서 보완한다.
- TD-049 완료 이력을 유지하며 TD-051 수정본의 실축 인수는 별도로 기록한다.
