# 学習補足: セル画像をモデル入力へ変換し、生成トークンから入力分を除いて文字列化する。Linux OpenCCとCUDAを前提とする。 Webアプリ本体とは別系統。docs/13-supplement.md参照。
"""VLM(Qwen2.5-VL)によるセル画像の読み取り。

モデルのロード・推論(load_model/predict)と、簡体字の日本語字体への正規化
(SimplifiedToJapanese)を提供する。
これらを呼んで実際にセルを読ませるのは lib.reader.ensure_page_cells()。
torch/transformersを引き込むので、infra/ のコンテナ(/opt/venv)でのみimportできる。
"""

import ctypes

from PIL import Image
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from qwen_vl_utils import process_vision_info

PROMPT = "これは表の1セルを切り出した画像です。写っている文字・記号を一切変更・省略せず正確に出力せよ。" \
    "説明や前置きは書くな。○△⊙などの図形記号があれば必ず含めて出力せよ(例: ⊙圧着端子用)。" \
    "中央に短い横棒(罫線ではない)だけがある場合は半角ハイフン - を出力せよ。" \
    "文字同士の間に何文字分もの大きな空白がある場合は、その空白を無視して" \
    "1つの単語としてつなげて出力せよ(例: 「形」と「名」が大きく離れていても「形名」と出力する)。" \
    "通常の単語区切り程度の空白はそのまま空白として保持せよ。"


def _is_jp(ch: str) -> bool:
    # cp932(JIS X 0208)にあるかで「日本語の字か」を判定する。変換結果は使わない
    try:
        ch.encode("cp932")
        return True
    except UnicodeEncodeError:
        return False


class SimplifiedToJapanese:

    def __init__(self):
        self._lib = ctypes.CDLL("/lib/x86_64-linux-gnu/libopencc.so.1.1")
        self._lib.opencc_open.restype = ctypes.c_void_p
        self._lib.opencc_open.argtypes = [ctypes.c_char_p]
        self._lib.opencc_convert_utf8.restype = ctypes.c_void_p
        self._lib.opencc_convert_utf8.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        self._lib.opencc_convert_utf8_free.argtypes = [ctypes.c_void_p]
        self._lib.opencc_close.argtypes = [ctypes.c_void_p]
        self._s2t = self._lib.opencc_open(b"/usr/share/opencc/s2t.json")
        self._t2jp = self._lib.opencc_open(b"/usr/share/opencc/t2jp.json")

    def _convert(self, od, text: str) -> str:
        b = text.encode("utf-8")
        ptr = self._lib.opencc_convert_utf8(od, b, len(b))
        result = ctypes.cast(ptr, ctypes.c_char_p).value.decode("utf-8")
        self._lib.opencc_convert_utf8_free(ptr)
        return result

    # 学習補足: インスタンスを関数のように呼べる特殊メソッド。ここでは文字ごとの字体変換を担う。
    def __call__(self, text: str) -> str:
        # 日本語に存在しない字だけを1文字ずつ変換して誤発動を防ぐ
        return "".join(
            c if _is_jp(c) else self._convert(self._t2jp, self._convert(self._s2t, c))
            for c in text
        )


# 学習補足: モデルとprocessorを読み込んで返す。モデル取得やGPU負荷のある処理なので検証では実行していない。
def load_model():
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        "Qwen/Qwen2.5-VL-3B-Instruct", torch_dtype="auto", device_map="auto"
    )
    processor = AutoProcessor.from_pretrained("Qwen/Qwen2.5-VL-3B-Instruct")
    return model, processor


# 学習補足: プロンプトと画像をテンソルへ変えCUDAへ送り、生成結果から入力トークンを除いてdecodeする。
def predict(model, processor, image: Image.Image) -> str:
    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": PROMPT},
        ],
    }]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    image_inputs, video_inputs = process_vision_info(messages)
    inputs = processor(
        text=[text], images=image_inputs, videos=video_inputs,
        padding=True, return_tensors="pt",
    ).to("cuda")
    generated_ids = model.generate(**inputs, max_new_tokens=128)
    trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated_ids)]
    return processor.batch_decode(
        trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )[0]
