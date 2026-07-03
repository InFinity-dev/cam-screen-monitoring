"""USB 카메라 초기화 및 프레임 읽기를 담당하는 모듈."""

import cv2


class CameraError(Exception):
    """카메라 관련 오류."""
    pass


class Camera:
    def __init__(self, index=0, width=1280, height=720, fps=30):
        self.index = index
        self.width = width
        self.height = height
        self.fps = fps
        self.cap = None

    def open(self):
        """카메라를 연다. 실패 시 CameraError를 발생시킨다."""
        self.cap = cv2.VideoCapture(self.index)

        if not self.cap.isOpened():
            self.cap = None
            raise CameraError(
                f"카메라(index={self.index})를 열 수 없습니다. "
                f"카메라가 연결되어 있는지, 다른 프로그램이 사용 중인지 확인하세요."
            )

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)

        # 실제 적용된 값 확인 (드라이버가 요청값을 무시할 수 있음)
        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
        print(f"[camera] 카메라 index={self.index} 열림. "
              f"해상도={actual_w}x{actual_h}, fps={actual_fps:.1f}")

        return True

    def read(self):
        """프레임을 읽는다. 실패 시 (False, None) 반환."""
        if self.cap is None:
            raise CameraError("카메라가 초기화되지 않았습니다.")
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return False, None
        return True, frame

    def get_frame_size(self):
        """현재 카메라의 실제 프레임 크기를 (width, height)로 반환."""
        if self.cap is None:
            return self.width, self.height
        w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return w, h

    def release(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
