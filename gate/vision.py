from math import ceil, floor

from .decision import PlateRead


DETECTORS = {
    256: "yolo-v9-t-256-license-plate-end2end",
    384: "yolo-v9-t-384-license-plate-end2end",
}


def crop_image(pixels, crop):
    height, width = pixels.shape[:2]
    left, top, right, bottom = crop
    return pixels[floor(top * height):ceil(bottom * height),
                  floor(left * width):ceil(right * width)]


class FastRecognizer:
    def __init__(self, size: int, threads: int):
        from fast_alpr import ALPR
        from onnxruntime import SessionOptions

        options = SessionOptions()
        options.intra_op_num_threads = threads
        self.model = ALPR(
            detector_model=DETECTORS[size],
            detector_providers=["CPUExecutionProvider"],
            detector_sess_options=options,
            ocr_model="cct-xs-v2-global-model",
            ocr_device="cpu",
            ocr_providers=["CPUExecutionProvider"],
            ocr_sess_options=options,
        )

    def __call__(self, pixels, _frame_id: int) -> list[PlateRead]:
        reads = []
        for result in self.model.predict(pixels):
            if result.ocr is None:
                reads.append(PlateRead(None))
                continue
            confidence = result.ocr.confidence
            if isinstance(confidence, list):
                confidence = min(confidence, default=0.0)
            reads.append(PlateRead(result.ocr.text, confidence))
        return reads


class MotionTrigger:
    def __init__(self, area_fraction: float, hold: float):
        import cv2

        self.cv2 = cv2
        self.area_fraction = area_fraction
        self.hold = hold
        self.reset()

    def reset(self):
        self.background = self.cv2.createBackgroundSubtractorMOG2(detectShadows=False)
        self.until = float("-inf")

    def active(self, pixels, at: float) -> bool:
        height, width = pixels.shape[:2]
        scale = min(1.0, 256 / width)
        small = self.cv2.resize(
            pixels, (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=self.cv2.INTER_AREA,
        )
        mask = self.background.apply(self.cv2.cvtColor(small, self.cv2.COLOR_BGR2GRAY))
        if self.cv2.countNonZero(mask) >= mask.size * self.area_fraction:
            self.until = at + self.hold
        return at <= self.until
