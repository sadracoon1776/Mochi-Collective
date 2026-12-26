const $ = (id) => document.getElementById(id);

$("go").addEventListener("click", async () => {
  $("out").textContent = "Thinking...";
  try {
    const res = await fetch("http://127.0.0.1:8000", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: $("prompt").value }),
    });
    if (!res.ok) throw new Error(res.status);
    $("out").textContent = (await res.json()).text;
  } catch {
    $("out").textContent = "Couldn't reach the model. Is server.py running?";
  }
});
