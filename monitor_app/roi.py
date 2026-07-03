"""ROI(관심영역) 선택, 저장, 불러오기를 담당하는 모듈."""

import cv2


def clamp_roi(roi, frame_width, frame_height):
    """ROI 좌표가 프레임 범위를 벗어나면 자동으로 보정한다."""
    x = max(0, min(roi["x"], frame_width - 1))
    y = max(0, min(roi["y"], frame_height - 1))
    w = max(1, min(roi["w"], frame_width - x))
    h = max(1, min(roi["h"], frame_height - y))

    corrected = {"x": x, "y": y, "w": w, "h": h}
    if corrected != roi:
        print(f"[roi] ROI가 프레임 범위를 벗어나 보정되었습니다: {roi} -> {corrected}")
    return corrected


def select_roi(frame, window_name="Select ROI (drag, ENTER to confirm, ESC to cancel)"):
    """
    사용자가 마우스로 ROI를 드래그하여 지정하도록 한다.
    반환값: {"x":.., "y":.., "w":.., "h":..} 또는 선택 취소 시 None.
    """
    print("[roi] ROI를 마우스로 드래그한 뒤 ENTER 또는 SPACE를 누르세요. 취소하려면 ESC를 누르세요.")
    r = cv2.selectROI(window_name, frame, showCrosshair=True, fromCenter=False)
    cv2.destroyWindow(window_name)

    x, y, w, h = r
    if w == 0 or h == 0:
        print("[roi] ROI 선택이 취소되었습니다.")
        return None

    roi = {"x": int(x), "y": int(y), "w": int(w), "h": int(h)}
    print(f"[roi] ROI 선택됨: {roi}")
    return roi


def crop_roi(frame, roi):
    """frame에서 roi 영역을 잘라 반환한다."""
    x, y, w, h = roi["x"], roi["y"], roi["w"], roi["h"]
    return frame[y:y + h, x:x + w]


def draw_roi_box(frame, roi, color=(0, 255, 0), thickness=2, label=None):
    """frame 위에 ROI 박스를 그려서 반환한다 (원본은 수정하지 않음)."""
    out = frame.copy()
    x, y, w, h = roi["x"], roi["y"], roi["w"], roi["h"]
    cv2.rectangle(out, (x, y), (x + w, y + h), color, thickness)
    if label:
        cv2.putText(out, label, (x, max(0, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    return out
