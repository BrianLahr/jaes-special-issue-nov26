"""Queue smoke: is CUDA visible to the training venv?"""
import torch

print("cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "-",
      "torch", torch.__version__)
raise SystemExit(0 if torch.cuda.is_available() else 1)
