"""매일공모 — 공모전 매일 수집 + 이메일/카카오톡(나에게 보내기) 알림.

실행: python main.py            (수집 + 발송)
      python main.py --dry-run  (발송 없이 결과만 출력)
필요 환경변수(없으면 해당 채널은 건너뜀):
  GMAIL_USER, GMAIL_APP_PASSWORD, MAIL_TO
  KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN, (선택) KAKAO_CLIENT_SECRET
"""
import json, os, re, sys, smtplib, html, time
from datetime import datetime, timedelta, timezone, date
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
def get(url):
    try:
        r = requests.get(url, headers=UA, timeout=25)
        r.raise_for_status()
        time.sleep(1.2)  # 사이트에 부담 주지 않게 천천히
        return r.text
    except Exception as e:
        print(f"[경고] {url} 읽기 실패: {e}")
        return ""


def dday_of(text):
    m = re.search(r"D-(\d+)|D-day|D-Day|오늘\s*마감", text or "")
    if not m:
        return None
    return int(m.group(1)) if m.group(1) else 0


def fetch_wevity(pages):
    items = {}
    for p in range(1, pages + 1):
        items.update(parse_wevity(get(f"{WEVITY}?c=find&s=1&gub=1&gp={p}")))
    return list(items.values())


def fetch_wevity_character(pages):
    """위비티 '디자인/캐릭터/웹툰' 분야만 더 깊이 읽는다(전체 목록 20쪽 뒤에 있는 공고 보충)."""
    items = {}
    for p in range(1, pages + 1):
        got = parse_wevity(get(f"{WEVITY}?c=find&s=1&gub=1&cidx=5&gp={p}"))
        if not got:
            break
        items.update(got)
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
        field = re.search(r"분야\s*:\s*([^\s].*?)(?=\s+D[-+]|$)", row)
        organ = li.select_one(".organ")
        ix = m.group(1)
        out[ix] = {"id": f"wevity:{ix}", "title": title,
                   "field": field.group(1).strip() if field else "",
                   "host": organ.get_text(" ", strip=True) if organ else "",
                   "dday": dday_of(row), "target": "",
                   "url": f"{WEVITY}?c=find&s=1&gub=1&gbn=viewok&ix={ix}", "source": "위비티"}
    return out


def fetch_contestkorea(pages):
    out = {}
    for p in range(1, pages + 1):
        soup = BeautifulSoup(get(f"https://www.contestkorea.com/sub/list.php?int_gbn=1&displayrow=60&page={p}"), "html.parser")
        for li in soup.select("li"):
            a = li.select_one('.title a[href*="str_no="]')
            if not a:
                continue
            no = re.search(r"str_no=(\d+)", a["href"]).group(1)
            t = li.select_one(".txt")
            host = li.select_one(".host .icon_1")
            tgt = li.select_one(".host .icon_2")
            cat = li.select_one(".category")
            day = li.select_one(".d-day .day")
            clean = lambda x: re.sub(r"^\s*(주최|대상)\s*\.\s*", "", x.get_text(" ", strip=True)) if x else ""
            out[no] = {"id": f"ck:{no}", "title": (t or a).get_text(" ", strip=True),
                       "field": cat.get_text(strip=True) if cat else "", "host": clean(host),
                       "dday": dday_of(day.get_text() if day else ""), "target": clean(tgt).replace(" ▶", ""),
                       "url": "https://www.contestkorea.com/sub/view.php?" + a["href"].split("?", 1)[1],
                       "source": "콘테스트코리아"}
    return list(out.values())


def fetch_thinkyou(pages):
    out = {}
    for p in range(1, pages + 1):
        soup = BeautifulSoup(get(f"https://thinkyou.co.kr/contest/?page={p}&pagesize=45"), "html.parser")
        for tr in soup.select("div.tr"):
            a = tr.select_one('.title a[href^="/contest/"]')
            if not a:
                continue
            no = re.search(r"/contest/(\d+)/", a["href"])
            if not no:
                continue
            h = tr.select_one("h3")
            dd = tr.select_one("dd")
            st = tr.select_one(".statNew")
            out[no.group(1)] = {"id": f"ty:{no.group(1)}", "title": (h or a).get_text(" ", strip=True),
                                "field": "", "host": re.sub(r"^주최\s*:\s*", "", dd.get_text(" ", strip=True)) if dd else "",
                                "dday": dday_of(st.get_text(" ") if st else ""), "target": "",
                                "url": f"https://thinkyou.co.kr/contest/{no.group(1)}/", "source": "씽유"}
    return list(out.values())


def fetch_linkareer(pages):
    out = {}
    now_ms = time.time() * 1000
    for p in range(1, pages + 1):
        t = get(f"https://linkareer.com/list/contest?page={p}")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
        if not m:
            continue
        try:
            ap = json.loads(m.group(1))["props"]["pageProps"].get("__APOLLO_STATE__", {})
        except Exception:
            continue
        for k, v in ap.items():
            if not k.startswith("Activity:") or v.get("activityTypeID") not in (3, None):
                continue
            close = v.get("recruitCloseAt")
            dd = None if not close else int((close - now_ms) // 86400000)
            if dd is not None and dd < 0:
                continue
            out[v["id"]] = {"id": f"lk:{v['id']}", "title": v.get("title", ""), "field": "",
                            "host": v.get("organizationName") or "", "dday": dd, "target": "",
                            "url": f"https://linkareer.com/activity/{v['id']}", "source": "링커리어"}
    return list(out.values())


def norm(t):
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|20\d\d년?|제\s*\d+\s*회", "", t)
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t).lower()


def collect(cfg):
    pg = cfg.get("pages", {})
    sources = [("위비티", fetch_wevity, pg.get("wevity", 20)),
               ("위비티 캐릭터", fetch_wevity_character, pg.get("wevity_character", 0)),
               ("콘테스트코리아", fetch_contestkorea, pg.get("contestkorea", 4)),
               ("씽유", fetch_thinkyou, pg.get("thinkyou", 3)),
               ("링커리어", fetch_linkareer, pg.get("linkareer", 4))]
    merged = {}
    for name, fn, n in sources:
        try:
            got = fn(n)
        except Exception as e:
            print(f"[경고] {name} 수집 실패: {e}")
            got = []
        print(f"  {name}: {len(got)}건")
        for it in got:
            if not it["title"]:
                continue
            k = norm(it["title"])
            if k in merged:  # 같은 공고 → 출처만 합치고 빈 정보 채우기
                m = merged[k]
                m["sources"].append(it["source"])
                for f in ("field", "host", "target"):
                    m[f] = m[f] or it[f]
                if m["dday"] is None:
                    m["dday"] = it["dday"]
                m.setdefault("alt_ids", []).append(it["id"])
            else:
                it["sources"] = [it["source"]]
                merged[k] = it
    return list(merged.values())


# ---------- 상금 (상세 페이지, 한 번 읽은 건 data/details.json 에 저장) ----------
DETAILS = ROOT / "data" / "details.json"


def money_list(text):
    """문자열 속 금액들을 만원 단위 숫자로."""
    out = []
    t = text.replace(" ", "")
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)(억|천만|백만|만)?원", t):
        n = float(m.group(1).replace(",", ""))
        unit = m.group(2)
        v = n * 10000 if unit == "억" else n * 1000 if unit == "천만" else n * 100 if unit == "백만" else n if unit == "만" else n / 10000
        if v >= 1:
            out.append(int(v))
    for m in re.finditer(r"(\d+)억(\d+)?(천)?만?", t):  # "1억5천만" 같은 표기
        v = int(m.group(1)) * 10000 + (int(m.group(2)) * (1000 if m.group(3) else 1) if m.group(2) else 0)
        out.append(v)
    return out


def won(v):
    if v >= 10000:
        e, r = divmod(v, 10000)
        return f"{e}억" + (f" {r:,}만원" if r else "원")
    return f"{v:,}만원"


def summarize(text, total_hint=None):
    text = re.sub(r"\s+", " ", text or "")
    if total_hint:
        return f"총상금 {won(total_hint)}", total_hint
    m = re.search(r"총\s*상금(.{0,24})", text)
    if m:
        seg = re.split(r"[/)\]|·]", m.group(1))[0]
        vals = money_list(seg)
        if vals:
            v = max(vals)
            return f"총상금 {won(v)}", v
    vals = money_list(text)
    if vals:
        v = max(vals)
        return f"최고 {won(v)}", v
    if re.search(r"상품|상장|상패|기념품|상품권|이용권", text):
        return "상품·상장", 0
    return "", 0


ANN_KEY = re.compile(r"(결과|수상작?|수상자|당선작?|당선자|입상작?|최종|심사\s*결과|시상식)\s*(발표|공지|공개|안내|선정)?\s*(일정|일)?\s*[:：]?")
DATE_Y = re.compile(r"(20\d\d)\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})")
DATE_M = re.compile(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일")


def find_ann(text):
    """상세 페이지 글에서 결과 발표일(YYYY-MM-DD)을 찾는다. 못 찾으면 빈 문자열."""
    text = re.sub(r"\s+", " ", text or "")
    today = datetime.now(KST).date()
    for m in ANN_KEY.finditer(text):
        if not (m.group(2) or m.group(1) in ("시상식",)):
            continue
        seg = text[m.end():m.end() + 45]
        cut = re.search(r"(접수|마감|제출|모집)", seg)
        if cut and cut.start() < 4:
            continue
        y = DATE_Y.search(seg)
        try:
            if y:
                d = date(int(y.group(1)), int(y.group(2)), int(y.group(3)))
            else:
                mm = DATE_M.search(seg)
                if not mm:
                    continue
                d = date(today.year, int(mm.group(1)), int(mm.group(2)))
                if d < today - timedelta(days=90):
                    d = date(today.year + 1, d.month, d.day)
        except ValueError:
            continue
        if today - timedelta(days=200) <= d <= today + timedelta(days=400):
            return d.isoformat()
    return ""


AI_OK = re.compile(r"(AI|인공지능|생성형)[^.。\n]{0,40}(활용|사용|제작)[^.。\n]{0,12}(가능|허용|인정|권장|필수|우대)|AI\s*(부문|분야|영상|창작|활용작)")
AI_NO = re.compile(r"(AI|인공지능|생성형)[^.。\n]{0,40}(활용|사용|제작|생성)[^.。\n]{0,14}(금지|불가|제외|제한|실격|결격|불허|안\s*됨|할 수 없)")
TG_KEY = re.compile(r"(응모|참가|참여|지원|공모)\s*(대상|자격)\s*[:：]?\s*")


def find_ai(text):
    """공고 글에서 AI 활용 규정을 찾는다. ok=가능, no=금지, ""=언급 없음."""
    text = re.sub(r"\s+", " ", text or "")
    if AI_NO.search(text):
        return "no"
    return "ok" if AI_OK.search(text) else ""


def find_target(text):
    """공고 글에서 응모 대상 문구를 60자까지 가져온다."""
    text = re.sub(r"\s+", " ", text or "")
    m = TG_KEY.search(text)
    return text[m.end():m.end() + 60].strip() if m else ""


def fetch_detail(it):
    iid, url = it["id"], it["url"]
    t = get(url)
    if not t:
        return None
    text = BeautifulSoup(t, "html.parser").get_text(" ") if not iid.startswith("lk:") else re.sub(r"<[^>]+>|\\n", " ", t)
    r = _prize(iid, t)
    return (r[0], r[1], find_ann(text), find_ai(text), find_target(text))


def _prize(iid, t):
    if iid.startswith("lk:"):
        m = re.search(r'"tenThousandUnitOfReward":\s*(\d+)', t)
        return summarize("", int(m.group(1)) if m and int(m.group(1)) > 0 else None) if m else ("", 0)
    soup = BeautifulSoup(t, "html.parser")
    if iid.startswith("wevity:"):
        info = {}
        for li in soup.select(".cd-info-list li"):
            tit = li.select_one(".tit")
            if tit:
                info[tit.get_text(strip=True).replace(" ", "")] = li.get_text(" ", strip=True).replace(tit.get_text(strip=True), "", 1).strip()
        first = money_list(info.get("1등상금", ""))
        if first:
            return f"1등 {won(first[0])}", first[0]
        tot = info.get("총상금", "").strip()
        if tot and money_list(tot):
            return f"총상금 {tot.replace('이하', ' 이하').replace('이상', ' 이상')}", max(money_list(tot))
        return ("", 0)
    if iid.startswith("ck:"):
        th = soup.find("th", string=re.compile("시상"))
        td = th.find_next_sibling("td") if th else None
        return summarize(td.get_text(" ", strip=True) if td else "")
    if iid.startswith("ty:"):
        dt = soup.find("dt", string=re.compile("시상"))
        dd = dt.find_next_sibling("dd") if dt else None
        return summarize(dd.get_text(" ", strip=True) if dd else "")
    return ("", 0)


def enrich(items, cfg, limit=450):
    cache = json.loads(DETAILS.read_text(encoding="utf-8")) if DETAILS.exists() else {}
    allcfg = json.loads(json.dumps(cfg))
    for c in allcfg["categories"].values():
        c["on"] = True
    todo = [i for i in items if classify(i, allcfg) and i["id"] not in cache]
    # 발표일을 아직 안 읽은 예전 공고는 한 번에 150건씩 다시 읽는다
    old = [i for i in items if classify(i, allcfg) and i["id"] in cache and "ai" not in cache[i["id"]]][:150]
    todo += old
    print(f"[상세] 새로 읽을 페이지 {len(todo)}건 (AI 규정·대상 보충 {len(old)}건, 한 번에 최대 {limit}건)")
    for it in todo[:limit]:
        try:
            r = fetch_detail(it)
        except Exception as e:
            print(f"[경고] 상세 실패 {it['url']}: {e}")
            r = None
        if r is not None:
            cache[it["id"]] = {"prize": r[0], "val": r[1], "ann": r[2], "ai": r[3], "tg": r[4]}
    for it in items:
        d = cache.get(it["id"], {})
        it["prize"], it["prize_val"], it["ann"] = d.get("prize", ""), d.get("val", 0), d.get("ann", "")
        it["ai"] = d.get("ai", "")
        if it["ai"] == "no" and re.search(r"AI|인공지능", it.get("title", "")):
            it["ai"] = "ok"  # AI 공모전의 '일부 제한' 문구를 금지로 잘못 읽지 않게
        tg = d.get("tg", "")
        if re.search(r"로그인|회원|참여 신규|HOT", tg):
            tg = ""  # 사이트 메뉴 글자가 섞인 경우는 버린다
        it["target"] = re.sub(r"\s+", " ", it.get("target") or "").strip() or tg
    DETAILS.parent.mkdir(exist_ok=True)
    DETAILS.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")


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
    picked = []
    for it in items:
        cats = classify(it, cfg)
        if not cats:
            continue
        it["cats"] = cats
        is_new = it["id"] not in seen and not any(x in seen for x in it.get("alt_ids", []))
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
        f'<br><span style="color:#6b6a66;font-size:13px">{html.escape(" · ".join(p["cats"]))} | {html.escape(p["host"])}{" | " + html.escape(p.get("prize", "")) if p.get("prize") else ""} | {html.escape("/".join(p["sources"]))}</span></td></tr>'
        for p in picked)
    body = (f'<div style="font-family:sans-serif;max-width:640px"><h2>매일공모 {today}</h2>'
            f'<p>새 공고 {sum(p["new"] for p in picked)}건 · 마감 임박 포함 총 {len(picked)}건</p>'
            f'<table style="border-collapse:collapse;width:100%">{rows}</table>'
            f'<p style="color:#999;font-size:12px">출처: 위비티·콘테스트코리아·씽유·링커리어 · 참가 자격·AI 허용 여부는 원문에서 꼭 확인하세요.</p></div>')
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
    lines = [f"{dlabel(p['dday'])} {'🆕' if p['new'] else ''}{p['title']}{' (' + p['prize'] + ')' if p.get('prize') else ''}" for p in picked]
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
# ---------- 마감된 공고 보관 (목록에서 사라졌거나 마감일이 지난 공고를 따로 모아 둔다) ----------
CLOSED_KEEP_DAYS = 45


def split_closed(out, day):
    """오늘 목록(out)을 접수 중과 마감으로 나누고, 어제까지 있다가 사라진 공고도 마감으로 옮긴다."""
    from datetime import date, timedelta
    today = date.fromisoformat(day)
    path = ROOT / "public" / "contests.json"
    prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    closed = {c["id"]: c for c in prev.get("closed", [])}
    open_now = [o for o in out if o["dday"] is None or o["dday"] >= 0]
    ids = {o["id"] for o in open_now}
    titles = {norm(o["title"]) for o in open_now}
    try:
        pday = date.fromisoformat(str(prev.get("date")))
    except ValueError:
        pday = today
    gone = [(o, pday) for o in prev.get("items", []) if o["id"] not in ids and norm(o["title"]) not in titles]
    gone += [(o, today) for o in out if o["dday"] is not None and o["dday"] < 0]
    for o, base in gone:
        end = base + timedelta(days=o["dday"]) if o.get("dday") is not None else today - timedelta(days=1)
        if end >= today:  # 마감일 전에 원문 사이트에서 내려간 공고
            end = today - timedelta(days=1)
        c = {k: o.get(k) for k in ("id", "title", "field", "host", "url", "sources", "target", "cats", "prize", "prize_val", "ann", "ai")}
        c["end"] = end.isoformat()
        closed.setdefault(o["id"], c)
    limit = (today - timedelta(days=CLOSED_KEEP_DAYS)).isoformat()
    rows = [c for c in closed.values() if c["id"] not in ids and norm(c["title"]) not in titles and c["end"] >= limit]
    rows.sort(key=lambda c: c["end"], reverse=True)
    return open_now, rows


def write_site(items, cfg, seen, today):
    """관심 카테고리와 상관없이 6개 분야 전부를 웹앱에 싣는다."""
    allcfg = json.loads(json.dumps(cfg))
    for c in allcfg["categories"].values():
        c["on"] = True
    rows = select(items, {**allcfg, "only_new": False}, seen)
    fs_path = ROOT / "data" / "first_seen.json"
    fs = json.loads(fs_path.read_text()) if fs_path.exists() else {}
    day = today.replace(".", "-")
    for p in rows:
        fs.setdefault(p["id"], day)
        p["new"] = fs[p["id"]] == day  # 오늘 처음 본 공고만 NEW
        p["first"] = fs[p["id"]]
    fs_path.parent.mkdir(exist_ok=True)
    fs_path.write_text(json.dumps(fs, ensure_ascii=False, indent=0), encoding="utf-8")
    out = [{k: p[k] for k in ("id", "title", "field", "host", "dday", "url", "sources", "target", "cats", "new", "first", "prize", "prize_val", "ann", "ai")} for p in rows]
    out, closed = split_closed(out, day)
    (ROOT / "public").mkdir(exist_ok=True)
    (ROOT / "public" / "contests.json").write_text(
        json.dumps({"date": day, "updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "source": "위비티·콘테스트코리아·씽유·링커리어", "items": out, "closed": closed}, ensure_ascii=False, indent=0),
        encoding="utf-8")
    print(f"[웹] public/contests.json 접수 중 {len(out)}건 · 마감 {len(closed)}건 저장")
    write_seo(out, day, datetime.now(KST).strftime("%Y-%m-%d %H:%M"))


# ---------- 검색엔진용 정적 페이지 (네이버·구글이 읽을 수 있는 HTML 목록 + 사이트맵) ----------
SITE = "https://gongmo.iux.kr"


def write_seo(out, day, updated):
    esc = html.escape
    cats = ["AI", "로고·디자인", "제안서·기획", "소설·문학", "영상", "영화제"]
    open_items = [o for o in out if o["dday"] is None or o["dday"] >= 0]
    sec = []
    for c in cats:
        rows = sorted([o for o in open_items if c in o["cats"]], key=lambda o: 999 if o["dday"] is None else o["dday"])
        if not rows:
            continue
        li = "".join(
            f'<li><a href="{esc(o["url"])}" rel="nofollow noopener" target="_blank">{esc(o["title"])}</a>'
            f'<span>{esc(o["host"] or "주최 미상")} · {"D-day" if o["dday"] == 0 else ("일정 확인" if o["dday"] is None else "D-" + str(o["dday"]))}'
            f'{" · " + esc(o["prize"]) if o.get("prize") else ""}</span></li>' for o in rows)
        sec.append(f'<section><h2>{esc(c)} 공모전 <small>{len(rows)}건</small></h2><ul>{li}</ul></section>')
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{day} 공모전 전체 목록 - AI·로고·제안서·소설·영상·영화제 | 매일공모</title>
<meta name="description" content="{day} 기준 접수 중인 공모전 {len(open_items)}건. AI, 로고·디자인, 제안서·기획, 소설·문학, 영상, 영화제 분야별 마감일과 상금 정리.">
<link rel="canonical" href="{SITE}/all.html"><meta property="og:title" content="{day} 공모전 전체 목록 | 매일공모">
<meta property="og:image" content="{SITE}/og.png"><meta property="og:url" content="{SITE}/all.html">
<style>body{{margin:0;font:16px/1.6 "Noto Sans KR",system-ui,sans-serif;color:#212124}}main{{max-width:760px;margin:0 auto;padding:20px 16px 60px}}
h1{{font-size:26px;line-height:1.3}}h2{{font-size:19px;margin:28px 0 6px;border-bottom:2px solid #212124;padding-bottom:6px}}h2 small{{color:#868b94;font-weight:400;font-size:14px}}
ul{{list-style:none;padding:0;margin:0}}li{{padding:10px 0;border-bottom:1px solid #eaebee}}li a{{color:#212124;text-decoration:none;font-weight:500}}
li span{{display:block;color:#868b94;font-size:13px}}.top{{display:inline-block;margin:6px 0 10px;background:#212124;color:#fff;border-radius:6px;padding:8px 14px;text-decoration:none}}</style></head>
<body><main><a class="top" href="/">매일공모 앱으로 보기</a>
<h1>{day} 접수 중인 공모전 전체 목록</h1>
<p>위비티·콘테스트코리아·씽유·링커리어에 올라온 공모전을 매일 아침 모아 분야별로 정리했어요. 업데이트 {esc(updated)}. 참가 자격과 제출 규격은 각 공고 원문에서 확인하세요.</p>
{''.join(sec)}
</main></body></html>"""
    (ROOT / "public" / "all.html").write_text(page, encoding="utf-8")
    (ROOT / "public" / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'<url><loc>{SITE}/</loc><lastmod>{day}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>\n'
        f'<url><loc>{SITE}/all.html</loc><lastmod>{day}</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>\n</urlset>\n',
        encoding="utf-8")


# ---------- 실행 ----------
def main():
    dry = "--dry-run" in sys.argv
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    seen = set(json.loads(SEEN.read_text())) if SEEN.exists() else set()
    first_run = not seen
    items = collect(cfg)
    print(f"수집 {len(items)}건")
    enrich(items, cfg)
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
        # 하루 여러 번 돌기 때문에, 그날 두 번째 실행부터는 새로 나온 공고만 보낸다
        sent_path = ROOT / "data" / "last_sent.txt"
        if sent_path.exists() and sent_path.read_text().strip() == today:
            picked = [p for p in picked if p["new"]]
        if picked:
            send_email(picked, today)
            send_kakao(picked, today)
            sent_path.parent.mkdir(exist_ok=True)
            sent_path.write_text(today)
    write_site(items, cfg, seen, today)
    if not dry:
        SEEN.parent.mkdir(exist_ok=True)
        SEEN.write_text(json.dumps(sorted(seen | {x for i in items for x in [i["id"], *i.get("alt_ids", [])]}), ensure_ascii=False))


if __name__ == "__main__":
    main()
