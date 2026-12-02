# TD-048 CPX PDO 끝 패딩 검증의 Rx/Tx 비대칭 해소

## 현재 상태

- 등록일: 2026-12-01
- 상태: `complete`
- 완료일: 2026-12-02
- 진행: 구현·회귀 검증 및 DT Demo 운영 기동/입력 읽기 확인 완료. 패딩 유무 두 station의 실제 입력 해석을 확인했다.
- 우선순위: 높음
- 작업 저장소: DT-Demo `/home/festo/Documents/motion-server`
- 관련: RF-001, DEC-020, DEC-035. 선택형 Diagnostic은 RF-012/TD-043 범위다.

## 문제와 근거

- 기존 CPX validator는 정확한 module mapping 또는 선택된 fixed mapping을 허용한다.
  RxPDO만 module mapping 뒤의 `0x71010008` 1바이트를 선택적으로 허용한다.
- DT Demo 구성에서 보고된 CPX(slave 3)의 DI 8개 TxPDO는 `0x6010:01~08` 각 1비트 뒤에
  `0x61010008` 8비트 패딩을 포함한다. 실제 전송 크기는 2바이트지만 기존 검증은
  ESI module layout 1바이트와 다르다는 이유로 기동을 거부한다.
- 오류의 Fixed layout 16바이트는 별도 고정 블록 형식이며, 모듈형 데이터가 반드시
  16바이트여야 한다는 뜻이 아니다.
- 제조사 `Reference/CPX-AP-I-EC-M12.pdf` (2025-05d), 18~19쪽 표 16은 PDO
  mapping entry의 OD index/subindex/bit length 및 0x1C12/0x1C13 assignment를 정의한다.
  해당 매뉴얼에서 `0x6101:00`을 padding으로 명명하거나 항상 짝수 바이트로
  정렬하도록 강제하는 문구는 확인하지 못했다.
- 이번 끝 패딩의 의미는 기존 RxPDO 실장치 처리 이력과 사용자가 보고한 DT Demo
  TxPDO mapping에 근거한다. 일반 EtherCAT 규칙 또는 모든 CPX firmware의 필수 규칙으로
  확대하지 않는다.

## 확정한 처리 계약

- module mapping의 객체 주소, 순서, bit 길이와 ESI 내부 padding은 정확히 검증한다.
- module mapping 끝에는 방향별로 다음 항목 하나를 선택적으로 허용한다.
  - RxPDO/output: `0x71010008` (기존 동작).
  - TxPDO/input: `0x61010008` (이번 수정).
- 패딩이 없는 mapping도 그대로 허용한다. 임의의 크기 올림이나 짝수 길이 강제는 없다.
- known tail은 마지막 위치에 한 번만 허용한다. 잘못된 주소/subindex/길이,
  중간 삽입, 중복, 다른 추가 OD 및 진단 PDO를 패딩으로 무시하지 않는다.
- fixed mapping의 기존 정확한 일치 계약은 유지한다. fixed mapping에 tail을 덧붙여
  허용하는 범위로 확장하지 않는다.
- 양방향 검증 성공 후 실제 mapping 크기로 버퍼를 확정한다. 패딩은 wire payload에
  보존하며 RxPDO는 0으로 채우고 TxPDO는 모듈 입력값으로 해석하지 않는다.
- 새 API/configuration/capability 없이 기존 CPX validation 내부에서 처리한다.
  기존 codec 및 Master/Slave/Virtual Device 책임 경계는 유지한다.

## 구현 순서

1. TD 등록 및 RF-001의 검증 계약과 연결한다.
2. 실제 오류 mapping의 회귀 시험을 추가하여 기존 코드의 실패를 재현한다.
3. TxPDO optional tail 정의를 기존 validator에 연결한다.
4. padded/unpadded, 잘못된 mapping 거부와 buffer/codec 경계를 검증한다.
5. 자동 시험 결과와 Soft ESC 수동 확인 여부를 구분해 기록한다.

## 완료 조건

- DI 8개 + TxPDO 끝 8비트 padding이 2바이트로 검증되고 DI는 정확히 8개만 전달된다.
- Rx/Tx 각각 패딩 유무 조합을 허용하며 RxPDO 끝 바이트는 0으로 전송된다.
- 잘못된 tail과 module mapping, 진단 추가, fixed mapping 뒤 tail은 거부된다.
- ESI 내부 padding, IO-Link 및 기존 Virtual CPX fixed block 회귀가 통과한다.
- DT Demo Soft ESC에서 기존 mapping mismatch 해소 및 입력 확인 결과를 기록한다.

## 제외 범위

- Soft ESC/FMU 코드 및 실제 장치 PDO mapping 변경.
- 추가 Diagnostic 수집, DI/AI validity, 임의 PDO/길이 허용.
- Node-RED 시험, 배포 패키지 생성, 운영 서버 restart 또는 장치 조작.


## 2026-12-01 구현 및 검증 결과

- production 변경은 CPX PDO configuration의 TxPDO tail 상수와 기존 validator 연결 두 줄이다.
  Master, codec, Mock/Virtual Device와 사용자 설정은 수정하지 않았다.
- 독립 DI8/DO8 mapping fixture로 수정 전 동일한 slave 3 TxPDO mismatch를 재현했다.
  TxPDO tail을 포함한 두 조합만 실패했으며 수정 후 모두 통과했다.
- 신규 테스트 4개에서 Rx/Tx tail 유무 4개 조합, 22개 잘못된 mapping 사례,
  fixed mapping 뒤 tail 거부와 실제 profile prepare/buffer/codec 경계를 검증했다.
- DI 입력 0x5A에 tail 0x00/0xFF를 붙여도 DI는 동일한 8개이며 raw payload는 유지된다.
  DO 채널 0/7 출력은 0x81, tail은 0x00으로 encode된다.
- 기존 ESI 내부 패딩, IO-Link Variant 32, Virtual CPX fixed block 및
  Mock/PySOEM PDO transport parity를 포함한 3개 모듈 총 **39개 테스트 통과**.
- 실행: 별도 일회성 Docker 컨테이너, motion-server:dev 이미지,
  --network none --cap-drop ALL 및 저장소 read-only mount.
- 실행 명령:
  python3 -B -m unittest tests.test_cpx_process_image tests.test_virtual_cpx_ap tests.test_pdo_transport_parity
- 구현 당시 Soft ESC 운영 기동/입력 확인은 수행하지 않아 in_progress로 남겼다.
  이후 운영 적용·입력 읽기 확인과 완료 판단은 아래 2026-12-02 기록으로 갱신한다.
  서버 재시작·장치 조작·패키지 빌드·Node-RED 시험은 하지 않았다.


## 2026-12-02 재평가 및 완료 근거

- 실행 중인 운영 컨테이너는 2026-12-01 20:56:10 KST에 시작됐다.
  소스 bind mount의 수정 시각(TD-048 18:15:51 KST, TD-049 20:49:28 KST)보다 이후다.
  초기화 로그에서 io0/io1 process image 검증과 서버 정상 기동을 확인했다.
- 2026-12-02 읽기 전용 API 확인 결과: initialized=true, runtime_state=normal,
  initialization_failure=null, Diagnostic normal.

| 대상 | 실제 Input/Output 크기 | Input raw | API DI | Output raw |
|---|---|---|---|---|
| io0 / slave 3 | 2 / 2 bytes | 0a00 | 8개, channel 1/3만 true | 0000 |
| io1 / slave 7 | 1 / 1 bytes | 0a | 8개, channel 1/3만 true | 00 |

- 패딩이 있는 io0와 없는 io1을 같은 운영 버스에서 처리한다.
  io0의 마지막 바이트를 별도 DI로 노출하지 않고 모듈 입력 offset=0, 크기=1 byte를 유지한다.
  io1(Soft ESC 경로)의 입력도 정상 반환한다. 초기 보고의 padded slave 3과
  현재 unpadded slave 7을 동일 장치로 기록하지 않는다.
- CPX·Virtual CPX·PDO parity·Homing·Stop·Drive Fault·준비 전이 7개 모듈
  총 72개 테스트와 별도 Mock/TCP Pick & Place 통합 1개를 재실행하여 모두 통과했다.
  두 TD의 개별 시험 수를 단순 합산하지 않고 공통 parity 중복을 제외한 결과다.
- 운영 기동/mapping mismatch 해소와 실제 입력 읽기, 격리 테스트의 입력 패턴/패딩
  변화 검증이 완료 조건을 충족하므로 complete로 종료한다.
- 이번 재평가는 기존 로그와 읽기 전용 상태 조회를 사용했다. 운영 재시작, DI 신호 전환,
  DO 출력 쓰기, 축 명령, 패키지 빌드 및 Node-RED 시험은 수행하지 않았다.
