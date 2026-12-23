"use strict";
const frame = document.getElementById("grafana-frame");
const waiting = document.getElementById("loading");
const statusLabel = document.getElementById("grafana-status");

async function connectGrafana() {
    try {
        const r = await fetch("/api/grafana", {cache:"no-store"});
        const status = await r.json();
        if (r.ok && status.ready) {
            statusLabel.textContent = "● Grafana connecté";
            statusLabel.classList.add("ready");
            if (!frame.getAttribute("src")) frame.src = frame.dataset.src;
            frame.hidden = false;
            waiting.hidden = true;
        } else {
            statusLabel.textContent = frame.getAttribute("src") ? "Grafana indisponible" : "Connexion à Grafana…";
            statusLabel.classList.remove("ready");
        }
    } catch (error) {
        statusLabel.textContent = "Connexion à Grafana…";
        statusLabel.classList.remove("ready");
    } finally {
        setTimeout(connectGrafana, 3000);
    }
}
connectGrafana();
