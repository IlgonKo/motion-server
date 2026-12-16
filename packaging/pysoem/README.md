# Motion Server용 PySOEM

운전 중 SDO는 일반 PDO 수신 과정에서 SOEM이 보관한 프레임을 사용한다. 이 경로에는
저장소에서 빌드한 `1.1.13+motion.1`이 필요하다. 기존 일반 PySOEM으로 실행하려 하면
실장비 초기화 단계에서 설치 방법을 안내한다. 내장 Mock은 PySOEM이 없어도 된다.

## 빌드

Windows의 `scripts/windows/build_exe.ps1`과 Linux의
`docker/motion_server/Dockerfile`이 각각 대상 플랫폼에서 wheel을 빌드하고 확인한다.
기존 Docker 이미지로 실행 중이면 이미지 리빌드가 필요하다. 실행 중인 서버의
`system/server/restart`만으로는 설치된 확장 모듈이 바뀌지 않는다.

Windows 소스 실행용 별도 Python 환경에서 다음과 같이 설치할 수 있다.
Visual Studio의 x64 개발자 셸에서는 `--zig`를 생략할 수 있다.

```powershell
python -m pip install -r requirements-build.txt
python packaging/pysoem/build_wheel.py --install --zig
python packaging/pysoem/build_wheel.py --verify
```

`--output <directory>`는 배포용 wheel을 남긴다. 원본을 미리 받은 경우
`--source <pysoem-1.1.13.tar.gz>`를 지정할 수 있다. 원본은 PyPI sdist의 SHA-256을
검사한 후 임시 경로에서만 수정한다. 버전과 번들 SOEM 리비전은
[빌드 스크립트](build_wheel.py)가 기록한다. 패치를 변경하면 로컬 버전도 올린다.

- [master.pxi](master.pxi)는 기존 Master에 송신, 캐시 확인, 폐기, 메일박스 크기 조회를 추가한다.
- [motion_mailbox.h](motion_mailbox.h)는 SOEM 포트의 프레임 번호 한 개를 사용한다.
  송신은 프레임 한 건만 보내며 확인은 캐시만 읽는다. PDO 수신이 계속 실행되어야 한다.
- [frame_guard.c](frame_guard.c)는 Windows와 Linux에서 반환된 물리 주소 프레임의
  명령과 주소, 길이를 검사해 번호가 재사용된 PDO 버퍼로 들어가는 것을 방지한다.
- [CoE 처리](../../ethercat/coe_sdo.py)와 [전송 관리](../../ethercat/pysoem_mailbox.py)는
  Python에서 처리한다. 기동 시 사용하는 기존 동기 SDO 인터페이스는 유지한다.

## 격리된 Linux 기능 시험

저장소 루트에서 아래 명령으로 별도 이미지와 일회용 가상 이더넷 쌍을 사용한다.
이 시험은 호스트 NIC, 운영 컨테이너, Soft ESC에 접속하지 않는다. 시험용 장치가
단일·분할 응답과 프레임 유실을 재현한다. 실제 장치 호환성과 주기 성능은
[TD-058](../../docs/tasks/td/TD-058-nonblocking-ethercat-sdo.md)의 별도 시험으로 평가한다.

```bash
docker build -f docker/motion_server/Dockerfile -t motion-server:td058-lab .
docker run --rm --network none --cap-drop ALL --cap-add NET_ADMIN --cap-add NET_RAW \
  --cap-add DAC_OVERRIDE -v "$PWD:/workspace:ro" motion-server:td058-lab bash -ec '
    ip link add t58master type veth peer name t58peer
    ip link set t58master up
    ip link set t58peer up
    timeout 18s python3 -u -m tests.td058_linux_mailbox'
```
