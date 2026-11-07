import { formatBytes, type UploadResult } from "./api";

export default function ResultTable({ result }: { result: UploadResult }) {
  const rows: [string, string][] = [
    ["결과", "✅ 맥미니에 저장됨"],
    ["받은 크기", formatBytes(result.received_bytes)],
    ["실제 형식", result.detected_format],
    ["폰이 알려 준 형식", result.client_content_type ?? "-"],
  ];
  if (result.kind === "audio") {
    rows.push(["서버가 잰 길이", result.duration_sec != null ? `${result.duration_sec}초` : "측정 불가"]);
  }
  rows.push(["저장 이름", result.saved_as]);

  return (
    <table className="result">
      <tbody>
        {rows.map(([key, value]) => (
          <tr key={key}>
            <th scope="row">{key}</th>
            <td>{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
