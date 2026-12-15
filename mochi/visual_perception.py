"""Consent-gated continuous visual perception adapters.

Camera access is opt-in and starts only when an operator constructs and runs an
adapter. OpenCV is an optional dependency used only by CameraFrameSource.
Original frames are stored independently from vision-agent interpretations.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from typing import Any, Iterator, Protocol

from .agent_interface import AgentInputGateway, ObservationStore
from .core import atomic_json_write


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class VisualFrame:
    data: bytes
    media_type: str
    captured_at: str
    source: str


class FrameSource(Protocol):
    def frames(self, stop_event: Event) -> Iterator[VisualFrame]:
        """Yield frames until stop_event is set."""
        ...


class VisionAgent(Protocol):
    def describe_image(self, *, image: bytes, media_type: str, prompt: str) -> str:
        """Return a textual interpretation of one image."""
        ...


class ImageDirectorySource:
    """Continuously read supported image files from a directory, in name order."""

    MEDIA_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                   ".png": "image/png", ".webp": "image/webp"}

    def __init__(self, directory: Path, *, interval_seconds: float = 1.0,
                 repeat: bool = True) -> None:
        if interval_seconds < 0:
            raise ValueError("Frame interval cannot be negative.")
        self.directory = Path(directory)
        self.interval_seconds = interval_seconds
        self.repeat = repeat

    def frames(self, stop_event: Event) -> Iterator[VisualFrame]:
        if not self.directory.is_dir():
            raise FileNotFoundError(f"Image source directory does not exist: {self.directory}")
        paths = sorted(
            path for path in self.directory.iterdir()
            if path.is_file() and path.suffix.lower() in self.MEDIA_TYPES
        )
        if not paths:
            raise ValueError("Image source directory contains no supported images.")
        while not stop_event.is_set():
            for path in paths:
                if stop_event.is_set():
                    return
                yield VisualFrame(
                    data=path.read_bytes(),
                    media_type=self.MEDIA_TYPES[path.suffix.lower()],
                    captured_at=_now(),
                    source=f"image-file:{path.name}",
                )
                if stop_event.wait(self.interval_seconds):
                    return
            if not self.repeat:
                return


class CameraFrameSource:
    """Capture frames from an explicitly selected local camera using OpenCV."""

    def __init__(self, device: int = 0, *, interval_seconds: float = 0.2,
                 width: int | None = None, height: int | None = None,
                 jpeg_quality: int = 85) -> None:
        if device < 0 or interval_seconds < 0:
            raise ValueError("Camera device and frame interval are invalid.")
        if not 1 <= jpeg_quality <= 100:
            raise ValueError("JPEG quality must be between 1 and 100.")
        self.device = device
        self.interval_seconds = interval_seconds
        self.width = width
        self.height = height
        self.jpeg_quality = jpeg_quality

    def frames(self, stop_event: Event) -> Iterator[VisualFrame]:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Camera capture requires optional dependency OpenCV: pip install opencv-python"
            ) from exc
        camera = cv2.VideoCapture(self.device)
        if not camera.isOpened():
            camera.release()
            raise RuntimeError(f"Could not open camera device {self.device}.")
        try:
            if self.width:
                camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            if self.height:
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            while not stop_event.is_set():
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("Camera stopped delivering frames.")
                encoded, buffer = cv2.imencode(
                    ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]
                )
                if not encoded:
                    raise RuntimeError("Camera frame could not be encoded as JPEG.")
                yield VisualFrame(
                    data=buffer.tobytes(), media_type="image/jpeg",
                    captured_at=_now(), source=f"camera:{self.device}",
                )
                if stop_event.wait(self.interval_seconds):
                    return
        finally:
            camera.release()


class VisualPerceptionService:
    """Route captured frames to one vision agent and its owner-scoped memory."""

    def __init__(self, gateway: AgentInputGateway, agent_id: str,
                 vision_agent: VisionAgent, *, consent: bool,
                 operator_authorized: bool, prompt: str = "Describe only what is visibly present.",
                 max_frames: int = 1000) -> None:
        if not consent or not operator_authorized:
            raise PermissionError("Agent consent and operator authorization are required.")
        if not 1 <= max_frames <= 100_000:
            raise ValueError("max_frames must be between 1 and 100000.")
        gateway.runtime.get_agent_record(agent_id)
        if not callable(getattr(vision_agent, "describe_image", None)):
            raise TypeError("Vision agent must implement describe_image().")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
            raise ValueError("A bounded vision prompt is required.")
        self.gateway = gateway
        self.agent_id = agent_id
        self.vision_agent = vision_agent
        self.prompt = prompt.strip()
        self.max_frames = max_frames
        self.stop_event = Event()

    def stop(self) -> None:
        self.stop_event.set()

    def run(self, source: FrameSource) -> list[dict[str, Any]]:
        """Consume frames synchronously; call stop() from another thread to stop."""
        results: list[dict[str, Any]] = []
        for frame in source.frames(self.stop_event):
            if self.stop_event.is_set() or len(results) >= self.max_frames:
                break
            # Persist the original bytes first. The vision agent receives those
            # exact bytes; its interpretation is stored in a separate field.
            observation = self.gateway.submit(
                self.agent_id, modality="video_frame", content=frame.data,
                source=frame.source, consent=True, operator_authorized=True,
                media_type=frame.media_type, captured_at=frame.captured_at,
            )
            try:
                interpretation = self.vision_agent.describe_image(
                    image=frame.data, media_type=frame.media_type, prompt=self.prompt,
                )
                if not isinstance(interpretation, str) or not interpretation.strip():
                    raise ValueError("Vision agent returned an empty interpretation.")
                if len(interpretation) > 20_000:
                    raise ValueError("Vision interpretation exceeds the 20000-character limit.")
            except Exception as exc:
                store: ObservationStore = self.gateway.store
                store.set_interpretation(
                    self.agent_id, observation["observation_id"], {
                        "agent_id": self.agent_id,
                        "vision_agent": type(self.vision_agent).__name__,
                        "prompt": self.prompt,
                        "frame_sha256": observation["content_sha256"],
                        "interpreted_at": _now(),
                        "status": "failed",
                        "error_type": type(exc).__name__,
                        "error": str(exc)[:1000],
                        "trust": "untrusted",
                    },
                )
                raise

            interpretation = interpretation.strip()
            interpretation_hash = hashlib.sha256(
                interpretation.encode("utf-8")
            ).hexdigest()
            store = self.gateway.store
            store.set_interpretation(
                self.agent_id, observation["observation_id"], {
                    "content": interpretation,
                    "content_sha256": interpretation_hash,
                    "frame_sha256": observation["content_sha256"],
                    "agent_id": self.agent_id,
                    "vision_agent": type(self.vision_agent).__name__,
                    "prompt": self.prompt,
                    "interpreted_at": _now(),
                    "trust": "untrusted",
                    "status": "pending_review",
                },
            )
            memory = self.gateway.runtime.memory_for_agent(self.agent_id)
            memory_record = memory.remember(
                f"Visual interpretation for {observation['observation_id']}: {interpretation}",
                category="visual_interpretations",
                source=f"observation:{observation['observation_id']}:interpretation",
                tags=["vision", "untrusted_interpretation", "pending_review"],
                trust="untrusted",
            )
            result = {
                "observation_id": observation["observation_id"],
                "agent_id": self.agent_id,
                "source": frame.source,
                "captured_at": frame.captured_at,
                "content_sha256": observation["content_sha256"],
                "interpretation_sha256": interpretation_hash,
                "memory_id": memory_record["memory_id"],
            }
            results.append(result)
        return results
