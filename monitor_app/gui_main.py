"""
USB 카메라 기반 화면 상태 변화 감지 앱 - PySide6(Qt) GUI 진입점.

CLI 버전(main.py)과 동일한 camera.py / roi.py / detector.py / notifier.py /
config.py 모듈을 그대로 재사용하고, 화면 표시와 사용자 입력만 Qt 위젯으로
대체한다. ROI는 cv2.selectROI 대신 비디오 위젯 위에서 직접 마우스로
드래그하여 지정한다.
"""

import sys

import cv2

import config as config_module
import roi as roi_module
from camera import Camera, CameraError
from detector import ChangeDetector
from notifier import Notifier

from PySide6.QtCore import Qt, QTimer, QRect, QPoint, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QFormLayout, QCheckBox, QMessageBox, QGroupBox,
    QDoubleSpinBox, QSpinBox, QSizePolicy, QLineEdit,
)


class VideoLabel(QLabel):
    """비디오 프레임을 표시하고, ROI 선택 모드에서 마우스 드래그를 처리하는 위젯."""

    roiDragged = Signal(QRect)
    roiFinished = Signal(QRect)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selecting = False
        self.dragging = False
        self.drag_start = QPoint()
        self.drag_current = QPoint()
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background-color: black;")

    def start_selection(self):
        self.selecting = True
        self.dragging = False
        self.setCursor(Qt.CrossCursor)

    def stop_selection(self):
        self.selecting = False
        self.dragging = False
        self.unsetCursor()

    def mousePressEvent(self, event):
        if self.selecting and event.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_start = event.position().toPoint()
            self.drag_current = self.drag_start

    def mouseMoveEvent(self, event):
        if self.selecting and self.dragging:
            self.drag_current = event.position().toPoint()
            self.roiDragged.emit(self._current_rect())

    def mouseReleaseEvent(self, event):
        if self.selecting and self.dragging and event.button() == Qt.LeftButton:
            self.dragging = False
            rect = self._current_rect()
            self.stop_selection()
            self.roiFinished.emit(rect)

    def _current_rect(self):
        return QRect(self.drag_start, self.drag_current).normalized()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("USB Camera Change Monitor")

        self.config = config_module.load_config()
        self.roi = self.config.get("roi")
        self.show_debug = self.config.get("show_debug", True)
        self.monitoring = False
        self.last_frame = None
        self.last_done_time = None

        # 비디오 위젯에 실제로 그려지는 pixmap의 배율/오프셋 (창 크기 조절 시 갱신됨).
        # ROI 드래그 좌표를 실제 카메라 해상도 좌표로 되돌릴 때 사용한다.
        self._display_scale = 1.0
        self._display_offset = QPoint(0, 0)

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
        self.notifier = Notifier()
        self.notify_config = config_module.load_notify_config()

        try:
            self.camera.open()
        except CameraError as e:
            QMessageBox.critical(self, "Camera Error", str(e))
            raise SystemExit(1)

        frame_w, frame_h = self.camera.get_frame_size()
        self.frame_size = (frame_w, frame_h)
        if self.roi is not None:
            self.roi = roi_module.clamp_roi(self.roi, frame_w, frame_h)

        self.detector.load_baseline()

        self._build_ui()
        self._update_status_labels()

        # 초기 창 크기: 카메라 해상도를 적당히 반영하되 화면 밖으로 나가지 않게 상한을 둔다.
        # 이후에는 사용자가 자유롭게 창 크기를 조절할 수 있고, 영상은 그에 맞춰 확대/축소된다.
        init_w = min(frame_w, 1280) + 260
        init_h = min(frame_h, 720) + 40
        self.resize(init_w, init_h)

        interval_ms = max(1, int(1000 / max(self.config.get("fps", 30), 1)))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_frame)
        self.timer.start(interval_ms)

    # ---------- UI 구성 ----------

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)

        self.video_label = VideoLabel()
        self.video_label.setMinimumSize(320, 240)
        self.video_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.video_label.roiDragged.connect(self._on_roi_dragged)
        self.video_label.roiFinished.connect(self._on_roi_finished)
        main_layout.addWidget(self.video_label, 1)

        panel = QVBoxLayout()
        main_layout.addLayout(panel)

        self.btn_set_roi = QPushButton("Set ROI (r)")
        self.btn_set_roi.clicked.connect(self._handle_set_roi)
        panel.addWidget(self.btn_set_roi)

        self.btn_save_baseline = QPushButton("Save Baseline (b)")
        self.btn_save_baseline.clicked.connect(self._handle_save_baseline)
        panel.addWidget(self.btn_save_baseline)

        self.btn_toggle_monitoring = QPushButton("Start Monitoring (s)")
        self.btn_toggle_monitoring.clicked.connect(self._handle_toggle_monitoring)
        panel.addWidget(self.btn_toggle_monitoring)

        self.btn_ack = QPushButton("Acknowledge (a)")
        self.btn_ack.clicked.connect(self._handle_acknowledge)
        panel.addWidget(self.btn_ack)

        self.chk_debug = QCheckBox("Show Debug")
        self.chk_debug.setChecked(self.show_debug)
        self.chk_debug.stateChanged.connect(self._on_debug_toggled)
        panel.addWidget(self.chk_debug)

        threshold_group = QGroupBox("Thresholds")
        threshold_layout = QFormLayout(threshold_group)

        self.spin_diff = QDoubleSpinBox()
        self.spin_diff.setRange(0.0, 255.0)
        self.spin_diff.setDecimals(1)
        self.spin_diff.setSingleStep(1.0)
        self.spin_diff.setValue(self.config["diff_threshold"])
        self.spin_diff.valueChanged.connect(self._on_diff_threshold_changed)
        threshold_layout.addRow("diff_threshold", self.spin_diff)

        self.spin_brightness = QDoubleSpinBox()
        self.spin_brightness.setRange(0.0, 255.0)
        self.spin_brightness.setDecimals(1)
        self.spin_brightness.setSingleStep(1.0)
        self.spin_brightness.setValue(self.config["brightness_threshold"])
        self.spin_brightness.valueChanged.connect(self._on_brightness_threshold_changed)
        threshold_layout.addRow("brightness_threshold", self.spin_brightness)

        self.spin_color = QDoubleSpinBox()
        self.spin_color.setRange(0.0, 500.0)
        self.spin_color.setDecimals(1)
        self.spin_color.setSingleStep(1.0)
        self.spin_color.setValue(self.config["color_threshold"])
        self.spin_color.valueChanged.connect(self._on_color_threshold_changed)
        threshold_layout.addRow("color_threshold", self.spin_color)

        self.spin_stable_frames = QSpinBox()
        self.spin_stable_frames.setRange(1, 300)
        self.spin_stable_frames.setValue(self.config["stable_frames_required"])
        self.spin_stable_frames.valueChanged.connect(self._on_stable_frames_changed)
        threshold_layout.addRow("stable_frames_required", self.spin_stable_frames)

        panel.addWidget(threshold_group)

        notify_group = QGroupBox("Notifications (Telegram / Slack)")
        notify_layout = QVBoxLayout(notify_group)

        self.chk_telegram_enabled = QCheckBox("Enable Telegram")
        self.chk_telegram_enabled.setChecked(self.notify_config["telegram"]["enabled"])
        self.chk_telegram_enabled.stateChanged.connect(self._on_telegram_enabled_changed)
        notify_layout.addWidget(self.chk_telegram_enabled)

        telegram_form = QFormLayout()
        self.edit_telegram_token = QLineEdit(self.notify_config["telegram"]["bot_token"])
        self.edit_telegram_token.setEchoMode(QLineEdit.Password)
        self.edit_telegram_token.setPlaceholderText("123456:ABC-DEF...")
        self.edit_telegram_token.editingFinished.connect(self._on_telegram_token_changed)
        telegram_form.addRow("Bot Token", self.edit_telegram_token)

        self.edit_telegram_chat_id = QLineEdit(self.notify_config["telegram"]["chat_id"])
        self.edit_telegram_chat_id.setPlaceholderText("123456789")
        self.edit_telegram_chat_id.editingFinished.connect(self._on_telegram_chat_id_changed)
        telegram_form.addRow("Chat ID", self.edit_telegram_chat_id)
        notify_layout.addLayout(telegram_form)

        self.chk_slack_enabled = QCheckBox("Enable Slack")
        self.chk_slack_enabled.setChecked(self.notify_config["slack"]["enabled"])
        self.chk_slack_enabled.stateChanged.connect(self._on_slack_enabled_changed)
        notify_layout.addWidget(self.chk_slack_enabled)

        slack_form = QFormLayout()
        self.edit_slack_webhook = QLineEdit(self.notify_config["slack"]["webhook_url"])
        self.edit_slack_webhook.setEchoMode(QLineEdit.Password)
        self.edit_slack_webhook.setPlaceholderText("https://hooks.slack.com/services/...")
        self.edit_slack_webhook.editingFinished.connect(self._on_slack_webhook_changed)
        slack_form.addRow("Webhook URL", self.edit_slack_webhook)
        notify_layout.addLayout(slack_form)

        self.btn_test_notify = QPushButton("Send Test Notification")
        self.btn_test_notify.clicked.connect(self._handle_test_notify)
        notify_layout.addWidget(self.btn_test_notify)

        panel.addWidget(notify_group)

        status_group = QGroupBox("Status")
        status_layout = QVBoxLayout(status_group)
        self.lbl_state = QLabel("state: IDLE")
        self.lbl_metrics = QLabel("")
        self.lbl_metrics.setWordWrap(True)
        self.lbl_last_done = QLabel("Last completion: -")
        self.lbl_last_done.setWordWrap(True)
        status_layout.addWidget(self.lbl_state)
        status_layout.addWidget(self.lbl_metrics)
        status_layout.addWidget(self.lbl_last_done)
        panel.addWidget(status_group)

        debug_group = QGroupBox("ROI Debug")
        debug_layout = QVBoxLayout(debug_group)
        self.roi_debug_label = QLabel()
        self.roi_debug_label.setFixedSize(220, 160)
        self.roi_debug_label.setStyleSheet("background-color: #222; border: 1px solid #555;")
        self.roi_debug_label.setAlignment(Qt.AlignCenter)
        debug_layout.addWidget(self.roi_debug_label)
        panel.addWidget(debug_group)

        panel.addStretch(1)

    # ---------- 프레임 루프 ----------

    def _on_frame(self):
        ok, frame = self.camera.read()
        if not ok:
            self.lbl_state.setText("state: CAMERA READ ERROR")
            return

        self.last_frame = frame
        display = frame.copy()

        metrics = None
        newly_detected = False

        if self.roi is not None and not self.video_label.selecting:
            color = (0, 0, 255) if self.detector.state == ChangeDetector.STATE_DONE_DETECTED else (0, 255, 0)
            display = roi_module.draw_roi_box(display, self.roi, color=color, label=self.detector.state)

            roi_crop = roi_module.crop_roi(frame, self.roi)

            if self.monitoring and self.detector.has_baseline():
                newly_detected, metrics = self.detector.update(roi_crop)
                if newly_detected:
                    self.last_done_time = self.notifier.notify_done(
                        "모니터링 중이던 작업이 완료된 것으로 감지되었습니다.")
                    self.lbl_last_done.setText(f"Last completion: {self.last_done_time}")

            if self.show_debug and roi_crop.size > 0:
                self._update_roi_debug_label(roi_crop)
        elif self.roi is None:
            cv2.putText(display, "ROI not set: click 'Set ROI'", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        self._update_status_labels(metrics)
        self._set_video_pixmap(display)

    def _set_video_pixmap(self, frame_bgr):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(qimg)

        # 위젯 크기에 맞춰 종횡비를 유지한 채 축소/확대 표시한다.
        # 실제 캡처 해상도(w, h)는 그대로 두고 화면 표시만 스케일한다.
        label_size = self.video_label.size()
        scaled = pixmap.scaled(label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.video_label.setPixmap(scaled)

        if scaled.width() > 0 and scaled.height() > 0:
            self._display_scale = w / scaled.width()
            offset_x = (label_size.width() - scaled.width()) // 2
            offset_y = (label_size.height() - scaled.height()) // 2
            self._display_offset = QPoint(offset_x, offset_y)

    def _widget_point_to_frame(self, point):
        """VideoLabel 위젯 좌표를 실제 카메라 프레임 픽셀 좌표로 변환한다."""
        frame_w, frame_h = self.frame_size
        x = int((point.x() - self._display_offset.x()) * self._display_scale)
        y = int((point.y() - self._display_offset.y()) * self._display_scale)
        x = max(0, min(x, frame_w - 1))
        y = max(0, min(y, frame_h - 1))
        return QPoint(x, y)

    def _update_roi_debug_label(self, roi_crop):
        rgb = cv2.cvtColor(roi_crop, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg).scaled(
            self.roi_debug_label.width(), self.roi_debug_label.height(),
            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.roi_debug_label.setPixmap(pix)

    def _update_status_labels(self, metrics=None):
        self.lbl_state.setText(f"state: {self.detector.state}  |  monitoring: {self.monitoring}")
        if metrics and "error" not in metrics:
            self.lbl_metrics.setText(
                f"mean_abs_diff: {metrics['mean_abs_diff']:.2f}  (th={self.config['diff_threshold']})\n"
                f"brightness_diff: {metrics['brightness_diff']:.2f}  (th={self.config['brightness_threshold']})\n"
                f"color_distance: {metrics['color_distance']:.2f}  (th={self.config['color_threshold']})\n"
                f"stable_count: {metrics['consecutive_change_count']}/{self.config['stable_frames_required']}"
            )
        elif self.roi is None:
            self.lbl_metrics.setText("ROI not set.")
        elif not self.detector.has_baseline():
            self.lbl_metrics.setText("No baseline yet. Click 'Start Monitoring' or 'Save Baseline'.")
        else:
            self.lbl_metrics.setText("")

    # ---------- ROI 선택 (비디오 위젯 위에서 직접 드래그) ----------

    def _handle_set_roi(self):
        self.video_label.start_selection()

    def _rect_to_frame_coords(self, rect):
        top_left = self._widget_point_to_frame(rect.topLeft())
        bottom_right = self._widget_point_to_frame(rect.bottomRight())
        return QRect(top_left, bottom_right).normalized()

    def _on_roi_dragged(self, rect):
        if self.last_frame is None:
            return
        frame_rect = self._rect_to_frame_coords(rect)
        display = self.last_frame.copy()
        cv2.rectangle(display, (frame_rect.left(), frame_rect.top()),
                      (frame_rect.right(), frame_rect.bottom()), (0, 255, 255), 2)
        self._set_video_pixmap(display)

    def _on_roi_finished(self, rect):
        frame_rect = self._rect_to_frame_coords(rect)
        if frame_rect.width() < 2 or frame_rect.height() < 2:
            print("[gui] ROI selection cancelled (too small).")
            return
        frame_w, frame_h = self.camera.get_frame_size()
        new_roi = {"x": frame_rect.left(), "y": frame_rect.top(),
                   "w": frame_rect.width(), "h": frame_rect.height()}
        self.roi = roi_module.clamp_roi(new_roi, frame_w, frame_h)
        self.config["roi"] = self.roi
        config_module.save_config(self.config)

        self.monitoring = False
        self.detector.stop_monitoring()
        self.btn_toggle_monitoring.setText("Start Monitoring (s)")
        print(f"[gui] ROI saved: {self.roi}")

    # ---------- 버튼 핸들러 ----------

    def _handle_save_baseline(self):
        if self.roi is None:
            QMessageBox.warning(self, "No ROI", "Please set an ROI first.")
            return
        ok, frame = self.camera.read()
        if not ok:
            return
        roi_crop = roi_module.crop_roi(frame, self.roi)
        self.detector.set_baseline(roi_crop)

    def _handle_toggle_monitoring(self):
        if self.roi is None:
            QMessageBox.warning(self, "No ROI", "Please set an ROI first.")
            return

        if self.monitoring:
            self.monitoring = False
            self.detector.stop_monitoring()
            self.btn_toggle_monitoring.setText("Start Monitoring (s)")
            return

        ok, frame = self.camera.read()
        if not ok:
            QMessageBox.warning(self, "Camera Error", "Failed to read a frame for baseline capture.")
            return

        roi_crop = roi_module.crop_roi(frame, self.roi)
        self.detector.set_baseline(roi_crop)
        self.monitoring = True
        self.detector.start_monitoring()
        self.btn_toggle_monitoring.setText("Stop Monitoring (s)")

    def _handle_acknowledge(self):
        if self.detector.state == ChangeDetector.STATE_DONE_DETECTED:
            self.detector.acknowledge()

    def _on_debug_toggled(self, state):
        self.show_debug = bool(state)
        self.config["show_debug"] = self.show_debug
        config_module.save_config(self.config)
        if not self.show_debug:
            self.roi_debug_label.clear()

    # ---------- threshold / stable_frames 조정 ----------

    def _on_diff_threshold_changed(self, value):
        self.detector.diff_threshold = value
        self.config["diff_threshold"] = value
        config_module.save_config(self.config)

    def _on_brightness_threshold_changed(self, value):
        self.detector.brightness_threshold = value
        self.config["brightness_threshold"] = value
        config_module.save_config(self.config)

    def _on_color_threshold_changed(self, value):
        self.detector.color_threshold = value
        self.config["color_threshold"] = value
        config_module.save_config(self.config)

    def _on_stable_frames_changed(self, value):
        self.detector.stable_frames_required = value
        self.config["stable_frames_required"] = value
        config_module.save_config(self.config)

    # ---------- 텔레그램 / Slack 연동 설정 ----------

    def _on_telegram_enabled_changed(self, state):
        self.notify_config["telegram"]["enabled"] = bool(state)
        config_module.save_notify_config(self.notify_config)

    def _on_telegram_token_changed(self):
        self.notify_config["telegram"]["bot_token"] = self.edit_telegram_token.text().strip()
        config_module.save_notify_config(self.notify_config)

    def _on_telegram_chat_id_changed(self):
        self.notify_config["telegram"]["chat_id"] = self.edit_telegram_chat_id.text().strip()
        config_module.save_notify_config(self.notify_config)

    def _on_slack_enabled_changed(self, state):
        self.notify_config["slack"]["enabled"] = bool(state)
        config_module.save_notify_config(self.notify_config)

    def _on_slack_webhook_changed(self):
        self.notify_config["slack"]["webhook_url"] = self.edit_slack_webhook.text().strip()
        config_module.save_notify_config(self.notify_config)

    def _handle_test_notify(self):
        if not self.notify_config["telegram"]["enabled"] and not self.notify_config["slack"]["enabled"]:
            QMessageBox.information(self, "No Channel Enabled", "Enable Telegram or Slack first.")
            return

        self.btn_test_notify.setEnabled(False)
        self.btn_test_notify.setText("Sending...")
        QApplication.processEvents()
        try:
            results = self.notifier.test_connection()
        finally:
            self.btn_test_notify.setEnabled(True)
            self.btn_test_notify.setText("Send Test Notification")

        if not results:
            QMessageBox.information(self, "Test Notification Result", "No channel enabled.")
            return

        lines = [f"{channel}: {'OK' if ok else f'FAILED ({err})'}" for channel, (ok, err) in results.items()]
        QMessageBox.information(self, "Test Notification Result", "\n".join(lines))

    # ---------- 키보드 단축키 (CLI와 동일하게 유지) ----------

    def keyPressEvent(self, event):
        key = event.text().lower()
        if key == "r":
            self._handle_set_roi()
        elif key == "b":
            self._handle_save_baseline()
        elif key == "s":
            self._handle_toggle_monitoring()
        elif key == "a":
            self._handle_acknowledge()
        elif key == "d":
            self.chk_debug.setChecked(not self.chk_debug.isChecked())
        elif key == "q":
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.timer.stop()
        self.camera.release()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    try:
        window = MainWindow()
    except SystemExit:
        sys.exit(1)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
