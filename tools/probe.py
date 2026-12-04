import requests,re,json
from bs4 import BeautifulSoup
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36","Accept-Language":"ko-KR,ko;q=0.9"}
def show(u,pat,up=("li","tr")):
    print("\n=====",u)
    t=requests.get(u,headers=UA,timeout=25).text;s=BeautifulSoup(t,"html.parser")
    links=[a for a in s.find_all("a",href=True) if re.search(pat,a["href"])]
    print("links",len(links))
    for a in links[3:5]:
        el=a
        for _ in range(6):
            if el.parent is None: break
            el=el.parent
            if el.name in up: break
        print(re.sub(r"\s+"," ",str(el))[:1800]);print("--")
    pg=[a["href"] for a in s.find_all("a",href=True) if re.search(r"page=|pg=|[?&]p=",a["href"])][:6];print("paging",pg)
    return t
show("https://www.contestkorea.com/sub/list.php?int_gbn=1",r"view\.php\?int_gbn=1")
show("https://thinkyou.co.kr/contest/",r"^/contest/\d+/")
show("https://www.campuspick.com/contest",r"/contest/view\?id=",("a",))
t=requests.get("https://linkareer.com/list/contest",headers=UA,timeout=25).text
m=re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',t,re.S)
d=json.loads(m.group(1));
def walk(o,path,depth=0):
    if depth>7: return
    if isinstance(o,dict):
        for k,v in o.items():
            if isinstance(v,list) and v and isinstance(v[0],dict) and ("title" in v[0] or "node" in v[0]):
                print("LIST",path+"/"+k,len(v),json.dumps(v[0],ensure_ascii=False)[:900])
            walk(v,path+"/"+k,depth+1)
    elif isinstance(o,list):
        for i,v in enumerate(o[:3]): walk(v,path+f"[{i}]",depth+1)
walk(d,"")
ks=[k for k in d.get("props",{}).get("pageProps",{}).keys()];print("pageProps keys",ks)
ap=d["props"]["pageProps"].get("__APOLLO_STATE__") or d["props"].get("apolloState") or {}
acts=[v for k,v in ap.items() if k.startswith("Activity:")]
print("apollo activities",len(acts)); 
if acts: print(json.dumps(acts[0],ensure_ascii=False)[:1500])
