const $ = (id) => document.getElementById(id);
$("go").addEventListener("click", async () => {
  const prompt = $("prompt").value.trim();
  if (!prompt) { $("out").textContent = "Give Mochi something to think about first."; return; }
  $("go").disabled = true;
  $("out").textContent = "Thinking...";
  try {
    const res = await fetch("http://127.0.0.1:8000/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || String(res.status));
    $("out").textContent = data.text || "The local model returned an empty response.";
  } catch {
    $("out").textContent = "Couldn't reach MOCHI. Start MOCHI.bat and check that the local model is trained.";
  } finally { $("go").disabled = false; }
});
