FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONPATH=/workspace
ENV PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    iproute2 \
    libpcap-dev \
    python-is-python3 \
    python3 \
    python3-dev \
    python3-pip \
    util-linux \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/motion-server-requirements.txt
RUN python3 -m pip install --no-cache-dir --break-system-packages -r /tmp/motion-server-requirements.txt

COPY packaging/pysoem/ /tmp/motion-pysoem/
RUN python3 -m pip install --no-cache-dir --target /tmp/wheel-builder \
        Cython==3.2.4 wheel==0.46.3 setuptools==83.0.0 \
    && PYTHONPATH=/tmp/wheel-builder python3 /tmp/motion-pysoem/build_wheel.py --output /tmp/wheels \
    && python3 -m pip install --no-cache-dir --break-system-packages --no-index /tmp/wheels/*.whl \
    && python3 /tmp/motion-pysoem/build_wheel.py --verify \
    && rm -rf /tmp/wheel-builder /tmp/wheels /tmp/motion-pysoem

WORKDIR /workspace

CMD ["python3", "-B", "-m", "motion_server", "enp1s0", "--backend", "pysoem", "--bus", "cmmt_as"]
