// Envia o vídeo à API, exibe o resultado anotado, atualiza cards e gráfico.

const API_BASE = window.location.origin;

const carsEl         = document.getElementById("cars");
const bikesEl        = document.getElementById("bikes");
const largeEl        = document.getElementById("large");
const totalEl        = document.getElementById("total");
const alertaEl       = document.getElementById("alerta");
const statusEl       = document.getElementById("status");
const videoInput     = document.getElementById("videoInput");
const btnProcessar   = document.getElementById("btnProcessar");
const videoStatus    = document.getElementById("videoStatus");
const ultimaMensagem = document.getElementById("ultimaMensagem");
const outputVideo    = document.getElementById("outputVideo");

let vehicleChart = null;

// Cria o gráfico doughnut com valores zerados e atualiza depois do processamento
function initChart() {
    vehicleChart = new Chart(
        document.getElementById("vehicleChart").getContext("2d"), {
        type: "doughnut",
        data: {
            labels: ["Carros", "Motos", "Veículos Largos"],
            datasets: [{
                data: [0, 0, 0],
                backgroundColor: [
                    "rgba(54, 162, 235, 0.8)",
                    "rgba(75, 192, 192, 0.8)",
                    "rgba(255, 206, 86, 0.8)"
                ],
                borderWidth: 2,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: { position: "bottom" },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            const total = context.dataset.data.reduce((a, b) => a + b, 0);
                            const pct   = total > 0 ? ((context.parsed / total) * 100).toFixed(1) : 0;
                            return `${context.label}: ${context.parsed} (${pct}%)`;
                        }
                    }
                }
            }
        }
    });
}

function escapeHTML(value) {
    return String(value).replace(/[&<>]/g, m =>
        ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[m])
    );
}

// Exibe banner de feedback (sucesso/erro) e some automaticamente depois de 8s
function mostrarMensagem(texto, tipo) {
    ultimaMensagem.innerHTML  = texto;
    ultimaMensagem.className  = `ultima-mensagem show ${tipo}`;
    setTimeout(() => ultimaMensagem.classList.remove("show"), 8000);
}

btnProcessar.addEventListener("click", async () => {
    if (!videoInput.files.length) {
        mostrarMensagem("Selecione um vídeo primeiro!", "error");
        return;
    }

    // Bloqueia o botão durante o processamento para evitar duplo envio
    btnProcessar.disabled    = true;
    videoStatus.innerText    = "Processando...";
    videoStatus.style.color  = "#ffc107";
    outputVideo.style.display = "none";

    // Libera a URL do vídeo anterior da memória antes de carregar o novo
    if (outputVideo.src) {
        URL.revokeObjectURL(outputVideo.src);
        outputVideo.src = '';
    }

    const formData = new FormData();
    formData.append("file", videoInput.files[0]);

    try {
        // Envia o vídeo e aguarda todo o processamento
        const response = await fetch(`${API_BASE}/upload`, { method: "POST", body: formData });
        if (!response.ok) throw new Error(`Erro ${response.status}`);

        const data = await response.json();

        // Atualiza os cards de contagem
        carsEl.innerText  = data.stats.cars;
        bikesEl.innerText = data.stats.motorcycles;
        largeEl.innerText = data.stats.large_vehicles;
        totalEl.innerText = data.stats.total;

        // Atualiza o gráfico doughnut
        vehicleChart.data.datasets[0].data = [
            data.stats.cars, data.stats.motorcycles, data.stats.large_vehicles
        ];
        vehicleChart.update();

        // Painel de alerta: cor de acordo com o nível (leve=amarelo, moderado=laranja, alto=vermelho)
        if (data.stats.congestionamento) {
            const level  = data.stats.congestion_level;
            const colors = { alto: "red", moderado: "#ff8c00", leve: "#ffc107" };
            alertaEl.style.color = colors[level] || "red";
            const events = data.stats.congestion_events
            .map(e => `<li>${escapeHTML(e.comment)}</li>`).join("");
            alertaEl.innerHTML = `<strong>${escapeHTML(data.stats.congestion_summary)}</strong><ul>${events}</ul>`;
        } else {
            alertaEl.style.color = "green";
            alertaEl.innerHTML = `<strong>${escapeHTML(data.stats.congestion_summary)}</strong>`;
        }

        // Evita que o navegador mostre o vídeo anterior do cache
        outputVideo.src           = `${API_BASE}${data.video_url}?t=${Date.now()}`;
        outputVideo.style.display = "block";
        outputVideo.load();

        videoStatus.innerText   = "Concluído!";
        videoStatus.style.color = "green";
        mostrarMensagem("Vídeo processado com sucesso!", "success");

    } catch (error) {
        console.error("Erro:", error);
        videoStatus.innerText   = "Erro!";
        videoStatus.style.color = "red";
        mostrarMensagem(`Erro: ${error.message}`, "error");
    } finally {
        btnProcessar.disabled = false;
    }
});

statusEl.innerText   = "ONLINE";
statusEl.style.color = "green";
alertaEl.innerHTML   = `<strong>Sistema pronto</strong><br>Aguardando vídeo`;
initChart();
