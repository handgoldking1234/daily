import requests,re
from bs4 import BeautifulSoup
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
for u in ["https://www.contestkorea.com/sub/view.php?int_gbn=1&Txt_bcode=031210001&str_no=202611200009","https://www.contestkorea.com/sub/view.php?int_gbn=1&Txt_bcode=030610001&str_no=202612040053","https://thinkyou.co.kr/contest/68333/","https://thinkyou.co.kr/contest/68086/"]:
    print("\n=====",u)
    s=BeautifulSoup(requests.get(u,headers=UA,timeout=25).text,"html.parser")
    for el in s.find_all(string=re.compile("상금|시상")):
        p=el.parent
        if p.name in ("script","title","option","style") or p.find_parent("form"): continue
        q=p.parent or p
        print(p.name,p.get("class"),"<",q.name,q.get("class"),">",re.sub(r"\s+"," ",q.get_text(" ",strip=True))[:220])
