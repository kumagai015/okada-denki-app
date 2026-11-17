# infra

VLMReader を Docker で動かすための定義。ホストに Python 環境は要らない。

## 前提

- ホストに NVIDIA ドライバと [nvidia-container-toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
  （`docker run --rm --gpus all ubuntu:24.04 nvidia-smi` が通ること）
- GPU 必須。`lib/vlm.py` の推論は `.to("cuda")` 固定で CPU にフォールバックしない
- x86_64。torch は CUDA 13.0 の wheel を入れるので Apple Silicon では動かない

## ビルド

```bash
docker build --build-arg UID=$(id -u) --build-arg GID=$(id -g) -t ocr-vlm-dev infra/
```

`UID` / `GID` を自分に合わせるのは、マウントしたプロジェクトに root 所有の
`cache/` や `cells_preprocessed/` を作らせないため。

## 起動

`$(pwd)` はリポジトリ直下（このファイルの1つ上）で実行することを想定。

```bash
docker run --rm -it --gpus all -u $(id -u):$(id -g) \
  -v "$(pwd)":/workspace \
  -v ocr-hf-cache:/opt/hf-cache \
  -w /workspace \
  ocr-vlm-dev
```

そのままスクリプトを走らせる場合:

```bash
docker run --rm --gpus all -u $(id -u):$(id -g) \
  -v "$(pwd)":/workspace -v ocr-hf-cache:/opt/hf-cache -w /workspace \
  ocr-vlm-dev python test/test1.py
```

オプションの意味:

| オプション | 理由 |
|---|---|
| `--gpus all` | ホストのドライバをコンテナに渡す。無いと `.to("cuda")` で落ちる |
| `-u $(id -u):$(id -g)` | 生成物をホストの自分の所有にする |
| `-v "$(pwd)":/workspace` | プロジェクトをマウント。マウント先はどこでもよい（`lib/reader.py` の各デフォルトは `ROOT = Path(__file__).parent.parent` 基準なので追随する）。`-w` と揃えることだけ守る |
| `-v ocr-hf-cache:/opt/hf-cache` | モデルの重み(約7GB)を名前付きボリュームに残す。無いとコンテナを作り直すたびに再ダウンロード |

## 設計メモ

- ベースは `ubuntu:24.04`。CUDA ランタイムは torch の wheel（cu130）が同梱するので
  `nvidia/cuda` ベースは使っていない。24.04 なのは、`lib/vlm.py` が ctypes で
  `/lib/x86_64-linux-gnu/libopencc.so.1.1` と `/usr/share/opencc/*.json` を直接開くため
  （`libopencc1.1` / `libopencc-data` を apt で入れて同じパスに揃える）。
- `gcc` と `python3.12-dev` は triton が実行時に JIT ビルドするために要る。
  `fonts-noto-cjk` は `lib/visualize.py` が可視化画像に日本語を描くために要る。
  どちらも pip の依存には現れないので、抜くと実行時に落ちる/豆腐になる。
- プロジェクトはイメージに焼かずマウントする。build context を `infra/` に限っているのも
  そのため（リポジトリ直下の PDF 120MB を context に含めない）。
- Python 環境はコンテナ内の `/opt/venv` だけ。
- `HF_HOME` はホームの下ではなく `/opt/hf-cache`。実行時に `-u` で別の uid を
  渡されてもキャッシュの位置が変わらないようにするため。

## 動かすのに別途必要なもの

リポジトリに入っていないので、各自で用意する。

- 読み取り対象の PDF（`.gitignore` で除外。`lib/reader.py` の `DEFAULT_PDF` と
  `test/test1.py` はリポジトリ直下に置かれている前提）
- `cache/` のセル読み取りキャッシュも除外されているので、初回は必ず
  VLM 実行になる（モデル約7GB のダウンロードを含む）
