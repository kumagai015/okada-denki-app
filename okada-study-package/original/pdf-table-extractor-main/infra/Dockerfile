# VLMReader の開発用イメージ。
# CUDA 本体は torch の wheel が同梱するので、ベースは素の Ubuntu でよい
# (ホストの NVIDIA ドライバを nvidia-container-toolkit 経由で借りる)。
# ホストと同じ 24.04 にしているのは、lib/vlm.py が ctypes で直接叩く
# /lib/x86_64-linux-gnu/libopencc.so.1.1 と /usr/share/opencc/*.json を
# 同じパス・同じバージョンで用意するため。
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 \
        python3.12-venv \
        libopencc1.1 \
        libopencc-data \
        libglib2.0-0 \
        libgomp1 \
        # triton が実行時に CUDA ユーティリティを JIT コンパイルするので
        # コンパイラと Python ヘッダが要る。無いと推論時に
        # "Failed to find C compiler" で落ちる
        gcc \
        python3.12-dev \
        # lib/visualize.py が可視化画像に日本語を描くのに使う。
        # 無いとデフォルトフォントに落ちて文字が豆腐になる
        fonts-noto-cjk \
        ca-certificates \
        git \
        curl \
    && rm -rf /var/lib/apt/lists/*

# venv に入れる。ホストの .venv-vlm はマウントしたプロジェクト内に
# 見えてしまうので、コンテナ側の環境は別の場所(/opt/venv)に置いて衝突を避ける
ENV VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH
RUN python3.12 -m venv "$VIRTUAL_ENV" && pip install --no-cache-dir --upgrade pip

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cu130 \
        --extra-index-url https://pypi.org/simple \
        -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

# ホストと同じ uid/gid の一般ユーザで動かす。マウントしたプロジェクトに
# root 所有のファイル(cache/ や cells_preprocessed/)を作らせないため。
# 既定は 1000(多くの環境の最初のユーザ)。合わない場合は
#   docker build --build-arg UID=$(id -u) --build-arg GID=$(id -g) -t ocr-vlm-dev infra/
ARG UID=1000
ARG GID=1000
ARG USERNAME=dev
RUN groupadd -g "$GID" "$USERNAME" \
    && useradd -m -u "$UID" -g "$GID" -s /bin/bash "$USERNAME"

# マウント先。lib/reader.py が自分の位置から ROOT を辿るので任意のパスでよい。
# HF_HOME をホームの下に置かないのは、実行時に -u で別の uid を渡されても
# モデルキャッシュが書ける場所を固定しておくため
ARG PROJECT_DIR=/workspace
ENV PROJECT_DIR=${PROJECT_DIR} \
    PYTHONPATH=${PROJECT_DIR} \
    HF_HOME=/opt/hf-cache
RUN mkdir -p "$PROJECT_DIR" "$HF_HOME" && chown -R "$UID:$GID" "$PROJECT_DIR" "$HF_HOME"

USER $USERNAME
WORKDIR ${PROJECT_DIR}

CMD ["bash"]
