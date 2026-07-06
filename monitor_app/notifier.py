"""완료 감지 시 콘솔/사운드/Windows toast/텔레그램/Slack 알림을 담당하는 모듈."""

import os
import platform
import subprocess
import sys
import threading
import time
from datetime import datetime

import requests

import config as config_module
from config import app_dir

SOUND_PATH = os.path.join(app_dir(), "notify.wav")

TELEGRAM_API_URL = "https://api.telegram.org/bot{token}/sendMessage"
HTTP_TIMEOUT_SECONDS = 5
RETRY_COUNT = 3
RETRY_BACKOFF_SECONDS = 2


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
        """작업 완료 알림을 콘솔/사운드/toast/텔레그램/Slack으로 전송한다.

        각 채널은 실패해도 다른 채널에 영향 없음. 텔레그램/Slack은 네트워크 호출이
        포함되어 있어 메인 루프(카메라 프레임 처리)를 막지 않도록 백그라운드 스레드에서
        전송하고, 실패 시 짧은 간격으로 재시도한다.

        return: 완료로 판정된 시점의 타임스탬프 문자열("%Y-%m-%d %H:%M:%S").
                호출자(main.py/gui_main.py)가 화면에 동일한 타임스탬프를 표시할 때 재사용한다.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._notify_console(message, timestamp)
        self._notify_sound()
        self._notify_toast(message, timestamp)
        self._notify_remote_channels(message, timestamp)
        return timestamp

    def _notify_remote_channels(self, message, timestamp):
        notify_config = config_module.load_notify_config()
        text = f"[DONE] {timestamp}\n{message}"

        telegram_cfg = notify_config["telegram"]
        if telegram_cfg.get("enabled"):
            threading.Thread(
                target=self._send_with_retry,
                args=("telegram", lambda: self._send_telegram_once(telegram_cfg, text)),
                daemon=True,
            ).start()

        slack_cfg = notify_config["slack"]
        if slack_cfg.get("enabled"):
            threading.Thread(
                target=self._send_with_retry,
                args=("slack", lambda: self._send_slack_once(slack_cfg, text)),
                daemon=True,
            ).start()

    def _send_with_retry(self, channel_name, send_once):
        for attempt in range(1, RETRY_COUNT + 1):
            ok, err = send_once()
            if ok:
                return
            print(f"[notifier] {channel_name} 알림 전송 실패 ({attempt}/{RETRY_COUNT}): {err}")
            if attempt < RETRY_COUNT:
                time.sleep(RETRY_BACKOFF_SECONDS)
        print(f"[notifier] {channel_name} 알림을 {RETRY_COUNT}회 재시도 후에도 전송하지 못했습니다.")

    def _send_telegram_once(self, telegram_cfg, text):
        """텔레그램으로 메시지를 한 번 전송 시도한다. return: (성공 여부, 오류 메시지)."""
        bot_token = telegram_cfg.get("bot_token", "")
        chat_id = telegram_cfg.get("chat_id", "")
        if not bot_token or not chat_id:
            return False, "bot_token 또는 chat_id가 설정되지 않았습니다."
        try:
            resp = requests.post(
                TELEGRAM_API_URL.format(token=bot_token),
                json={"chat_id": chat_id, "text": text},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            if resp.ok:
                return True, None
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except requests.RequestException as e:
            return False, str(e)

    def _send_slack_once(self, slack_cfg, text):
        """Slack Incoming Webhook으로 메시지를 한 번 전송 시도한다. return: (성공 여부, 오류 메시지)."""
        webhook_url = slack_cfg.get("webhook_url", "")
        if not webhook_url:
            return False, "webhook_url이 설정되지 않았습니다."
        try:
            resp = requests.post(
                webhook_url,
                json={"text": text},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            if resp.ok:
                return True, None
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except requests.RequestException as e:
            return False, str(e)

    def test_connection(self):
        """설정 화면의 '테스트 전송' 버튼에서 호출한다.

        활성화된 채널에 한해 즉시(재시도 없이) 테스트 메시지를 보내고 결과를 반환한다.
        return: {"telegram": (ok, err_or_None), "slack": (ok, err_or_None)} (활성화된 채널만 포함).
        """
        notify_config = config_module.load_notify_config()
        text = "[테스트] 알림 연동이 정상적으로 설정되었습니다."
        results = {}

        telegram_cfg = notify_config["telegram"]
        if telegram_cfg.get("enabled"):
            results["telegram"] = self._send_telegram_once(telegram_cfg, text)

        slack_cfg = notify_config["slack"]
        if slack_cfg.get("enabled"):
            results["slack"] = self._send_slack_once(slack_cfg, text)

        return results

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
