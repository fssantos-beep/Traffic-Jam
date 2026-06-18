# 📷 Monitoramento Inteligente de Tráfego

Sistema de visão computacional para detecção, rastreamento e análise de congestionamento de veículos em vídeos de câmeras de tráfego urbano.

---

## Alunos

| Nome |
|---|
| Felipe de Souza Santos |
| Luiz Gustavo Silva Bartholo |

---

## Tema

**Tema:** Monitoramento inteligente de tráfego com detecção de veículos, contagem por categoria e identificação de congestionamento.

**Tarefa YOLO utilizada:** Detecção de objetos (*Object Detection*)

O sistema vai além da detecção simples: aplica rastreamento por ID persistente (`model.track`), conta veículos que cruzam uma linha virtual, monitora veículos parados em uma região de interesse (ROI), classifica o nível de congestionamento em três níveis (leve / moderado / alto) e gera um relatório detalhado com os eventos de congestionamento identificados no vídeo.

---

## Modelo base utilizado

**Modelo:** `yolo11s.pt` — YOLO11 Small

**Justificativa:** A variante *small* (s) oferece equilíbrio entre velocidade de inferência e acurácia, sendo adequada para processamento de vídeos em tempo real ou próximo a isso em hardware comum. O YOLO11 é uma versão recente e estável da Ultralytics, com suporte completo a rastreamento (`track`) e nomes de classe personalizados, necessários para este projeto. A variante nano (`n`) foi descartada por apresentar acurácia inferior nas classes de veículos largos, que possuem menor representação no dataset.

---

## Dataset

**Nome:** Vehicle Detection — Skripsi

**Fonte:** [Roboflow Universe — vehicle-detection-cawcp v7](https://universe.roboflow.com/skripsi-ex4oq/vehicle-detection-cawcp/dataset/7)

**Origem:** Dataset público adaptado — imagens coletadas de câmeras de tráfego urbano, anotadas originalmente no Roboflow.

| Atributo | Detalhe |
|---|---|
| Total de imagens | 1.589 |
| Treino | 1.113 imagens (70%) |
| Validação | 316 imagens (20%) |
| Teste | 160 imagens (10%) |
| Ferramenta de anotação | Roboflow (anotações já incluídas no dataset) |
| Formato das anotações | YOLO TXT + YAML |

**Classes:**

| ID | Classe | Descrição |
|---|---|---|
| 0 | `car` | Carros |
| 1 | `motorcycle` / `bike` | Motocicleta |
| 2 | `large vehicle` | Veículo de grande porte (ônibus, caminhão) |

---

## Resultados do treinamento

| Métrica | Valor |
|---|---|
| mAP50 | 0,95 |
| mAP50-95 | 0,58 |
| Precision | 0,91 |
| Recall | 0,89 |
| Épocas | 50 |
| Tamanho de imagem | 640 px |
| Hardware | GPU T4 — Google Colab |

**Gráficos gerados pelo Ultralytics:*

<img width="2400" height="1200" alt="results" src="https://github.com/user-attachments/assets/e9872241-6c2e-4c24-b808-35d1340207db" />

<img width="3000" height="2250" alt="confusion_matrix" src="https://github.com/user-attachments/assets/3a92db1a-a4be-4aa8-a6b9-b32ab83a3c53" />



---

## Arquitetura da aplicação
```mermaid
flowchart TD
    U("👤 Usuário\nNavegador — HTML / CSS / JS + Chart.js")

    subgraph FE["Front-end"]
        F1["Upload de vídeo"]
        F2["Exibição do vídeo anotado"]
        F3["Cards de contagem\nGráfico doughnut\nAlerta de congestionamento"]
    end

    subgraph BE["Back-end (FastAPI)"]
        B1["POST /upload\nrecebe o vídeo"]
        B2["process_video()\nprocessa frame a frame"]
        B3["GET /video/{filename}\nserve o .mp4 anotado"]
    end

    subgraph ML["Modelo YOLO (best.pt)"]
        M1["model.track()\nDetecção + rastreamento por ID"]
        M2["Contagem por linha virtual"]
        M3["Detecção de parada em ROI"]
        M4["Classificação de congestionamento\nleve / moderado / alto"]
    end

    U --> F1
    F1 -->|"POST /upload (multipart)"| B1
    B1 --> B2
    B2 --> M1 --> M2 --> M3 --> M4
    M4 -->|"JSON com stats + video_url"| F2
    B3 -->|".mp4 anotado"| F2
    F2 --> F3
    F3 --> U
```

---

## Endpoints da API

| Rota | Método | Entrada | Saída |
|---|---|---|---|
| `/` | GET | — | Página HTML da interface |
| `/upload` | POST | `multipart/form-data` — campo `file` (vídeo mp4/avi/mov) | JSON com `stats` (contagens e congestionamento) + `video_url` |
| `/video/{filename}` | GET | Path param `filename` (nome do arquivo processado) | Arquivo de vídeo `.mp4` anotado (H.264) |

**Exemplo de resposta do `POST /upload`:**

```json
{
  "stats": {
    "total": 47,
    "cars": 30,
    "motorcycles": 12,
    "large_vehicles": 5,
    "congestionamento": true,
    "congestion_level": "alto",
    "congestion_summary": "⚠️ CONGESTIONAMENTO ALTO detectado! Duração total: 38.5s, minutos afetados: [1, 2]",
    "congestion_events": [
      {
        "start_time": 32.1,
        "end_time": 70.6,
        "start_time_str": "0:32",
        "end_time_str": "1:10",
        "duration": 38.5,
        "level": "alto",
        "comment": "Congestionamento ALTO do 0:32 ao 1:10 (duração: 38.5s)"
      }
    ],
    "total_congestion_time": 38.5
  },
  "video_url": "/video/processed_<uuid>.mp4"
}
```

---

## Lógica de congestionamento

O nível de congestionamento é determinado com base no tempo médio que os veículos permanecem parados dentro da ROI (Região de Interesse):

| Nível | Critério |
|---|---|
| **Leve** | Veículos parados por ≥ 2 s em média |
| **Moderado** | Veículos parados por ≥ 4 s em média |
| **Alto** | Veículos parados por ≥ 6 s em média |

Um evento de congestionamento é registrado quando ≥ 40% dos veículos na ROI estão parados por uma janela de tempo mínima de 2 segundos.

---

## Tecnologias e bibliotecas

**Treinamento:**

| Tecnologia | Uso |
|---|---|
| Ultralytics YOLO11 | Framework de treinamento e inferência |
| Roboflow | Dataset e anotações |
| Google Colab (GPU T4) | Ambiente de treino |

**Back-end:**

| Tecnologia | Uso |
|---|---|
| Python 3.9+ | Linguagem principal |
| FastAPI + Uvicorn | Servidor da API REST |
| Ultralytics (YOLO11) | Inferência e rastreamento |
| OpenCV | Leitura/escrita de vídeo, desenho de anotações |
| NumPy | Operações matriciais |
| ffmpeg | Conversão do vídeo de saída: o OpenCV grava frame a frame em AVI temporário (codec MJPG); o ffmpeg converte para MP4 H.264 com `+faststart`, garantindo compatibilidade com a tag `<video>` do navegador |
| python-multipart | Parse de upload de arquivos |

**Front-end:**

| Tecnologia | Uso |
|---|---|
| HTML / CSS / JavaScript | Interface da aplicação |
| Chart.js | Gráfico doughnut de distribuição de veículos |

---

## Dificuldades encontradas

**Rastreamento consistente de veículos**

O `model.track` com `persist=True` perde o ID de um veículo quando ele sai brevemente do frame ou é ocluído por outro veículo, atribuindo um novo ID na reentrada. Isso causava contagens duplicadas e quebrava a medição de tempo de parada. A solução foi manter o histórico de posições indexado por `track_id` e aceitar que IDs reiniciados gerem uma nova entrada de rastreamento, minimizando o impacto na contagem total.

**Conversão de vídeo para formato compatível com navegador**

O OpenCV (`VideoWriter`) só grava de forma confiável em AVI com codec MJPG. Arquivos AVI não são suportados nativamente pela tag `<video>` dos navegadores modernos. A solução foi adotar um pipeline de dois passos: o OpenCV grava um `.avi` temporário frame a frame durante o processamento, e ao final o ffmpeg converte para MP4 H.264 com a flag `+faststart` (move o índice para o início do arquivo, permitindo reprodução imediata sem baixar o vídeo inteiro).

**Detecção de parada sem falsos positivos**

Classificar um veículo como "parado" apenas por estar lento gerava muitos falsos positivos em tráfego congestionado de baixa velocidade. A solução foi calcular o deslocamento total acumulado nas últimas `fps * 2` posições do histórico e dividir pelo tempo correspondente, obtendo uma velocidade média em pixels/segundo. Somente veículos com velocidade média abaixo de 30 px/s por pelo menos 2 segundos são marcados como parados, reduzindo significativamente os falsos positivos.

---

## Como executar localmente

### Pré-requisitos

- Python 3.9+
- [ffmpeg](https://ffmpeg.org/download.html) instalado e disponível no PATH — necessário para converter o vídeo processado de AVI (gerado pelo OpenCV) para MP4 H.264, formato compatível com navegadores

### 1. Instale as dependências Python

```bash
cd backend
pip install -r requirements.txt
```

### 2. Coloque o modelo treinado

Baixe o arquivo [`best.pt`](https://drive.google.com/file/d/1HIk41DON6BWWnhPUrQI3JTSuHMcMbJZT/view?usp=sharing) e coloque em:

```
backend/model/best.pt
```

### 3. Inicie o servidor

```bash
py main.py
```

### 4. Acesse a interface

Abra o navegador em: [http://127.0.0.1:8000](http://127.0.0.1:8000)

---

## Pesos do modelo treinado

**Download:** [https://drive.google.com/file/d/1HIk41DON6BWWnhPUrQI3JTSuHMcMbJZT/view?usp=sharing](https://drive.google.com/file/d/1HIk41DON6BWWnhPUrQI3JTSuHMcMbJZT/view?usp=sharing)

---

## Estrutura do repositório

```
trafego-veiculo/
├── backend/
│   ├── main.py              # API + lógica de processamento
│   ├── requirements.txt     # Dependências Python
│   └── model/
│       └── best.pt          # Pesos do modelo treinado (baixar via link acima)
├── frontend/
│   ├── index.html           # Interface da aplicação
│   ├── script.js            # Lógica do front-end
│   └── style.css            # Estilo
├── uploads/                 # Vídeos de entrada (criado automaticamente)
├── outputs/                 # Vídeos processados (criado automaticamente)
└── README.md
```
