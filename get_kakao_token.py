"""카카오 리프레시 토큰을 한 번 발급받는 도우미 (내 컴퓨터에서 1회 실행).

python get_kakao_token.py
"""
import requests, webbrowser

key = input("REST API 키: ").strip()
secret = input("Client Secret (안 켰으면 그냥 엔터): ").strip()
redirect = "https://localhost"
url = (f"https://kauth.kakao.com/oauth/authorize?client_id={key}"
       f"&redirect_uri={redirect}&response_type=code&scope=talk_message")
print("\n브라우저에서 로그인·동의 후, 주소창이 https://localhost/?code=XXXX 로 바뀌면 code 뒤의 값을 복사하세요.")
print(url)
try:
    webbrowser.open(url)
except Exception:
    pass
code = input("\ncode 값: ").strip()
data = {"grant_type": "authorization_code", "client_id": key, "redirect_uri": redirect, "code": code}
if secret:
    data["client_secret"] = secret
r = requests.post("https://kauth.kakao.com/oauth/token", data=data, timeout=20)
j = r.json()
if "refresh_token" not in j:
    print("실패:", j)
else:
    print("\n이 값을 GitHub Secrets의 KAKAO_REFRESH_TOKEN 에 넣으세요:\n")
    print(j["refresh_token"])
