import { useEffect, useState } from "react";
import { errorMessage, getHealth, type Health } from "./api";

type Platform = "ios" | "android" | "other";

function detectPlatform(): Platform {
  const ua = navigator.userAgent;
  if (/iPhone|iPad|iPod/.test(ua)) return "ios";
  if (/Android/.test(ua)) return "android";
  return "other";
}

function isStandalone(): boolean {
  const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return iosStandalone || window.matchMedia("(display-mode: standalone)").matches;
}

type Check = { label: string; ok: boolean | null; detail?: string };

export default function EnvCard() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [swReady, setSwReady] = useState<boolean | null>(null);
  const standalone = isStandalone();

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch((err: unknown) => setHealthError(errorMessage(err)));

    if (!("serviceWorker" in navigator)) {
      setSwReady(false);
      return;
    }
    let done = false;
    navigator.serviceWorker.ready.then(() => {
      done = true;
      setSwReady(true);
    });
    const timer = window.setTimeout(() => {
      if (!done) setSwReady(false);
    }, 8000);
    return () => window.clearTimeout(timer);
  }, []);

  const checks: Check[] = [
    {
      label: "맥미니 서버 연결",
      ok: health ? health.status === "ok" : healthError ? false : null,
      detail: health ? `v${health.version}` : (healthError ?? "확인 중"),
    },
    { label: "HTTPS 보안 연결", ok: window.isSecureContext },
    {
      label: "홈 화면 앱으로 실행",
      ok: standalone,
      detail: standalone ? undefined : "아래 안내대로 설치",
    },
    { label: "오프라인 준비 (서비스 워커)", ok: swReady },
    { label: "카메라·마이크 사용 가능", ok: Boolean(navigator.mediaDevices?.getUserMedia) },
    { label: "녹음 기능 (MediaRecorder)", ok: typeof MediaRecorder !== "undefined" },
  ];

  return (
    <section className="card">
      <h2>환경 점검</h2>
      <ul className="checks">
        {checks.map((c) => (
          <li key={c.label}>
            <span className={`dot ${c.ok === null ? "wait" : c.ok ? "ok" : "no"}`} aria-hidden="true" />
            <span>{c.label}</span>
            {c.detail && <small>· {c.detail}</small>}
          </li>
        ))}
      </ul>
      {!standalone && <InstallHint platform={detectPlatform()} />}
    </section>
  );
}

function InstallHint({ platform }: { platform: Platform }) {
  if (platform === "ios") {
    return (
      <p className="hint">
        Safari 아래쪽 <b>공유 버튼</b> → <b>홈 화면에 추가</b>를 누른 뒤, 홈 화면의 <b>와인일기</b> 아이콘으로 다시 열어 주세요.
      </p>
    );
  }
  if (platform === "android") {
    return (
      <p className="hint">
        Chrome 오른쪽 위 <b>⋮ 메뉴</b> → <b>앱 설치</b>(또는 홈 화면에 추가) 후, 설치된 <b>와인일기</b>로 다시 열어 주세요.
      </p>
    );
  }
  return <p className="hint">폰에서 이 주소를 열고 홈 화면에 추가해 주세요.</p>;
}
