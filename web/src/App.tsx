import AudioTest from "./AudioTest";
import EnvCard from "./EnvCard";
import PhotoTest from "./PhotoTest";

export default function App() {
  return (
    <main className="app">
      <header className="top">
        <h1>🍷 와인일기</h1>
        <p className="muted">M1 · 폰 기능 검증</p>
      </header>
      <EnvCard />
      <PhotoTest />
      <AudioTest />
      <footer className="muted small">
        보낸 파일은 맥미니 <code>~/wine-diary-data/m1-test/</code>에 저장됩니다.
      </footer>
    </main>
  );
}
