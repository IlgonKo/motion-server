# TD-051 Homing 모드 확인 누락 및 중복 요청의 복귀 모드 덮어쓰기

## 현재 상태

- 등록일: 2026-12-07
- 상태: `complete`
- 완료일: 2026-12-07
- 우선순위: 높음
- 진행: 구현·서버 회귀 149개 통과 및 사용자 서버 재시작 후 수동 시험 완료 확인을 근거로 종료.
- 관련: TD-049, DEC-050, DEC-052
- 작업 저장소: DT-Demo /home/festo/Documents/motion-server

## 문제와 확인 근거

- Homing은 0x6060=6 설정 후 고정 PDO 주기만 교환하고 Start를 올린다.
  실제 0x6061 Mode display=6 확인이 없어 모드 전환이 늦으면 첫 Start를 놓칠 수 있다.
- 2026-12-07 실축 1 로그(KST): 19:51:04 첫 Home은 원래 모드 pv,
  19:51:07 두 번째 Home은 원래 모드 homing으로 기록됐고 19:51:27 완료됐다.
- 진행 중 중복 Home이 기존 original_motion_modes를 덮어쓴다. 현재 상태 조회에서도
  완료 후 motion_mode=homing / Mode display=6이 확인되어 원래 pv로 복귀하지 못했다.
- 격리 fixture에서 모드 전환을 12주기 지연하면 첫 Start가 Mode display=3에서 전송되고,
  두 번째 요청에서는 6이 되어 시작하는 증상을 재현했다. 실제 첫 Start 순간 PDO를
  확보한 것은 아니므로 실축의 지연 원인까지 확정한 결과와 구분한다.
- 조사 증거: .codex_output/homing-investigation-20261207/

## 수정 계약과 책임 경계

- 기존 system/axis/home, system/axes/home 요청·결과 형식과 완료 판정은 유지한다.
- 공개 API·설정·장치 capability를 추가하지 않는다. 변경은 Homing 시작 절차에 한정한다.
- 준비/실행 중 Home 재요청은 OPERATION_CONFLICT로 거부한다.
  현재 서버가 한 Homing 작업을 관리하므로 다른 축을 지정한 Home도 기존 작업을 덮어쓰지 않는다.
  최초 axes·복귀 모드·Referenced 관찰 이력을 그대로 보존한다.
- 이전 Start=0을 먼저 전송하고 Homing 모드를 요청한다. 모든 대상 축의 실제 Mode display=6 및
  Operation enabled/Fault 상태를 확인한 뒤 Halt=0/Start=0 주기를 보내고 새 Start 상승 에지를 만든다.
- 모드 전환 대기 한도는 내부 상수 2초다. 미확인 시 TIMEOUT으로 실패하며 자동 재시작하지 않는다.
- 긴 모드 전환 대기는 기존 DeferredResponse를 사용하여 cyclic/Feedback/Heartbeat·다른 요청 처리를 유지한다.
  공개 Homing 상태 starting은 시작 준비, running은 Start 전송 후를 뜻한다.
- 준비 timeout/실패 시 Start를 낮추고 Halt를 유지하여 지연된 자동 시작을 막는다.
  PDO 요청 모드를 최초 모드로 복원하되 Halt는 유지하여 이전 운전을 자동 재개하지 않는다.
  정상 완료/명시적 Stop의 기존 모드 복귀는 유지한다.
- 준비 중 Stop·Disable·Drive Fault·제어권 해제·연결 종료·runtime 교체 이후에는
  이전 pending 요청이 뒤늦게 Start를 보내거나 새 Homing 상태를 덮어쓰지 않는다.
- DEC-052의 Fault 축 비활성화/모드 복원을 덮어쓰거나 자동 Enable/Fault Reset을 추가하지 않는다.
- TD-049의 Halt 해제와 Start 에지 계약, 비대상 축 및 나머지 Controlword 비트를 보존한다.

## 검증 계획

- 즉시 전환, 7주기보다 느린 전환 및 전환 미완료를 AS/ST 공통 profile로 검증한다.
- 단축/다축 Home에서 모든 대상의 모드 확인 전에는 Start가 없음을 검증한다.
- 모드 전환 중 Fault/Disabled/통신 실패와 timeout에서 Start가 발생하지 않음을 검증한다.
- 준비 중/실행 중 중복·잘못된 재요청이 기존 작업과 복귀 모드를 변경하지 않음을 검증한다.
- 정상 완료 후 최초 PP/PV 모드 복귀 및 Stop/Fault/제어권/연결 종료 경계를 검증한다.
- 지연 대기 중 status/Feedback/TCP 응답 및 request_id 상관관계를 확인한다.
- 기존 Homing·Stop·Drive Fault·권한 해제·Mock TCP 및 Schema 회귀를 실행한다.
- 실제 수정본 적용 후 한 번의 Home 요청으로 시작·완료·원래 모드 복귀를 확인한다.

## 완료 조건

- 실제 모드 확인 후 한 번의 요청으로 Homing Start를 전송한다.
- 전환 실패는 제한 시간 내 실패하며 Start나 자동 재시도가 없다.
- 중복 요청으로 기존 작업·복귀 모드가 바뀌지 않는다.
- 기존 Stop/Fault/제어권 종료 계약과 다른 축 상태가 유지된다.
- 관련 자동 검증과 수정본 실축 인수 범위를 구분해 기록하고 API 문서를 정합화한다.

## 제외 범위

- Soft ESC/DT Demo 코드 변경, 일반 모드 변경 API 전체 재설계, TD-046 운전 중 접수 정책.
- Homing method·Referenced 완료 판정 정책 변경, 자동 Enable/Fault Reset.
- 이번 구현 요청에서 운영 서버 재시작·물리 Homing 이동 및 Node-RED 시험.

## 구현 및 자동 검증 결과 (2026-12-07)

- Homing 준비 상태·실제 Mode display 확인·2초 deadline·지연 응답·중복 거부를 구현했다.
- 타 요청으로 교체된 Homing 상태를 이전 응답이 취소하지 않으며, 같은 runtime을 재사용하는
  bus/reconnect 및 axis/restart도 준비 중 요청을 무효화하고 최초 모드를 보존한다.
- 초기 Start=0 전송은 SDO 모드 요청보다 먼저 수행한다. 초기 모드 설정의 기존 짧은
  PDO 교환과 SDO 쓰기 자체는 동기이며, 추가 모드 확인 대기만 비동기다.
- 새 단위 시험 17개와 격리 Mock 서버의 실제 TCP 시험 2개를 추가했다.
  전환 지연·다축·timeout·늦은 확인·중복·취소·교체·Fault 대응과 AS/ST·PP/PV 복귀를 검증했다.
- TCP 시험은 지연 중 상태 조회·새 Feedback·Heartbeat 연결 유지, 중복 실패,
  Stop 후 지연 Start 없음 및 응답 Schema를 검증한다. 실제 EtherCAT NIC는 사용하지 않는다.
- 관련 서버 회귀 149개 통과(28.063초). Homing/Stop/Drive Fault/축 준비/PDO parity,
  권한 해제/Bus 복구/TCP/Restart/파라미터 저장/Schema/실제 TCP Pick & Place를 포함한다.
- 결과와 실행 명령: .codex_output/td051-implementation-20261207/
- Panel GUI bootstrap 시험은 시험 이미지에 Tkinter가 없어 import 단계에서 실행되지 않았다.
  이번 변경은 Panel을 수정하지 않으며 해당 시험을 서버 회귀와 구분한다.
- Node-RED 시험, 패키지 빌드, 운영 서버 재시작, 수정본 실축 Homing은 수행하지 않았다.
  실축 지연은 첫 Start의 PDO 캡처로 확정한 결과가 아니며 자동 재현 결과와 구분한다.

## 수동 인수 절차

1. 수정본으로 운영 서버 프로세스를 새로 시작한다. 기존 프로세스의 API Restart만으로는
   이미 import된 Python 코드가 다시 로드되지 않으므로 변경 코드 적용 여부를 확인한다.
2. 사용자 명령으로 필요한 Fault Reset/Enable을 수행하고 PP 또는 PV 상태를 확인한다.
3. Home을 한 번 요청하여 Mode display=6 확인 후 Start, Homing 완료 및 최초 모드 복귀를 확인한다.
4. Homing 준비/실행 중 재요청은 충돌로 거부되며 최초 작업이 유지되는지 확인한다.
5. 결과를 기록한 후 complete로 전환한다.

## 사용자 수동 인수 및 완료 처리 (2026-12-07)

- 사용자가 서버 재시작 후 수동 테스트 완료를 확인하고 TD-051 완료 처리를 요청했다.
- 기존 자동 회귀 149개 통과와 사용자 인수 확인을 근거로 complete로 전환했다.
  위 구현 시점의 운영 적용/실축 확인 대기 상태는 이번 확인으로 해소됐다.
- 이번 완료 처리에서 별도의 서버 재시작이나 축 명령을 보내지 않았다.
  시험 축·Homing method·반복 횟수·PDO 캡처 등 추가 측정 결과를 확인한 것으로 기록하지 않는다.
- 커밋 대상만 분리한 소스에서도 관련 회귀 128개가 통과했다(28.572초).
  이전 작업 변경을 제외한 상태에서 Homing·Stop·Fault·권한·복구·TCP·Schema 경로를 재검증했다.
  증거: .codex_output/td051-implementation-20261207/staged-regression.log.
- 상세 TD, Remaining Tasks, Work Log 및 구현·테스트 변경을 함께 커밋한다.
