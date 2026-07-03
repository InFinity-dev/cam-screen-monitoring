"""
USB 카메라 기반 화면 상태 변화 감지 앱 - 실행 진입점.

카메라, ROI, ChangeDetector, Notifier를 연결하여
CLI + OpenCV preview window 방식으로 동작한다.
"""

import sys

import cv2

import config as config_module
import roi as roi_module
from camera import Camera, CameraError
from detector import ChangeDetector
from notifier import Notifier

PREVIEW_WINDOW = "Monitor Preview"
DEBUG_WINDOW = "ROI Debug"


class App:
    def __init__(self):
        self.config = config_module.load_config()
        self.roi = self.config.get("roi")
        self.show_debug = self.config.get("show_debug", True)

        self.camera = Camera(
            index=self.config["camera_index"],
            width=self.config["frame_width"],
            height=self.config["frame_height"],
            fps=self.config["fps"],
        )

        self.detector = ChangeDetector(
            self.config,
            baseline_path=config_module.BASELINE_PATH,
            baseline_meta_path=config_module.BASELINE_META_PATH,
        )

        self.monitoring = False
        self.last_done_time = None

    def start(self):
        try:
            self.camera.open()
        except CameraError as e:
            print(f"[main] 오류: {e}")
            sys.exit(1)

        # 실제 카메라 해상도에 맞춰 ROI 보정
        frame_w, frame_h = self.camera.get_frame_size()
        if self.roi is not None:
            self.roi = roi_module.clamp_roi(self.roi, frame_w, frame_h)

        self.detector.load_baseline()

        self._print_help()
        self._main_loop()

    def _print_help(self):
        print("=" * 60)
        print("USB 카메라 화면 변화 감지 앱")
        print("=" * 60)
        print("q: 종료 | r: ROI 재설정 | b: baseline 수동 저장")
        print("s: 감시 시작/정지 (시작 시 baseline 자동 캡처) | a: 알림 확인(ACK) 및 초기화 | d: debug 표시 on/off")
        print("=" * 60)
        if self.roi is None:
            print("[main] ROI가 설정되지 않았습니다. 'r' 키로 ROI를 설정하세요.")

    def _main_loop(self):
        try:
            while True:
                ok, frame = self.camera.read()
                if not ok:
                    print("[main] 프레임을 읽을 수 없습니다. 카메라 연결을 확인하세요.")
                    break

                display = frame

                metrics = None
                newly_detected = False

                if self.roi is not None:
                    display = roi_module.draw_roi_box(
                        display, self.roi,
                        color=(0, 0, 255) if self.detector.state == ChangeDetector.STATE_DONE_DETECTED else (0, 255, 0),
                        label=self.detector.state,
                    )

                    roi_crop = roi_module.crop_roi(frame, self.roi)

                    if self.monitoring and self.detector.has_baseline():
                        newly_detected, metrics = self.detector.update(roi_crop)
                        if newly_detected:
                            self._on_done_detected()

                    if self.show_debug:
                        self._draw_debug_overlay(display, metrics)
                        if roi_crop.size > 0:
                            cv2.imshow(DEBUG_WINDOW, roi_crop)
                elif self.show_debug:
                    cv2.putText(display, "ROI not set: press 'r'", (20, 40),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

                cv2.imshow(PREVIEW_WINDOW, display)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                elif key == ord("r"):
                    self._handle_set_roi()
                elif key == ord("b"):
                    self._handle_save_baseline()
                elif key == ord("s"):
                    self._handle_toggle_monitoring()
                elif key == ord("a"):
                    self._handle_acknowledge()
                elif key == ord("d"):
                    self.show_debug = not self.show_debug
                    if not self.show_debug:
                        cv2.destroyWindow(DEBUG_WINDOW)
                    print(f"[main] debug 표시: {self.show_debug}")
        finally:
            self.camera.release()
            cv2.destroyAllWindows()

    def _draw_debug_overlay(self, display, metrics):
        lines = [
            f"state: {self.detector.state}",
            f"monitoring: {self.monitoring}",
        ]
        if metrics and "error" not in metrics:
            lines += [
                f"mean_abs_diff: {metrics['mean_abs_diff']:.2f} (th={self.config['diff_threshold']})",
                f"brightness_diff: {metrics['brightness_diff']:.2f} (th={self.config['brightness_threshold']})",
                f"color_distance: {metrics['color_distance']:.2f} (th={self.config['color_threshold']})",
                f"stable_count: {metrics['consecutive_change_count']}/{self.config['stable_frames_required']}",
            ]
        elif not self.detector.has_baseline():
            lines.append("no baseline: press 'b' to save")

        if self.last_done_time:
            lines.append(f"last DONE at: {self.last_done_time}")

        y = 20
        for line in lines:
            cv2.putText(display, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, (255, 255, 0), 1, cv2.LINE_AA)
            y += 22

        if self.detector.state == ChangeDetector.STATE_DONE_DETECTED:
            h, w = display.shape[:2]
            cv2.putText(display, "DONE", (w // 2 - 80, h // 2), cv2.FONT_HERSHEY_SIMPLEX,
                        2.0, (0, 0, 255), 4, cv2.LINE_AA)

    def _handle_set_roi(self):
        ok, frame = self.camera.read()
        if not ok:
            print("[main] ROI 설정을 위한 프레임을 읽을 수 없습니다.")
            return
        new_roi = roi_module.select_roi(frame)
        if new_roi is not None:
            frame_w, frame_h = self.camera.get_frame_size()
            self.roi = roi_module.clamp_roi(new_roi, frame_w, frame_h)
            self.config["roi"] = self.roi
            config_module.save_config(self.config)
            print("[main] ROI가 저장되었습니다.")
            self.monitoring = False
            self.detector.stop_monitoring()

    def _handle_save_baseline(self):
        if self.roi is None:
            print("[main] 먼저 ROI를 설정하세요 ('r' 키).")
            return
        ok, frame = self.camera.read()
        if not ok:
            print("[main] baseline 캡처를 위한 프레임을 읽을 수 없습니다.")
            return
        roi_crop = roi_module.crop_roi(frame, self.roi)
        self.detector.set_baseline(roi_crop)

    def _handle_toggle_monitoring(self):
        if self.roi is None:
            print("[main] 감시를 시작할 수 없습니다: ROI가 설정되지 않았습니다.")
            return

        if self.monitoring:
            self.monitoring = False
            self.detector.stop_monitoring()
            print("[main] 감시를 정지합니다.")
            return

        ok, frame = self.camera.read()
        if not ok:
            print("[main] 감시를 시작할 수 없습니다: baseline 캡처용 프레임을 읽을 수 없습니다.")
            return

        roi_crop = roi_module.crop_roi(frame, self.roi)
        self.detector.set_baseline(roi_crop)
        self.monitoring = True
        self.detector.start_monitoring()
        print("[main] 현재 ROI 상태를 baseline으로 자동 캡처하고 감시를 시작합니다.")

    def _handle_acknowledge(self):
        if self.detector.state == ChangeDetector.STATE_DONE_DETECTED:
            self.detector.acknowledge()
            print("[main] 알림을 확인했습니다. 다시 감시를 시작합니다.")
        else:
            print("[main] 확인할 완료 알림이 없습니다.")

    def _on_done_detected(self):
        self.last_done_time = self.notifier.notify_done("모니터링 중이던 작업이 완료된 것으로 감지되었습니다.")


def main():
    app = App()
    app.notifier = Notifier()
    app.start()


if __name__ == "__main__":
    main()
