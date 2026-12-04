import requests,re,collections,sys
from bs4 import BeautifulSoup
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
URLS=sys.argv[1:] or [
"https://www.contestkorea.com/sub/list.php?int_gbn=1",
"https://www.thinkcontest.com/thinkgood/user/contest/index.do",
"https://www.all-con.co.kr/list/contest/1/1",
"https://thinkyou.co.kr/contest/",
"https://linkareer.com/list/contest",
"https://www.campuspick.com/contest",
"https://www.detizen.com/contest/",
"https://www.wevity.com/?c=find&s=1&gub=1&gp=12",
]
for u in URLS:
    print("\n=====",u)
    try:
        r=requests.get(u,headers=UA,timeout=25)
    except Exception as e:
        print("ERR",e);continue
    t=r.text;print("status",r.status_code,"len",len(t),"final",r.url)
    s=BeautifulSoup(t,"html.parser")
    print("title",s.title.get_text(strip=True) if s.title else "")
    c=collections.Counter();ex={}
    for a in s.find_all("a",href=True):
        h=a["href"];k=re.sub(r"\d+","N",h.split("#")[0])[:70]
        c[k]+=1
        if k not in ex: ex[k]=(h,a.get_text(" ",strip=True)[:50])
    for k,n in c.most_common(12): print(f"{n:3} {ex[k][0][:90]} | {ex[k][1]}")
    for m in re.findall(r'(?:fetch|ajax|url)\s*[:(]\s*["\']([^"\']{5,120})',t)[:8]: print("api?",m)
    if "__NEXT_DATA__" in t: print("NEXT_DATA present")
    # first listing-like snippet
    i=t.find("D-");print("snippet",re.sub(r"\s+"," ",t[max(0,i-400):i+200]) if i>0 else "")
