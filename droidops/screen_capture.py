"""One-shot DXGI capture on the primary display, with safe MSS fallback."""

from dataclasses import dataclass
import importlib
import re
import sys


NO_NEW_FRAME = object()
_PRIMARY_OUTPUT = re.compile(
    r"Device\[(\d+)\]\s+Output\[(\d+)\]:\s+Res:\((\d+),\s*(\d+)\)"
    r"\s+Rot:0\s+Primary:True"
)


@dataclass(frozen=True)
class CaptureFrame:
    size: tuple[int, int]
    raw: bytes

    @property
    def bgra(self):
        return self.raw


class ScreenCapture:
    """Never run two graphics capture engines concurrently.

    DXcam's region is output-local. Windows puts the primary monitor at
    desktop (0, 0); use DXcam only when the complete crop is inside that
    unrotated primary output. For other monitors, spanning crops, unavailable
    DXcam, or capture errors, close DXcam and use the existing MSS path for
    this session. A static DXGI frame is not another independent OCR sample.
    """

    def __init__(self, mss_factory, logger, *, platform=None, dxcam_loader=None):
        self.mss_factory = mss_factory
        self.logger = logger
        self.platform = sys.platform if platform is None else platform
        self.dxcam_loader = dxcam_loader or (lambda: importlib.import_module("dxcam"))
        self.camera = None
        self.screen = None
        self.screen_context = None
        self.primary_size = None
        self.dxgi_disabled = self.platform != "win32"
        self.had_frame = False
        self.empty_before_first = 0

    def __enter__(self):
        return self

    def _release_camera(self):
        camera, self.camera = self.camera, None
        if camera is not None:
            try:
                camera.release()
            except Exception as exc:
                self.logger.warning("dxcam_release_error %s", exc)

    def _fallback(self, reason):
        self.dxgi_disabled = True
        self._release_camera()
        self.logger.warning("capture_backend=mss reason=%s", reason)

    def _primary_camera(self, region):
        dxcam = self.dxcam_loader()
        matches = _PRIMARY_OUTPUT.findall(dxcam.output_info())
        if len(matches) != 1:
            raise RuntimeError("Cannot uniquely map the unrotated primary DXGI output")
        device, output, width, height = (int(value) for value in matches[0])
        self.primary_size = width, height
        if not self._inside_primary(region):
            raise ValueError("Watch area is not entirely on the primary display")
        self.camera = dxcam.create(
            device_idx=device,
            output_idx=output,
            output_color="BGRA",
            max_buffer_len=2,
            backend="dxgi",
            processor_backend="cv2",
        )
        self.logger.info("capture_backend=dxcam device=%s output=%s", device, output)

    def _inside_primary(self, region):
        if self.primary_size is None:
            return False
        width, height = self.primary_size
        left, top, right, bottom = region
        return 0 <= left < right <= width and 0 <= top < bottom <= height

    def grab(self, region):
        if not self.dxgi_disabled:
            try:
                if self.camera is None:
                    self._primary_camera(region)
                if not self._inside_primary(region):
                    raise ValueError("Watch area moved off the primary display")
                frame = self.camera.grab(region=region, copy=True, new_frame_only=True)
                if frame is None:
                    if not self.had_frame:
                        self.empty_before_first += 1
                        if self.empty_before_first >= 4:
                            raise RuntimeError("DXcam has not provided an initial frame")
                    return NO_NEW_FRAME
                left, top, right, bottom = region
                width, height = right - left, bottom - top
                if frame.shape != (height, width, 4):
                    raise ValueError(f"DXcam returned unexpected frame shape {frame.shape}")
                raw = frame.tobytes()
                if len(raw) != width * height * 4:
                    raise ValueError("DXcam returned unexpected pixel data size")
                self.had_frame = True
                return CaptureFrame((width, height), raw)
            except Exception as exc:
                self._fallback(f"{type(exc).__name__}: {exc}")
        if self.screen is None:
            self.screen_context = self.mss_factory()
            self.screen = self.screen_context.__enter__()
        return self.screen.grab(region)

    def __exit__(self, exc_type, exc, tb):
        self._release_camera()
        if self.screen_context is not None:
            return self.screen_context.__exit__(exc_type, exc, tb)
        return False
