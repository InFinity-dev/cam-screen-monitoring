"""완료 감지 시 콘솔/사운드/Windows toast 알림을 담당하는 모듈."""

import os
import platform
import subprocess
import sys
from datetime import datetime

from config import app_dir

SOUND_PATH = os.path.join(app_dir(), "notify.wav")


class Notifier:
    def __init__(self, sound_path=SOUND_PATH):
        self.is_windows = platform.system() == "Windows"
        self.is_macos = platform.system() == "Darwin"
        self.sound_path = sound_path

        self._winsound = None
        if self.is_windows:
            try:
                import winsound
                self._winsound = winsound
            except ImportError:
                self._winsound = None

        self._toaster = None
        if self.is_windows:
            try:
                from win10toast import ToastNotifier
                self._toaster = ToastNotifier()
            except ImportError:
                self._toaster = None

    def notify_done(self, message="작업이 완료되었습니다."):
        """작업 완료 알림을 콘솔/사운드/toast로 전송한다. 각 채널은 실패해도 다른 채널에 영향 없음.

        return: 완료로 판정된 시점의 타임스탬프 문자열("%Y-%m-%d %H:%M:%S").
                호출자(main.py/gui_main.py)가 화면에 동일한 타임스탬프를 표시할 때 재사용한다.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._notify_console(message, timestamp)
        self._notify_sound()
        self._notify_toast(message, timestamp)
        return timestamp

    def _notify_console(self, message, timestamp):
        print("=" * 50)
        print(f"[DONE] {timestamp}")
        print(message)
        print("=" * 50)

    def _notify_sound(self):
        if os.path.exists(self.sound_path):
            if self._play_wav_file():
                return
        else:
            print(f"[notifier] notify.wav 파일이 없습니다: {self.sound_path} (기본 알림음으로 대체합니다)")

        self._notify_fallback_beep()

    def _play_wav_file(self):
        """notify.wav 재생을 시도한다. 성공 시 True, 실패 시 False를 반환한다."""
        try:
            if self.is_windows and self._winsound is not None:
                self._winsound.PlaySound(
                    self.sound_path,
                    self._winsound.SND_FILENAME | self._winsound.SND_ASYNC,
                )
                return True
            elif self.is_macos:
                subprocess.Popen(
                    ["afplay", self.sound_path],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return True
            else:
                # Linux 등: aplay 또는 paplay 시도
                for player in ("paplay", "aplay"):
                    try:
                        subprocess.Popen(
                            [player, self.sound_path],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                        return True
                    except FileNotFoundError:
                        continue
                return False
        except Exception as e:
            print(f"[notifier] notify.wav 재생 실패: {e}")
            return False

    def _notify_fallback_beep(self):
        try:
            if self.is_windows and self._winsound is not None:
                self._winsound.MessageBeep(self._winsound.MB_ICONEXCLAMATION)
            else:
                # macOS/Linux 등: 터미널 벨
                sys.stdout.write("\a")
                sys.stdout.flush()
        except Exception as e:
            print(f"[notifier] 사운드 알림 실패: {e}")

    def _notify_toast(self, message, timestamp):
        if not self.is_windows:
            return
        if self._toaster is None:
            # win10toast 미설치 시 조용히 건너뜀 (콘솔/사운드 알림은 이미 제공됨)
            return
        try:
            self._toaster.show_toast(
                "작업 완료 감지",
                f"{timestamp}\n{message}",
                duration=5,
                threaded=True,
            )
        except Exception as e:
            print(f"[notifier] Windows toast 알림 실패: {e}")
