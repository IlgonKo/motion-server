# Motion Server scripts

DT Demo와 같은 실행 환경 구분과 `start / stop / rebuild / common` 명칭을 사용한다.
Python 검증·매뉴얼·패키징 도구는 기존 위치를 유지한다.

```text
scripts/
├─ docker/
│  ├─ linux/
│  │  ├─ start.sh / stop.sh / rebuild.sh / common.sh
│  │  ├─ axis_panel.sh
│  │  ├─ list_ethercat_nics.sh
│  │  └─ service.sh
│  └─ windows/
│     └─ start.ps1 / stop.ps1 / rebuild.ps1 / common.ps1
├─ linux/
│  └─ isolate_cpu.sh
└─ windows/
   ├─ start.ps1 / common.ps1
   ├─ axis_panel.ps1 / io_panel.ps1 / gamepad.ps1
   └─ build_exe.ps1 / register_service.ps1 / list_ethercat_nics.ps1 / ...
```

## Linux Docker

`.env`와 장치 설정을 준비하고 Docker, Compose plugin 및 host `python3`를 설치한다.

```bash
bash scripts/docker/linux/start.sh
bash scripts/docker/linux/stop.sh
bash scripts/docker/linux/rebuild.sh
docker logs -f motion-server
```

- `start.sh`: 기존 이미지로 Motion Server container를 재생성한다. `--build`를 주면 먼저 빌드한다.
- `rebuild.sh`: `start.sh --build`를 실행한다. 이미지 빌드에 실패하면 기존 container를 중지하지 않는다.
- `stop.sh`: Motion Server service의 container만 중지·제거한다.
- 소스는 `/workspace`에 연결되므로 Python 변경은 `start.sh`로 반영된다.
  Dockerfile/dependency 변경이나 첫 설치에는 `rebuild.sh`를 사용한다.
- `common.sh`: 루트와 장치 설정을 공통 parser로 읽어 `.runtime/compose.env`를 생성한다.
- Axis Panel: `bash scripts/docker/linux/axis_panel.sh [--build]`.
- NIC 조회: `bash scripts/docker/linux/list_ethercat_nics.sh`.
- 선택형 systemd 관리: `sudo bash scripts/docker/linux/service.sh install`.
  기존 방식대로 등록 시 빌드·시작하며 수동 Docker 실행과 중복 사용하지 않는다.
- 이전 service unit은 과거 스크립트 경로를 포함할 수 있으므로 전환 시 중지한 뒤 새
  `service.sh install`로 재등록한다. Git 갱신은 OS service unit을 자동 변경하지 않는다.

## Windows Docker (Mock)

Docker의 Linux container 환경, Docker Compose 및 host Python을 사용한다.
`.env`의 `MOTION_SERVER_BACKEND=mock`과 BUS/장치 설정이 필요하다.
CMMT Mock은 `device/cmmt/.env`의 Non-PDO 초기값 구성도 필요하다.

```powershell
.\scripts\docker\windows\start.ps1
.\scripts\docker\windows\rebuild.ps1
.\scripts\docker\windows\stop.ps1
```

Python 경로가 필요한 경우 각 명령에 `-Python 'C:\path\to\python.exe'`를 지정한다.
`start.ps1 -Build`와 `rebuild.ps1`은 같은 동작이다.
루트·장치 설정은 `.runtime/compose.windows.env`로 합성하고 기본 Compose에
`docker/motion_server/compose.windows.yaml`을 합친다. source와 catalog는 같은 checkout을 사용한다.

Windows Docker에서는 TCP 포트를 게시하고 privileged/host networking/CPU 고정은 사용하지 않는다.
`pysoem` 설정으로 시작하면 명확한 오류로 중단한다. 실제 EtherCAT 연결은 Windows native
또는 Linux Docker에서 수행한다. 로컬 서버와 포트가 겹치면 `MOTION_SERVER_PORT`를 변경한다.

## Windows 직접 실행

```powershell
.\scripts\windows\start.ps1
.\scripts\windows\axis_panel.ps1
.\scripts\windows\io_panel.ps1
```

직접 실행은 기존처럼 콘솔에서 종료한다. 서비스 등록과 패키징은 기존 도구를 사용한다.

## 경로 변경

| 이전 | 현재 |
| --- | --- |
| `scripts/host/start.sh` / `stop.sh` / `service.sh` | `scripts/docker/linux/`의 같은 이름 |
| `scripts/host/panel.sh` | `scripts/docker/linux/axis_panel.sh` |
| `scripts/host/adapters.sh` | `scripts/docker/linux/list_ethercat_nics.sh` |
| `scripts/host/isolate_cpu.sh` | `scripts/linux/isolate_cpu.sh` |
| `scripts/env.sh` | `scripts/docker/linux/common.sh` |
| `scripts/windows/motion_server.ps1` | `scripts/windows/start.ps1` |
| `scripts/windows/env.ps1` | `scripts/windows/common.ps1` |

이전 경로 alias는 두지 않는다. 새 `rebuild` 파일은 명시적인 재빌드 실행 진입점이다.
