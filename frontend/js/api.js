const API_BASE = ""; // Same origin when served by FastAPI; set to "http://127.0.0.1:8000" if hosted separately

const ChotuAPI = {
  async getInventory() {
    const res = await fetch(`${API_BASE}/api/inventory`);
    if (!res.ok) throw new Error("Failed to load inventory");
    return res.json();
  },

  async processInput({ text, imageFile, audioBlob }) {
    const form = new FormData();
    if (text) form.append("text", text);
    if (imageFile) form.append("image", imageFile);
    if (audioBlob) form.append("audio", audioBlob, "voice.webm");

    const res = await fetch(`${API_BASE}/api/process`, {
      method: "POST",
      body: form,
    });
    return res.json();
  },

  async undo() {
    const res = await fetch(`${API_BASE}/api/undo`, { method: "POST" });
    return res.json();
  },

  async getAlerts(lat = 28.9931, lon = 77.0151) {
    const res = await fetch(`${API_BASE}/api/alerts?lat=${lat}&lon=${lon}`);
    return res.json();
  },
};