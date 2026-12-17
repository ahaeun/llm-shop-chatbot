"""
매일 정해진 시각에 crawl_site.py를 자동으로 실행하게 예약하는 예제 (macOS 전용)

macOS에 들어 있는 launchd라는 예약 실행 기능을 쓴다.
예약 내용은 ~/Library/LaunchAgents 폴더의 설정 파일(.plist) 하나에 적힌다.
그 시각에 맥이 잠자기 중이었다면, 깨어날 때 한 번 실행한다. 꺼져 있었다면 그날은 건너뛴다.

크롤링이 끝나면 켜져 있는 챗봇도 다음 질문부터 새 내용을 쓴다 (webpages_rag_chroma.py의 search_latest).
크롤링에는 임베딩이 필요하므로 그 시각에 Ollama 앱이 켜져 있어야 한다.

실행:
    python -m rag.daily_crawl on           # 매일 06:00에 실행하도록 예약
    python -m rag.daily_crawl on 21:30     # 시각을 정해서 예약
    python -m rag.daily_crawl run          # 예약한 방식 그대로 지금 한 번 실행해 보기
    python -m rag.daily_crawl status       # 예약 상태와 마지막 기록 보기
    python -m rag.daily_crawl off          # 예약 끄기
"""

import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
NAME = "com.llm-study.daily-crawl"  # 예약 이름. 다른 예약과 겹치지 않게 붙인 이름
PLIST = Path.home() / "Library/LaunchAgents" / f"{NAME}.plist"
LOG = ROOT / "logs" / "crawl.log"   # 크롤링 결과와 오류가 쌓이는 파일
TARGET = f"gui/{os.getuid()}/{NAME}"  # launchctl에서 이 예약을 가리키는 이름


def launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def turn_on(at: str) -> None:
    hour, minute = (int(x) for x in at.split(":"))
    LOG.parent.mkdir(exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    settings = {
        "Label": NAME,
        # 실행할 명령: 프로젝트 맨 위 폴더에서 python -m rag.crawl_site (-u: 기록을 바로바로 파일에 쓴다)
        "ProgramArguments": [str(ROOT / ".venv/bin/python"), "-u", "-m", "rag.crawl_site"],
        "WorkingDirectory": str(ROOT),
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},  # 매일 이 시각
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
    }
    launchctl("bootout", TARGET)  # 이미 예약되어 있으면 지우고 새로 등록한다
    PLIST.write_bytes(plistlib.dumps(settings))
    result = launchctl("bootstrap", f"gui/{os.getuid()}", str(PLIST))
    if result.returncode != 0:
        sys.exit(f"예약하지 못했습니다: {result.stderr.strip()}")
    print(f"매일 {hour:02d}:{minute:02d}에 크롤링합니다. 기록: {LOG}")


def turn_off() -> None:
    launchctl("bootout", TARGET)
    PLIST.unlink(missing_ok=True)
    print("예약을 껐습니다.")


def run_now() -> None:
    if launchctl("print", TARGET).returncode != 0:
        sys.exit("예약되어 있지 않습니다. 먼저 python -m rag.daily_crawl on을 실행하세요.")
    size = LOG.stat().st_size if LOG.exists() else 0
    launchctl("kickstart", TARGET)  # 예약 시각을 기다리지 않고 지금 실행
    print("실행했습니다. 끝날 때까지 기다립니다...")
    time.sleep(2)
    while "state = running" in launchctl("print", TARGET).stdout:
        time.sleep(1)
    with LOG.open() as f:
        f.seek(size)
        print(f.read().rstrip())


def status() -> None:
    if launchctl("print", TARGET).returncode != 0:
        print("예약되어 있지 않습니다.")
        return
    at = plistlib.loads(PLIST.read_bytes())["StartCalendarInterval"]
    print(f"매일 {at['Hour']:02d}:{at['Minute']:02d}에 크롤링하도록 예약되어 있습니다.")
    if LOG.exists():
        print(f"\n마지막 기록 ({LOG}):")
        print("\n".join(LOG.read_text().splitlines()[-10:]))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "on":
        turn_on(sys.argv[2] if len(sys.argv) > 2 else "06:00")
    elif command == "off":
        turn_off()
    elif command == "run":
        run_now()
    elif command == "status":
        status()
    else:
        sys.exit("사용법: python -m rag.daily_crawl on [시각] | run | status | off")
