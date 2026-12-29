import { API_BASE, getToken, sessionExpired } from "./api";

export async function investigate(simulate: boolean, onState: (state: string) => void,
  onTool: (data: any) => void, signal?: AbortSignal) {
  const token = getToken();
  if (!token) throw new Error("Please sign in again.");
  const res = await fetch(API_BASE + "/api/investigations/stream" + (simulate ? "?simulate=true" : ""), {
    method: "POST",
    headers: { Authorization: "Bearer " + token },
    signal,
  });
  if (sessionExpired(res, token)) throw new Error("Session expired.");
  if (res.status === 503) throw new Error("Omega is unavailable on this backend.");
  if (!res.ok || !res.body) throw new Error("Stream unavailable");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw new Error("Incomplete stream");
    pending += value;
    const blocks = pending.split(/\r?\n\r?\n/);
    pending = blocks.pop() || "";
    for (const block of blocks) {
      const type = block.match(/^event: (.+)$/m)?.[1];
      const line = block.match(/^data: (.+)$/m)?.[1];
      if (!line) continue;
      const data = JSON.parse(line);
      if (type === "tool_event") onTool(data);
      if (type === "omega") onState(data.state);
      if (type === "done") return data;
      if (type === "error") throw new Error("Investigation failed");
    }
  }
}
