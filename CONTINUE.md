# 모바일 Cursor / 다른 PC에서 이어가기

이 프로젝트의 기준 원격은 GitHub입니다.

- 저장소: https://github.com/Teo-KT/church-manager
- 웹 매뉴얼: https://teo-kt.github.io/church-manager/
- 로컬(PC): `Research_Cowork/_개인/재정/배포/github/church-manager`

## 모바일 Cursor

1. Cursor 모바일에서 **GitHub 저장소 `Teo-KT/church-manager`** 를 연다.
2. 이 대화의 맥락은 저장소 + 아래 메모를 보면 이어진다.
3. 포터블 zip은 Releases의 `church-manager-windows-portable.zip` (Python 3.8, Win7+).

## 최근 작업 (2026-10-04)

- Win7 호환: 포터블 Python을 **3.8.10 win32** 로 교체, Flask 3.0 핀
- `실행.bat`이 Win7에서 `--browser` 모드 사용
- 실교회 데이터는 GitHub에 없음 (로컬만)

## 수정 후

```
git add -A
git commit -m "메시지"
git push
```

매뉴얼을 고치면 `사용매뉴얼.html`과 `docs/index.html`을 같이 맞출 것.
