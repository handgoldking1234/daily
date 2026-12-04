import requests,re,sys,json
from bs4 import BeautifulSoup
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
for u in open('tools/urls.txt').read().split():
    print("\n=====",u)
    t=requests.get(u,headers=UA,timeout=25).text
    s=BeautifulSoup(t,"html.parser")
    for kw in ["총상금","시상금","상금","시상규모","시상내역"]:
        for el in s.find_all(string=re.compile(kw))[:3]:
            p=el.parent;
            for _ in range(2):
                if p.parent: p=p.parent
            print(kw,"::",re.sub(r"\s+"," ",str(p))[:500])
        if s.find(string=re.compile(kw)): break
    if "__NEXT_DATA__" in t:
        m=re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',t,re.S)
        txt=m.group(1);
        for k in re.findall(r'"([a-zA-Z]*(?:[Pp]rize|[Rr]eward|[Bb]enefit)[a-zA-Z]*)":("[^"]{0,120}"|\d+|null)',txt)[:15]: print("NEXT",k)
