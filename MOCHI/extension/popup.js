const $ = (id) => document.getElementById(id);
const SESSION_KEY = "mochi_local_session_id";
let lastExchange = "";

async function getSessionId() {
  const stored = await chrome.storage.local.get(SESSION_KEY);
  return stored[SESSION_KEY] || null;
}

$("go").addEventListener("click", async () => {
  const prompt = $("prompt").value.trim();
  if (!prompt) {
    $("out").textContent = "Give Mochi something to think about first.";
    return;
  }
  $("go").disabled = true;
  $("out").textContent = "Thinking...";
  try {
    const sessionId = await getSessionId();
    const res = await fetch("http://127.0.0.1:8000/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, session_id: sessionId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || String(res.status));
    if (data.session_id) {
      await chrome.storage.local.set({ [SESSION_KEY]: data.session_id });
    }
    const answer = data.text || "The local model returned an empty response.";
    $("out").textContent = answer;
    lastExchange = "User: " + prompt + "\nMOCHI: " + answer;
    $("remember").disabled = false;
    $("remember").textContent = "Save last exchange to memory";
    $("prompt").value = "";
  } catch {
    $("out").textContent = "Couldn't reach MOCHI. Start MOCHI.bat and check that the local model is trained.";
  } finally {
    $("go").disabled = false;
  }
});

$("remember").addEventListener("click", async () => {
  if (!lastExchange) return;
  $("remember").disabled = true;
  $("remember").textContent = "Saving...";
  try {
    const res = await fetch("http://127.0.0.1:8000/memory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content: lastExchange,
        category: "conversation",
        tags: ["explicitly_saved", "browser_extension"],
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || String(res.status));
    $("remember").textContent = "Saved to MOCHI memory";
  } catch {
    $("remember").disabled = false;
    $("remember").textContent = "Save last exchange to memory";
    $("out").textContent += "\\n(Memory save failed. The conversation remains unsaved.)";
  }
});
