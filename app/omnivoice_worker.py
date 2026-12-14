"""Private JSON-lines worker; executed by the isolated OmniVoice Python environment."""

from __future__ import annotations

import base64
from contextlib import redirect_stdout
import json
import os
import sys
import traceback
from pathlib import Path

import numpy as np
import soundfile as sf


def respond(payload: dict[str, object]) -> dict[str, object]:
    operation = payload.get("operation")
    model_dir = Path(os.environ["PST_OMNIVOICE_MODEL_DIR"]).resolve()
    if operation == "load":
        with redirect_stdout(sys.stderr):
            from omnivoice import OmniVoice
            import torch

            model = OmniVoice.from_pretrained(str(model_dir), device_map="cuda:0", dtype=torch.float16, local_files_only=True)
            adapter_path = payload.get("adapter_path")
            if adapter_path:
                from app.omnivoice_model import inspect_lora_adapter
                from omnivoice.utils.lora import load_lora_adapter

                adapter_root = Path(os.environ["PST_OMNIVOICE_ADAPTERS_DIR"]).resolve()
                requested_adapter = Path(str(adapter_path)).absolute()
                if requested_adapter.parent != adapter_root or requested_adapter != requested_adapter.resolve():
                    raise RuntimeError("Ścieżka adaptera OmniVoice nie wskazuje na zarządzany katalog.")
                adapter_status = inspect_lora_adapter(requested_adapter, adapter_root)
                if adapter_status.get("state") != "ready":
                    raise RuntimeError(str(adapter_status.get("error") or "Adapter OmniVoice jest nieprawidłowy."))
                model = load_lora_adapter(model, str(requested_adapter))
        return {"ok": True, "device": "cuda:0", "sample_rate": 24000, "model": model}
    raise RuntimeError("Worker musi być sterowany przez pętlę main().")


def main() -> int:
    model = None
    for raw_line in sys.stdin:
        try:
            request = json.loads(raw_line)
            operation = request.get("operation")
            if operation == "load":
                result = respond(request)
                model = result.pop("model")
                response = result
            elif operation == "unload":
                model = None
                response = {"ok": True}
            elif operation == "count_tokens":
                if model is None:
                    raise RuntimeError("OmniVoice nie jest załadowany.")
                token_ids = model.text_tokenizer(str(request.get("text", "")), add_special_tokens=False).input_ids
                response = {"ok": True, "tokens": len(token_ids)}
            elif operation == "shutdown":
                print(json.dumps({"ok": True}), flush=True)
                return 0
            elif operation == "generate":
                if model is None:
                    raise RuntimeError("OmniVoice nie jest załadowany.")
                with redirect_stdout(sys.stderr):
                    result = model.generate(
                        text=str(request["text"]),
                        language=str(request.get("language", "pl")),
                        ref_audio=request.get("reference_audio"),
                        ref_text=request.get("reference_text"),
                        instruct=request.get("instruction"),
                        num_step=int(request.get("num_step", 32)),
                        speed=float(request.get("speed", 1.0)),
                    )
                if not result or np.asarray(result[0]).size == 0:
                    raise RuntimeError("OmniVoice zwrócił pustą falę audio.")
                samples = np.asarray(result[0], dtype=np.float32).reshape(-1)
                import io

                buffer = io.BytesIO()
                sf.write(buffer, samples, 24000, format="WAV", subtype="PCM_16")
                response = {"ok": True, "sample_rate": 24000, "audio_wav": base64.b64encode(buffer.getvalue()).decode("ascii")}
            else:
                raise ValueError("Nieznana operacja workera OmniVoice.")
        except Exception as error:
            response = {"ok": False, "error": str(error), "traceback": traceback.format_exc(limit=4)}
        print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
