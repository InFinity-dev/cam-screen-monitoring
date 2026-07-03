"""baseline 저장/불러오기 및 ROI 변화 감지, 완료 판정 로직을 담당하는 모듈."""

import os

import cv2
import numpy as np


class ChangeDetector:
    """
    ROI 이미지와 baseline 이미지를 비교하여 화면 변화(작업 완료)를 감지한다.

    상태 흐름: IDLE -> MONITORING -> DONE_DETECTED -> ACKNOWLEDGED -> MONITORING ...
    """

    STATE_IDLE = "IDLE"
    STATE_MONITORING = "MONITORING"
    STATE_DONE_DETECTED = "DONE_DETECTED"
    STATE_ACKNOWLEDGED = "ACKNOWLEDGED"

    def __init__(self, config, baseline_path, baseline_meta_path):
        self.diff_threshold = config["diff_threshold"]
        self.brightness_threshold = config["brightness_threshold"]
        self.color_threshold = config["color_threshold"]
        self.stable_frames_required = config["stable_frames_required"]

        self.baseline_path = baseline_path
        self.baseline_meta_path = baseline_meta_path

        self.baseline_image = None
        self.baseline_stats = None  # {"mean_bgr": [...], "brightness": ..., "mean_hsv": [...]}

        self.state = self.STATE_IDLE
        self.consecutive_change_count = 0

    # ---------- baseline 관련 ----------

    def _compute_stats(self, image):
        mean_bgr = image.reshape(-1, 3).mean(axis=0)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        brightness = float(gray.mean())
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        mean_hsv = hsv.reshape(-1, 3).mean(axis=0)
        return {
            "mean_bgr": mean_bgr.tolist(),
            "brightness": brightness,
            "mean_hsv": mean_hsv.tolist(),
        }

    def set_baseline(self, roi_image):
        """현재 ROI 이미지를 baseline으로 저장한다 (이미지 파일 + 통계값 json)."""
        self.baseline_image = roi_image.copy()
        self.baseline_stats = self._compute_stats(self.baseline_image)

        try:
            cv2.imwrite(self.baseline_path, self.baseline_image)
            import json
            with open(self.baseline_meta_path, "w", encoding="utf-8") as f:
                json.dump(self.baseline_stats, f, indent=2)
            print(f"[detector] baseline 저장 완료: {self.baseline_path}")
        except OSError as e:
            print(f"[detector] baseline 저장 중 오류: {e}")

        self.reset_state()

    def load_baseline(self):
        """저장된 baseline 이미지와 통계값을 불러온다. 성공 시 True 반환."""
        if not os.path.exists(self.baseline_path):
            return False

        image = cv2.imread(self.baseline_path)
        if image is None:
            print(f"[detector] baseline 이미지를 읽을 수 없습니다: {self.baseline_path}")
            return False

        self.baseline_image = image

        if os.path.exists(self.baseline_meta_path):
            try:
                import json
                with open(self.baseline_meta_path, "r", encoding="utf-8") as f:
                    self.baseline_stats = json.load(f)
            except (OSError, ValueError) as e:
                print(f"[detector] baseline 통계값을 읽는 중 오류, 재계산합니다: {e}")
                self.baseline_stats = self._compute_stats(self.baseline_image)
        else:
            self.baseline_stats = self._compute_stats(self.baseline_image)

        print(f"[detector] baseline 불러오기 완료: {self.baseline_path}")
        return True

    def has_baseline(self):
        return self.baseline_image is not None

    # ---------- 변화 계산 및 판정 ----------

    def compute_metrics(self, current_roi):
        """
        current_roi와 baseline 간 차이 지표를 계산하여 dict로 반환한다.
        baseline이 없으면 None을 반환한다.
        """
        if self.baseline_image is None:
            return None

        base = self.baseline_image
        if base.shape != current_roi.shape:
            current_roi = cv2.resize(current_roi, (base.shape[1], base.shape[0]))

        # mean absolute difference (픽셀 단위 절대 차이의 평균)
        diff = cv2.absdiff(base, current_roi)
        mean_abs_diff = float(diff.mean())

        # 밝기 차이
        gray_base = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
        gray_cur = cv2.cvtColor(current_roi, cv2.COLOR_BGR2GRAY)
        brightness_base = float(gray_base.mean())
        brightness_cur = float(gray_cur.mean())
        brightness_diff = abs(brightness_cur - brightness_base)

        # 평균 색상 및 색상 거리 (BGR 평균 벡터 간 유클리드 거리)
        mean_bgr_cur = current_roi.reshape(-1, 3).mean(axis=0)
        mean_bgr_base = np.array(self.baseline_stats["mean_bgr"])
        color_distance = float(np.linalg.norm(mean_bgr_cur - mean_bgr_base))

        # HSV 평균 (참고용 정보)
        hsv_cur = cv2.cvtColor(current_roi, cv2.COLOR_BGR2HSV)
        mean_hsv_cur = hsv_cur.reshape(-1, 3).mean(axis=0)

        # 히스토그램 차이 (참고용, 0~2 범위, Bhattacharyya distance)
        hist_base = cv2.calcHist([base], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
        hist_cur = cv2.calcHist([current_roi], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
        cv2.normalize(hist_base, hist_base)
        cv2.normalize(hist_cur, hist_cur)
        hist_diff = float(cv2.compareHist(hist_base, hist_cur, cv2.HISTCMP_BHATTACHARYYA))

        return {
            "mean_abs_diff": mean_abs_diff,
            "brightness_diff": brightness_diff,
            "brightness_cur": brightness_cur,
            "color_distance": color_distance,
            "mean_bgr_cur": mean_bgr_cur.tolist(),
            "mean_hsv_cur": mean_hsv_cur.tolist(),
            "hist_diff": hist_diff,
        }

    def update(self, current_roi):
        """
        현재 ROI를 baseline과 비교하여 변화 여부를 판정하고 상태를 갱신한다.

        return: (detected: bool, metrics: dict)
          - detected: 이번 프레임 호출로 인해 새롭게 DONE으로 판정되었는지 여부
          - metrics: compute_metrics 결과 + 판정 관련 정보(change_detected_this_frame,
                     consecutive_change_count, state)
        """
        metrics = self.compute_metrics(current_roi)
        if metrics is None:
            return False, {"state": self.state, "error": "baseline 없음"}

        change_detected_this_frame = (
            metrics["mean_abs_diff"] > self.diff_threshold
            or metrics["brightness_diff"] > self.brightness_threshold
            or metrics["color_distance"] > self.color_threshold
        )

        newly_detected = False

        if self.state != self.STATE_IDLE:
            if change_detected_this_frame:
                # 이미 DONE으로 latch된 뒤에는 더 셀 필요가 없다 (baseline 복귀 전까지
                # 무한히 커지는 것을 방지 - 판정에는 영향 없지만 debug 표시가 왜곡됨).
                if self.state != self.STATE_DONE_DETECTED:
                    self.consecutive_change_count += 1
                    if self.consecutive_change_count >= self.stable_frames_required:
                        self.state = self.STATE_DONE_DETECTED
                        newly_detected = True
            else:
                self.consecutive_change_count = 0
                if self.state == self.STATE_DONE_DETECTED:
                    # 화면이 baseline 상태로 복귀하면 ACK 없이도 자동으로 다시 감시를 재개한다.
                    self.state = self.STATE_MONITORING

        metrics["change_detected_this_frame"] = change_detected_this_frame
        metrics["consecutive_change_count"] = self.consecutive_change_count
        metrics["state"] = self.state

        return newly_detected, metrics

    # ---------- 상태 제어 ----------

    def start_monitoring(self):
        self.reset_state()
        self.state = self.STATE_MONITORING

    def stop_monitoring(self):
        self.state = self.STATE_IDLE
        self.consecutive_change_count = 0

    def acknowledge(self):
        """완료 알림을 확인 처리하고 다시 감시 상태로 전환한다."""
        self.state = self.STATE_ACKNOWLEDGED
        self.reset_state()
        self.state = self.STATE_MONITORING

    def reset_state(self):
        self.consecutive_change_count = 0
