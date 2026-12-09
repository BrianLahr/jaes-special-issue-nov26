"""Causal binaural MIMO Conv-TasNet for look-direction target extraction (diagnostic-008).

Inspired by Han, Luo and Mesgarani (Interspeech 2021, MIMO TasNet), restricted to a
strictly causal, low-latency configuration on the pipeline clock (44.1 kHz):

* two linear encoders (L, R): Conv1d(1, N, kernel L=64, stride S=32) + ReLU;
* optional spatial features (NET-SPATIAL): cos IPD, sin IPD and ILD of a past-only STFT
  (sqrt-free Hann window of W=1024 samples ending on the same sample as the encoder frame,
  hop S); NET-RAW omits them and everything else is identical;
* optional physical noise reference (diagnostic-010, NET-REF): the GSC blocking-matrix
  signal u = h_R0 * x_L - h_L0 * x_R built with the measured look-direction HRIR pair
  (h_L0, h_R0). A source at the look direction cancels exactly in u; u is a causal FIR
  (no added latency) and feeds a third linear encoder whose output joins the features;
* per-frame LayerNorm over channels (causal), 1x1 bottleneck, causal TCN (left padding
  only, no BatchNorm, no lookahead), sigmoid masks on E_L and E_R, two linear decoders;
* single output: the binaural image (L, R) of the target in the look direction.
  No PIT: the identity is the look direction by construction.

Frame t covers input samples [tS - (L - S), tS + S). Output sample m of the decoder uses
frames up to floor(m / S) + 1, i.e. at most L - 1 = 63 future samples. ``deliver`` shifts
the decoder output by DELIVERY = (L - S) + S + S = 96 samples (WOLA shift + block
collection + one compute hop), the same schedule and the same 2.18 ms as MASK 64/32, so
the delivered stream depends only on input samples <= n (tested by perturbation).
"""
from __future__ import annotations

import math

import torch
import torch.utils.checkpoint
from torch import nn

FS = 44100
WIN = 64          # encoder window L (1.45 ms)
STRIDE = 32       # encoder hop S (0.73 ms)
DELIVERY = (WIN - STRIDE) + STRIDE + STRIDE   # 96 samples = 2.18 ms


def delivery_samples(win: int, stride: int) -> int:
    """WOLA shift + block collection + one compute hop: 96 for 64/32, 24 for 16/8."""
    return (win - stride) + stride + stride

SPATIAL_WIN = 1024  # 23.2 ms past-only STFT for IPD/ILD


class ChannelNorm(nn.Module):
    """LayerNorm over channels of each frame: uses no other frame (causal)."""

    def __init__(self, channels: int):
        super().__init__()
        self.norm = nn.LayerNorm(channels)

    def forward(self, x):  # (B, C, T)
        return self.norm(x.transpose(1, 2)).transpose(1, 2)


class CausalBlock(nn.Module):
    def __init__(self, bottleneck: int, hidden: int, kernel: int, dilation: int):
        super().__init__()
        self.pad = (kernel - 1) * dilation
        self.inp = nn.Conv1d(bottleneck, hidden, 1)
        self.act1, self.norm1 = nn.PReLU(), ChannelNorm(hidden)
        self.depth = nn.Conv1d(hidden, hidden, kernel, dilation=dilation, groups=hidden)
        self.act2, self.norm2 = nn.PReLU(), ChannelNorm(hidden)
        self.res = nn.Conv1d(hidden, bottleneck, 1)
        self.skip = nn.Conv1d(hidden, bottleneck, 1)

    def forward(self, x):
        y = self.norm1(self.act1(self.inp(x)))
        y = nn.functional.pad(y, (self.pad, 0))  # left padding only
        y = self.norm2(self.act2(self.depth(y)))
        return x + self.res(y), self.skip(y)


def blocking_reference(x: torch.Tensor, hrir: torch.Tensor) -> torch.Tensor:
    """u = h_R0 * x_L - h_L0 * x_R (causal FIR, same length as x), computed in float32+.

    x: (B, 2, N); hrir: (2, K) = (h_L0, h_R0), or (M, 2, K) for M look directions (one null
    each). Output (B, M, N) with M = 1 for a single pair; u[n] uses x[<= n] only.
    """
    with torch.autocast(x.device.type, enabled=False):
        dtype = torch.promote_types(x.dtype, torch.float32)
        x, h = x.to(dtype), hrir.to(dtype)
        if h.ndim == 2:
            h = h.unsqueeze(0)
        m, k = h.shape[0], h.shape[-1]
        padded = nn.functional.pad(x, (k - 1, 0))
        kernel = h.flip(-1)                                   # convolution, not correlation
        left = nn.functional.conv1d(padded[:, :1], kernel[:, 1].reshape(m, 1, k))   # h_R * x_L
        right = nn.functional.conv1d(padded[:, 1:], kernel[:, 0].reshape(m, 1, k))  # h_L * x_R
        return left - right


def spatial_features(x: torch.Tensor, window: torch.Tensor, frames: int) -> torch.Tensor:
    """cos IPD, sin IPD, ILD per bin; frame t ends on input sample tS + S - 1."""
    with torch.autocast(x.device.type, enabled=False):  # FFT and logs in float32
        return _spatial_features(x.float(), window.float(), frames)


def _spatial_features(x, window, frames):
    w = window.numel()
    padded = nn.functional.pad(x, (w - STRIDE, 0))           # (B, 2, N + W - S)
    seg = padded.unfold(-1, w, STRIDE)[:, :, :frames]         # (B, 2, T, W)
    spec = torch.fft.rfft(seg * window, dim=-1)               # (B, 2, T, F)
    cross = spec[:, 0] * spec[:, 1].conj()
    phase = cross / (cross.abs() + 1e-8)
    power = spec.abs().square() + 1e-8
    ild = 10 * torch.log10(power[:, 0] / power[:, 1]) / 20    # ~unit scale
    feats = torch.cat((phase.real, phase.imag, ild.clamp(-3, 3)), dim=-1)  # (B, T, 3F)
    return feats.transpose(1, 2)


class MIMOTasNet(nn.Module):
    def __init__(self, spatial: bool, n_basis: int = 256, bottleneck: int = 128, hidden: int = 256,
                 kernel: int = 3, blocks: int = 9, repeats: int = 3, reference: torch.Tensor | None = None,
                 win: int = WIN, stride: int = STRIDE):
        super().__init__()
        if win % stride or win < stride:
            raise ValueError("win must be a positive multiple of stride")
        if spatial and (win, stride) != (WIN, STRIDE):
            raise ValueError("the spatial-feature variant is defined for the 64/32 encoder only")
        # diagnostic-013: encoder window/hop are per-model (64/32 = 2.18 ms delivery; 16/8 = 0.54 ms)
        self.win, self.stride = int(win), int(stride)
        self.delivery = delivery_samples(self.win, self.stride)
        self.spatial = spatial
        self.use_reference = reference is not None
        if self.use_reference:
            if not ((reference.ndim == 2 and reference.shape[0] == 2)
                    or (reference.ndim == 3 and reference.shape[1] == 2)):
                raise ValueError("reference must be a (2, K) HRIR pair or (M, 2, K) pairs")
            self.register_buffer("reference", reference.detach().clone().float())  # saved in state_dict
            n_ref = 1 if reference.ndim == 2 else reference.shape[0]
            self.ref_encoder = nn.Conv1d(n_ref, n_basis, self.win, stride=self.stride, bias=False)
        self.encoders = nn.ModuleList(nn.Conv1d(1, n_basis, self.win, stride=self.stride, bias=False)
                                      for _ in range(2))
        self.decoders = nn.ModuleList(nn.ConvTranspose1d(n_basis, 1, self.win, stride=self.stride, bias=False)
                                      for _ in range(2))
        features = (3 if self.use_reference else 2) * n_basis + (3 * (SPATIAL_WIN // 2 + 1) if spatial else 0)
        self.register_buffer("window", torch.hann_window(SPATIAL_WIN, periodic=True), persistent=False)
        self.norm = ChannelNorm(features)
        self.bottleneck = nn.Conv1d(features, bottleneck, 1)
        self.tcn = nn.ModuleList(CausalBlock(bottleneck, hidden, kernel, 2 ** b)
                                 for _ in range(repeats) for b in range(blocks))
        self.mask = nn.Sequential(nn.PReLU(), nn.Conv1d(bottleneck, 2 * n_basis, 1))
        self.n_basis = n_basis
        # Activation checkpointing of the TCN blocks (memory only: identical forward/backward math)
        self.grad_checkpoint = False
        self.receptive_frames = 1 + (kernel - 1) * (2 ** blocks - 1) * repeats

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """x: (B, 2, N) mixture, N a multiple of STRIDE. Returns the decoder output z
        (B, 2, N) aligned with the input clock (contains up to WIN-1 samples of lookahead;
        use ``deliver`` for the causal delivered stream)."""
        n, win, stride = x.shape[-1], self.win, self.stride
        if n % stride:
            raise ValueError("input length must be a multiple of the encoder stride")
        frames = n // stride
        padded = nn.functional.pad(x, (win - stride, 0))
        enc = [torch.relu(e(padded[:, i:i + 1]))[..., :frames] for i, e in enumerate(self.encoders)]
        feats = list(enc)
        if self.use_reference:
            u = nn.functional.pad(blocking_reference(x, self.reference), (win - stride, 0)).to(padded.dtype)
            feats.append(torch.relu(self.ref_encoder(u))[..., :frames])
        if self.spatial:
            feats.append(spatial_features(x, self.window, frames))
        y = self.bottleneck(self.norm(torch.cat(feats, dim=1)))
        skip = 0
        ckpt = self.grad_checkpoint and self.training and torch.is_grad_enabled()
        for block in self.tcn:
            if ckpt:
                y, s = torch.utils.checkpoint.checkpoint(block, y, use_reentrant=False)
            else:
                y, s = block(y)
            skip = skip + s
        masks = torch.sigmoid(self.mask(skip)).chunk(2, dim=1)
        out = [d(m * e)[..., win - stride:win - stride + n] for d, m, e in zip(self.decoders, masks, enc)]
        return torch.cat(out, dim=1)

    def deliver(self, x: torch.Tensor) -> torch.Tensor:
        """Delivered stream on the direct clock: z delayed by DELIVERY samples."""
        z = self.forward(x)
        return nn.functional.pad(z, (self.delivery, 0))[..., :x.shape[-1]]


def snr_loss(estimate: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Negative SNR (scale and shift sensitive), averaged over ears and batch, float32."""
    estimate, target = estimate.float(), target.float()
    num = target.square().sum(-1)
    den = (estimate - target).square().sum(-1)
    return -(10 * torch.log10((num + 1e-8) / (den + 1e-8))).mean()


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


def receptive_seconds(model: MIMOTasNet) -> float:
    return model.receptive_frames * model.stride / FS


# Model sizes. FULL = diagnostic-008; SMALL = diagnostic-010 (frozen in its pre-registration).
FULL = dict(n_basis=256, bottleneck=128, hidden=256, blocks=9, repeats=3)
SMALL = dict(n_basis=128, bottleneck=64, hidden=128, blocks=9, repeats=2)
VARIANTS = {
    "raw": dict(size=FULL, spatial=False, reference=False),
    "spatial": dict(size=FULL, spatial=True, reference=False),
    "small-raw": dict(size=SMALL, spatial=False, reference=False),
    "small-ref": dict(size=SMALL, spatial=False, reference=True),
    # diagnostic-010 amendment 2: five nulls at -4, -2, 0, 2, 4 deg (robust to look-direction error)
    "small-refmulti": dict(size=SMALL, spatial=False, reference=True),
}
MULTI_NULL_DEG = (-4.0, -2.0, 0.0, 2.0, 4.0)


def build_model(variant: str, size_override: dict | None = None,
                reference: torch.Tensor | None = None, win: int = WIN, stride: int = STRIDE) -> MIMOTasNet:
    """Model for a named variant; ``reference`` (look-direction HRIR pair) only for *-ref."""
    spec = VARIANTS[variant]
    if spec["reference"] != (reference is not None):
        raise ValueError(f"variant {variant} {'needs' if spec['reference'] else 'takes no'} reference HRIRs")
    return MIMOTasNet(spec["spatial"], **(size_override or spec["size"]), reference=reference,
                      win=win, stride=stride)


__all__ = ["MIMOTasNet", "build_model", "blocking_reference", "VARIANTS", "MULTI_NULL_DEG", "FULL", "SMALL", "snr_loss", "FS", "WIN", "STRIDE", "DELIVERY", "SPATIAL_WIN",
           "count_parameters", "receptive_seconds", "delivery_samples", "math"]
