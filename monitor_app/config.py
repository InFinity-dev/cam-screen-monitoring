"""config.json 로드/저장을 담당하는 모듈."""

import json
import os
import sys


def app_dir():
    """실행 파일(또는 스크립트) 기준 디렉토리를 반환한다.

    PyInstaller onefile로 패키징된 경우 __file__은 임시 압축 해제 폴더를
    가리키므로, 이 경우 sys.executable이 위치한 실제 exe 디렉토리를 사용한다.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


DEFAULT_CONFIG = {
    "camera_index": 0,
    "frame_width": 1280,
    "frame_height": 720,
    "fps": 30,
    "roi": {
        "x": 0,
        "y": 0,
        "w": 300,
        "h": 200
    },
    "diff_threshold": 30.0,
    "brightness_threshold": 25.0,
    "color_threshold": 35.0,
    "stable_frames_required": 10,
    "show_debug": True
}

CONFIG_PATH = os.path.join(app_dir(), "config.json")
BASELINE_PATH = os.path.join(app_dir(), "baseline_roi.png")
BASELINE_META_PATH = os.path.join(app_dir(), "baseline_meta.json")

# 텔레그램/Slack 연동 자격증명은 config.json과 분리된 별도 파일에 저장한다.
# config.json은 git으로 추적되므로, 토큰/webhook URL 노출을 막기 위해 이 파일은
# .gitignore에 등록되어 있어야 한다.
NOTIFY_CONFIG_PATH = os.path.join(app_dir(), "notify_config.json")

DEFAULT_NOTIFY_CONFIG = {
    "telegram": {
        "enabled": False,
        "bot_token": "",
        "chat_id": ""
    },
    "slack": {
        "enabled": False,
        "webhook_url": ""
    }
}


def load_config(path=CONFIG_PATH):
    """config.json을 로드한다. 없거나 손상된 경우 기본값을 사용하고 파일을 새로 만든다."""
    if not os.path.exists(path):
        save_config(DEFAULT_CONFIG, path)
        return dict(DEFAULT_CONFIG)

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"[config] config.json을 읽는 중 오류가 발생했습니다: {e}")
        print("[config] 기본 설정값을 사용합니다.")
        return dict(DEFAULT_CONFIG)

    # 누락된 키는 기본값으로 채운다 (하위 호환 및 오타 방지)
    merged = dict(DEFAULT_CONFIG)
    merged.update(data)
    if "roi" in data and isinstance(data["roi"], dict):
        roi = dict(DEFAULT_CONFIG["roi"])
        roi.update(data["roi"])
        merged["roi"] = roi
    return merged


def save_config(config, path=CONFIG_PATH):
    """config를 config.json에 저장한다."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except OSError as e:
        print(f"[config] config.json 저장 중 오류가 발생했습니다: {e}")


def load_notify_config(path=NOTIFY_CONFIG_PATH):
    """notify_config.json(텔레그램/Slack 연동 자격증명)을 로드한다.

    없거나 손상된 경우 기본값을 사용하고 파일을 새로 만든다.
    """
    if not os.path.exists(path):
        save_notify_config(DEFAULT_NOTIFY_CONFIG, path)
        return json.loads(json.dumps(DEFAULT_NOTIFY_CONFIG))

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"[config] notify_config.json을 읽는 중 오류가 발생했습니다: {e}")
        print("[config] 알림 연동 기본 설정값(비활성)을 사용합니다.")
        return json.loads(json.dumps(DEFAULT_NOTIFY_CONFIG))

    merged = json.loads(json.dumps(DEFAULT_NOTIFY_CONFIG))
    for key in ("telegram", "slack"):
        if key in data and isinstance(data[key], dict):
            merged[key].update(data[key])
    return merged


def save_notify_config(notify_config, path=NOTIFY_CONFIG_PATH):
    """notify_config를 notify_config.json에 저장한다."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(notify_config, f, indent=2, ensure_ascii=False)
    except OSError as e:
        print(f"[config] notify_config.json 저장 중 오류가 발생했습니다: {e}")
