let allItems = [];
let recordedAudioBlob = null;
let mediaRecorder = null;
let audioChunks = [];

const el = {
  kpiRevenue: document.getElementById("kpiRevenue"),
  kpiProfit: document.getElementById("kpiProfit"),
  kpiLowStock: document.getElementById("kpiLowStock"),
  kpiAtRisk: document.getElementById("kpiAtRisk"),
  undoBtn: document.getElementById("undoBtn"),
  alertsBtn: document.getElementById("alertsBtn"),
  closeAlertsBtn: document.getElementById("closeAlertsBtn"),
  alertsPanel: document.getElementById("alertsPanel"),
  alertsContent: document.getElementById("alertsContent"),
  textInput: document.getElementById("textInput"),
  imageInput: document.getElementById("imageInput"),
  voiceBtn: document.getElementById("voiceBtn"),
  sendBtn: document.getElementById("sendBtn"),
  attachmentStatus: document.getElementById("attachmentStatus"),
  replyBox: document.getElementById("replyBox"),
  searchInput: document.getElementById("searchInput"),
  inventoryBody: document.getElementById("inventoryBody"),
};

async function loadInventory() {
  try {
    const data = await ChotuAPI.getInventory();
    allItems = data.items || [];
    el.kpiRevenue.textContent = `₹${data.metrics.revenue}`;
    el.kpiProfit.textContent = `₹${data.metrics.profit}`;
    el.kpiLowStock.textContent = data.metrics.low_stock;
    el.kpiAtRisk.textContent = `₹${data.metrics.at_risk}`;
    el.undoBtn.disabled = !data.can_undo;
    renderTable(allItems);
  } catch (err) {
    el.inventoryBody.innerHTML = `<tr><td colspan="7" class="empty">Error loading inventory.</td></tr>`;
  }
}

function renderTable(items) {
  if (!items.length) {
    el.inventoryBody.innerHTML = `<tr><td colspan="7" class="empty">No items in inventory yet.</td></tr>`;
    return;
  }

  el.inventoryBody.innerHTML = items
    .map((item) => {
      const qty = Number(item.quantity || 0);
      const sold = Number(item["quantity-sold"] || 0);
      const unit = item.unit || "pcs";
      const badgeClass = qty <= 5 ? "badge-low" : "badge-ok";
      return `
        <tr>
          <td><strong>${item.name || "-"}</strong></td>
          <td>${item.expiry || "—"}</td>
          <td><span class="badge ${badgeClass}">${qty} ${unit}</span></td>
          <td>${sold} ${unit}</td>
          <td>₹${item["price-bought-for"] || 0}</td>
          <td>₹${item.mrp || 0}</td>
          <td>${item.distributor || "—"}</td>
        </tr>
      `;
    })
    .join("");
}

function showReply(text) {
  el.replyBox.textContent = text;
  el.replyBox.classList.remove("hidden");
}

function updateAttachmentStatus() {
  const parts = [];
  if (el.imageInput.files[0]) parts.push(`Photo: ${el.imageInput.files[0].name}`);
  if (recordedAudioBlob) parts.push("Voice note ready");
  el.attachmentStatus.textContent = parts.join(" • ");
}

async function handleSend() {
  const text = el.textInput.value.trim();
  const imageFile = el.imageInput.files[0] || null;

  if (!text && !imageFile && !recordedAudioBlob) {
    showReply("Type a message, attach a photo, or record a voice note first.");
    return;
  }

  el.sendBtn.disabled = true;
  el.sendBtn.textContent = "Thinking...";

  try {
    const res = await ChotuAPI.processInput({
      text,
      imageFile,
      audioBlob: recordedAudioBlob,
    });

    if (res.error) {
      showReply(`Error: ${res.error}`);
    } else {
      const logText = res.logs && res.logs.length ? `\n\n${res.logs.map((l) => `• ${l}`).join("\n")}` : "";
      showReply(`${res.reply}${logText}`);
      el.textInput.value = "";
      el.imageInput.value = "";
      recordedAudioBlob = null;
      updateAttachmentStatus();
      await loadInventory();
    }
  } catch (err) {
    showReply("Could not reach backend server.");
  } finally {
    el.sendBtn.disabled = false;
    el.sendBtn.textContent = "Send";
  }
}

async function toggleVoice() {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    el.voiceBtn.classList.remove("recording");
    el.voiceBtn.textContent = "Mic";
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    audioChunks = [];
    mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (e) => audioChunks.push(e.data);
    mediaRecorder.onstop = () => {
      recordedAudioBlob = new Blob(audioChunks, { type: "audio/webm" });
      stream.getTracks().forEach((t) => t.stop());
      updateAttachmentStatus();
    };
    mediaRecorder.start();
    el.voiceBtn.classList.add("recording");
    el.voiceBtn.textContent = "Stop";
  } catch (err) {
    showReply("Microphone permission denied.");
  }
}

async function handleAlerts() {
  el.alertsBtn.disabled = true;
  el.alertsBtn.textContent = "Checking...";

  const fetchAndRender = async (lat, lon) => {
    try {
      const d = await ChotuAPI.getAlerts(lat, lon);
      const blocks = [];

      if (d.urgent_expiry.length) {
        blocks.push(`<div class="alert-block"><h3 class="text-red">Urgent Expiry (&le;5d)</h3><ul>${d.urgent_expiry.map((x) => `<li>${x}</li>`).join("")}</ul></div>`);
      }
      if (d.low_stock.length) {
        blocks.push(`<div class="alert-block"><h3 class="text-amber">Low Stock (&le;5)</h3><ul>${d.low_stock.map((x) => `<li>${x}</li>`).join("")}</ul></div>`);
      }
      if (d.discount_expiry.length) {
        blocks.push(`<div class="alert-block"><h3>Expiring Soon (6–30d)</h3><ul>${d.discount_expiry.map((x) => `<li>${x}</li>`).join("")}</ul>${d.promo_msg ? `<p style="margin-top:8px;color:#34d399">${d.promo_msg}</p>` : ""}</div>`);
      }
      if (d.nearby_places.length) {
        blocks.push(`<div class="alert-block"><h3>Nearby NGOs / Gurudwaras</h3><ul>${d.nearby_places.map((p) => `<li><a href="${p.maps_url}" target="_blank">${p.name}</a> (${p.type})</li>`).join("")}</ul></div>`);
      }

      el.alertsContent.innerHTML = blocks.length
        ? blocks.join("")
        : `<div class="alert-block">Sab badhiya hai! Koi high-priority alert nahi hai.</div>`;
      el.alertsPanel.classList.remove("hidden");
    } finally {
      el.alertsBtn.disabled = false;
      el.alertsBtn.textContent = "Run All Alerts";
    }
  };

  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      (pos) => fetchAndRender(pos.coords.latitude, pos.coords.longitude),
      () => fetchAndRender(28.9931, 77.0151)
    );
  } else {
    fetchAndRender(28.9931, 77.0151);
  }
}

// Event Listeners
el.sendBtn.addEventListener("click", handleSend);
el.textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") handleSend();
});
el.imageInput.addEventListener("change", updateAttachmentStatus);
el.voiceBtn.addEventListener("click", toggleVoice);
el.alertsBtn.addEventListener("click", handleAlerts);
el.closeAlertsBtn.addEventListener("click", () => el.alertsPanel.classList.add("hidden"));

el.undoBtn.addEventListener("click", async () => {
  const res = await ChotuAPI.undo();
  showReply(res.message);
  await loadInventory();
});

el.searchInput.addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  const filtered = allItems.filter((item) =>
    `${item.name} ${item.distributor} ${item.expiry}`.toLowerCase().includes(q)
  );
  renderTable(filtered);
});

loadInventory();