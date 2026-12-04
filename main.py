"""매일공모 — 공모전 매일 수집 + 이메일/카카오톡(나에게 보내기) 알림.

실행: python main.py            (수집 + 발송)
      python main.py --dry-run  (발송 없이 결과만 출력)
필요 환경변수(없으면 해당 채널은 건너뜀):
  GMAIL_USER, GMAIL_APP_PASSWORD, MAIL_TO
  KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN, (선택) KAKAO_CLIENT_SECRET
"""
import json, os, re, sys, smtplib, html, time
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
KST = timezone(timedelta(hours=9))
SEEN = ROOT / "data" / "seen.json"
UA = {"User-Agent": "Mozilla/5.0 (daily-contest bot; personal use)"}
WEVITY = "https://www.wevity.com/"


# ---------- 수집 ----------
def fetch_wevity(pages):
    """위비티 공모전 목록(접수중) 페이지를 읽어 공고 목록을 돌려준다."""
    items = {}
    for p in range(1, pages + 1):
        url = f"{WEVITY}?c=find&s=1&gub=1&gp={p}"
        try:
            r = requests.get(url, headers=UA, timeout=20)
            r.raise_for_status()
        except Exception as e:
            print(f"[경고] {url} 읽기 실패: {e}")
            continue
        items.update(parse_wevity(r.text))
        time.sleep(1.5)  # 사이트에 부담 주지 않게 천천히
    return list(items.values())


def parse_wevity(text):
    soup = BeautifulSoup(text, "html.parser")
    out = {}
    for a in soup.select('a[href*="ix="]'):
        m = re.search(r"ix=(\d+)", a.get("href", ""))
        title = a.get_text(" ", strip=True)
        if not m or len(title) < 4 or "gbn=view" not in a["href"]:
            continue
        li = a.find_parent("li") or a.parent
        row = li.get_text(" ", strip=True)
        field = re.search(r"분야\s*:\s*([^\s].*?)(?=\s{1}[^\s/]+\s+D[-+]|\s+D[-+]|$)", row)
        dday = re.search(r"D-(\d+)|D-day|D-Day|오늘마감", row)
        organ = li.select_one(".organ")
        ix = m.group(1)
        out[ix] = {
            "id": f"wevity:{ix}",
            "title": title,
            "field": field.group(1).strip() if field else "",
            "host": organ.get_text(" ", strip=True) if organ else "",
            "dday": (int(dday.group(1)) if dday and dday.group(1) else 0) if dday else None,
            "url": f"{WEVITY}?c=find&s=1&gub=1&gbn=viewok&ix={ix}",
            "source": "위비티",
        }
    return out


# ---------- 분류 ----------
def classify(item, cfg):
    t = item["title"]
    if any(k in t for k in cfg["exclude_keywords"]):
        return []
    cats = []
    for name, c in cfg["categories"].items():
        if not c["on"]:
            continue
        hit_field = any(f and f in item["field"] for f in c["fields"])
        hit_kw = any(re.search(rf"(?<![A-Za-z]){re.escape(k)}(?![A-Za-z])", t) if k.isascii() else k in t
                     for k in c["keywords"])
        if hit_field or hit_kw:
            cats.append(name)
    return cats


def select(items, cfg, seen):
    picked, titles = [], set()
    for it in items:
        key = re.sub(r"\s+", "", it["title"])
        if key in titles:
            continue
        titles.add(key)
        cats = classify(it, cfg)
        if not cats:
            continue
        it["cats"] = cats
        is_new = it["id"] not in seen
        closing = it["dday"] is not None and it["dday"] <= cfg["also_closing_within_days"]
        if (not cfg["only_new"]) or is_new or closing:
            it["new"] = is_new
            picked.append(it)
    picked.sort(key=lambda x: (not x["new"], x["dday"] if x["dday"] is not None else 999))
    return picked


# ---------- 이메일 (Gmail SMTP, 무료) ----------
def dlabel(d):
    return "D-?" if d is None else ("D-day" if d == 0 else f"D-{d}")


NEW_BADGE = ' <span style="background:#ff3b1f;color:#fff;font-size:11px;padding:1px 6px;border-radius:4px">NEW</span>'


def send_email(picked, today):
    user, pw, to = os.getenv("GMAIL_USER"), os.getenv("GMAIL_APP_PASSWORD"), os.getenv("MAIL_TO")
    if not (user and pw and to):
        print("[이메일] 설정 없음 → 건너뜀")
        return
    rows = "".join(
        f'<tr><td style="padding:8px;color:{"#ff3b1f" if (p["dday"] or 0) <= 3 else "#2747ff"};font-weight:700;white-space:nowrap">{dlabel(p["dday"])}</td>'
        f'<td style="padding:8px"><a href="{html.escape(p["url"])}" style="color:#141414;font-weight:700">{html.escape(p["title"])}</a>'
        f'{NEW_BADGE if p["new"] else ""}'
        f'<br><span style="color:#6b6a66;font-size:13px">{html.escape(" · ".join(p["cats"]))} | {html.escape(p["host"])}</span></td></tr>'
        for p in picked)
    body = (f'<div style="font-family:sans-serif;max-width:640px"><h2>매일공모 {today}</h2>'
            f'<p>새 공고 {sum(p["new"] for p in picked)}건 · 마감 임박 포함 총 {len(picked)}건</p>'
            f'<table style="border-collapse:collapse;width:100%">{rows}</table>'
            f'<p style="color:#999;font-size:12px">출처: 위비티 목록 · 참가 자격·AI 허용 여부는 원문에서 꼭 확인하세요.</p></div>')
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[매일공모] {today} 새 공모전 {sum(p['new'] for p in picked)}건"
    msg["From"], msg["To"] = user, to
    msg.attach(MIMEText(body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.sendmail(user, [x.strip() for x in to.split(",")], msg.as_string())
    print(f"[이메일] {to} 발송 완료")


# ---------- 카카오톡 나에게 보내기 (무료, 본인에게만) ----------
def kakao_token():
    data = {"grant_type": "refresh_token", "client_id": os.getenv("KAKAO_REST_KEY"),
            "refresh_token": os.getenv("KAKAO_REFRESH_TOKEN")}
    if os.getenv("KAKAO_CLIENT_SECRET"):
        data["client_secret"] = os.getenv("KAKAO_CLIENT_SECRET")
    r = requests.post("https://kauth.kakao.com/oauth/token", data=data, timeout=20)
    r.raise_for_status()
    j = r.json()
    if "refresh_token" in j:
        print("[카카오] ⚠ 리프레시 토큰이 새로 발급됐어요. GitHub Secrets의 KAKAO_REFRESH_TOKEN을 아래 값으로 바꿔 주세요:")
        print(j["refresh_token"])
    return j["access_token"]


def send_kakao(picked, today):
    if not (os.getenv("KAKAO_REST_KEY") and os.getenv("KAKAO_REFRESH_TOKEN")):
        print("[카카오] 설정 없음 → 건너뜀")
        return
    token = kakao_token()
    lines = [f"{dlabel(p['dday'])} {'🆕' if p['new'] else ''}{p['title']}" for p in picked]
    # 텍스트 템플릿은 200자 제한 → 나눠서 최대 4통
    chunks, cur = [], f"📮 매일공모 {today} ({len(picked)}건)"
    for ln in lines:
        if len(cur) + len(ln) + 1 > 190:
            chunks.append(cur)
            cur = ln[:190]
        else:
            cur += "\n" + ln
    chunks.append(cur)
    for i, text in enumerate(chunks[:4]):
        link = picked[0]["url"] if picked else WEVITY
        tmpl = {"object_type": "text", "text": text,
                "link": {"web_url": link, "mobile_web_url": link}, "button_title": "공고 보기"}
        r = requests.post("https://kapi.kakao.com/v2/api/talk/memo/default/send",
                          headers={"Authorization": f"Bearer {token}"},
                          data={"template_object": json.dumps(tmpl, ensure_ascii=False)}, timeout=20)
        r.raise_for_status()
    if len(chunks) > 4:
        print(f"[카카오] 길어서 4통까지만 보냄 (전체는 이메일 참고)")
    print("[카카오] 나에게 보내기 완료")


# ---------- 웹앱용 데이터 (Vercel이 public/ 을 배포) ----------
def write_site(items, cfg, seen, today):
    """관심 카테고리와 상관없이 6개 분야 전부를 웹앱에 싣는다."""
    allcfg = json.loads(json.dumps(cfg))
    for c in allcfg["categories"].values():
        c["on"] = True
    rows = select(items, {**allcfg, "only_new": False}, seen)
    out = [{k: p[k] for k in ("id", "title", "field", "host", "dday", "url", "source", "cats", "new")} for p in rows]
    (ROOT / "public").mkdir(exist_ok=True)
    (ROOT / "public" / "contests.json").write_text(
        json.dumps({"date": today.replace(".", "-"), "source": "위비티", "items": out}, ensure_ascii=False, indent=0),
        encoding="utf-8")
    print(f"[웹] public/contests.json {len(out)}건 저장")


# ---------- 실행 ----------
def main():
    dry = "--dry-run" in sys.argv
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    seen = set(json.loads(SEEN.read_text())) if SEEN.exists() else set()
    first_run = not seen
    items = fetch_wevity(cfg["pages_to_scan"])
    print(f"수집 {len(items)}건")
    if not items:
        print("[경고] 수집 0건 — 사이트 구조가 바뀌었을 수 있어요.")
        return
    picked = select(items, cfg, seen)
    today = datetime.now(KST).strftime("%Y.%m.%d")
    for p in picked:
        print(dlabel(p["dday"]), "NEW" if p["new"] else "   ", "/".join(p["cats"]), "|", p["title"])
    if not dry and picked:
        if first_run:
            print("첫 실행: 기존 공고를 '본 것'으로 기록만 하고, 마감 임박 건만 보냅니다.")
            picked = [p for p in picked if p["dday"] is not None and p["dday"] <= cfg["also_closing_within_days"]] or picked[:10]
            for p in picked:
                p["new"] = False
        send_email(picked, today)
        send_kakao(picked, today)
    write_site(items, cfg, seen, today)
    if not dry:
        SEEN.parent.mkdir(exist_ok=True)
        SEEN.write_text(json.dumps(sorted(seen | {i["id"] for i in items}), ensure_ascii=False))


if __name__ == "__main__":
    main()
