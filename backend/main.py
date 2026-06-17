from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO
import cv2
import os
import uuid
import time
import numpy as np
from pathlib import Path
import subprocess

# CAMINHOS DO PROJETO
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
MODEL_PATH = BASE_DIR / "backend" / "model" / "best.pt"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# APLICAÇÃO FASTAPI
app = FastAPI(title="Monitoramento Inteligente de Tráfego")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# CARREGAMENTO DO MODELO
print(f"Carregando modelo de: {MODEL_PATH}")
if not MODEL_PATH.exists():
    print(f"ERRO: Modelo não encontrado em {MODEL_PATH}")
    exit(1)
model = YOLO(str(MODEL_PATH))
print("Modelo carregado com sucesso!")

# PARÂMETROS
STOP_DISTANCE = 30                     # pixels/segundo para considerar parado
STOP_TIME_SECONDS_LEVE = 2.0
STOP_TIME_SECONDS_MODERADO = 4.0
STOP_TIME_SECONDS_ALTO = 6.0
MIN_STOPPED_VEHICLES_PERCENTAGE = 0.4  # 40% parados ativa alerta

# GET / — página principal
@app.get("/")
def read_root():
    index_path = FRONTEND_DIR / "index.html"
    return FileResponse(str(index_path), media_type="text/html")

# GET /video/{filename} — serve o vídeo processado
@app.get("/video/{filename}")
def get_video(filename: str):
    file_path = OUTPUT_DIR / filename

    if not file_path.exists():
        return JSONResponse({"error": "Arquivo não encontrado"}, status_code=404)

    if file_path.stat().st_size == 0:
        return JSONResponse({"error": "Arquivo de vídeo vazio"}, status_code=500)

    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        headers={"Cache-Control": "public, max-age=3600"}
    )

# CONVERTE AVI TEMPORÁRIO PARA MP4 H.264 COM FFMPEG
def convert_video_with_ffmpeg(input_path: str, output_path: str) -> bool:
    cmd = [
        'ffmpeg', '-y',
        '-i', input_path,
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '23',
        '-pix_fmt', 'yuv420p',
        '-movflags', '+faststart',
        '-c:a', 'aac',
        output_path
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            print(f"Vídeo convertido: {os.path.getsize(output_path) / 1024 / 1024:.2f} MB")
            return True
        else:
            print(f"Erro ffmpeg: {result.stderr}")
            return False
    except Exception as e:
        print(f"Erro conversão: {e}")
        return False

# PROCESSAMENTO PRINCIPAL DO VÍDEO
def process_video(video_path: str, output_path: str):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise Exception("Não foi possível abrir o vídeo")

    # Metadados do vídeo original
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    orig_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    orig_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Redimensiona para máximo 1280px (performance)
    MAX_WIDTH = 1280
    if orig_width > MAX_WIDTH:
        scale = MAX_WIDTH / orig_width
        width = MAX_WIDTH
        height = int(orig_height * scale)
        if height % 2 != 0:
            height += 1
    else:
        width, height = orig_width, orig_height

    print(f"Processando: {orig_width}x{orig_height} -> {width}x{height}, FPS: {fps}")

    # Vídeo temporário AVI (OpenCV não escreve MP4 diretamente)
    temp_video = output_path.replace('.mp4', '_temp.avi')
    fourcc = cv2.VideoWriter_fourcc(*'MJPG')
    writer = cv2.VideoWriter(temp_video, fourcc, fps, (width, height))

    if not writer.isOpened():
        raise Exception("Erro ao criar vídeo temporário")

    # Contadores e mapeamento de classes
    counted_ids = set()
    counts = {"car": 0, "motorcycle": 0, "large_vehicle": 0}
    VEHICLE_CLASSES = {
    "car": "car",
    "large vehicle": "large_vehicle",
    "motorcycle": "motorcycle"
    }

    # ROI (Região de Interesse) - 15% a 85% da altura
    roi_top = int(height * 0.15)
    roi_bottom = int(height * 0.85)
    line_y = roi_bottom  # Linha de contagem

    # Histórico de posições para detectar parada
    position_history = {}
    vehicle_stopped = {}
    HISTORY_SIZE = int(fps * 2)  # 2 segundos

    # Janela de congestionamento (3 segundos)
    congestion_window = []
    CONGESTION_WINDOW_SIZE = int(fps * 3)
    congestion_events = []
    current_event = None
    current_level = "nenhum"

    frame_count = 0
    current_time = 0.0
    start_time = time.time()

    # LOOP PRINCIPAL - frame a frame
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1

        # Progresso a cada 10%
        if frame_count % (total_frames // 10 + 1) == 0:
            print(f"Progresso: {(frame_count / total_frames) * 100:.1f}%")

        current_time = frame_count / fps
        frame = cv2.resize(frame, (width, height))

        # Inferência com YOLO (detecção + rastreamento)
        results = model.track(frame, persist=True, verbose=False)
        annotated = results[0].plot()

        # Desenha ROI (amarela) e linha de contagem (verde)
        roi_points = np.array([[0, roi_top], [width, roi_top],
                               [width, roi_bottom], [0, roi_bottom]], dtype=np.int32)
        cv2.polylines(annotated, [roi_points], True, (0, 255, 255), 2)
        cv2.line(annotated, (0, line_y), (width, line_y), (0, 255, 0), 3)

        boxes = results[0].boxes
        vehicles_in_roi = []
        stopped_vehicles = []

        if boxes.id is not None:
            ids = boxes.id.cpu().numpy()
            classes = boxes.cls.cpu().numpy()
            xyxy = boxes.xyxy.cpu().numpy()

            for track_id, cls_id, box in zip(ids, classes, xyxy):
                track_id = int(track_id)
                class_name = model.names[int(cls_id)]
                vehicle_type = VEHICLE_CLASSES.get(class_name)

                if not vehicle_type:
                    continue

                x1, y1, x2, y2 = box
                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)

                # Contagem quando cruza a linha
                if center_y > line_y and track_id not in counted_ids:
                    counted_ids.add(track_id)
                    counts[vehicle_type] += 1

                # Verifica se está na ROI
                if roi_top <= center_y <= roi_bottom:
                    vehicles_in_roi.append(track_id)

                    # Histórico de posições
                    if track_id not in position_history:
                        position_history[track_id] = []

                    position_history[track_id].append((center_x, center_y))
                    while len(position_history[track_id]) > HISTORY_SIZE:
                        position_history[track_id].pop(0)

                    # Detecta se está parado (velocidade média < STOP_DISTANCE)
                    is_stopped = False
                    if len(position_history[track_id]) >= int(fps * 0.5):
                        positions = position_history[track_id]
                        total_movement = sum(
                            ((positions[i][0] - positions[i-1][0])**2 +
                             (positions[i][1] - positions[i-1][1])**2)**0.5
                            for i in range(1, len(positions))
                        )
                        avg_movement = total_movement / (len(positions) / fps)
                        if avg_movement < STOP_DISTANCE:
                            is_stopped = True

                    # Atualiza estado de parada
                    if track_id not in vehicle_stopped:
                        vehicle_stopped[track_id] = {"start": current_time, "stopped": is_stopped}

                    status = vehicle_stopped[track_id]

                    if is_stopped:
                        if not status["stopped"]:
                            status["start"] = current_time
                            status["stopped"] = True

                        duration = current_time - status["start"]
                        if duration >= STOP_TIME_SECONDS_LEVE:
                            stopped_vehicles.append(duration)
                            cv2.rectangle(annotated, (int(x1), int(y1)), (int(x2), int(y2)), (0, 0, 255), 3)
                            cv2.putText(annotated, f"PARADO {duration:.1f}s",
                                      (int(x1), int(y1)-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                    else:
                        if status["stopped"]:
                            status["stopped"] = False
                        cv2.rectangle(annotated, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)

        # LÓGICA DE CONGESTIONAMENTO
        total_vehicles = len(vehicles_in_roi)
        stopped_count = len(stopped_vehicles)
        stopped_pct = stopped_count / total_vehicles if total_vehicles > 0 else 0

        congestion_window.append(stopped_pct)
        while len(congestion_window) > CONGESTION_WINDOW_SIZE:
            congestion_window.pop(0)

        if len(congestion_window) > CONGESTION_WINDOW_SIZE // 2:
            avg_congestion = sum(congestion_window) / len(congestion_window)

            if avg_congestion >= MIN_STOPPED_VEHICLES_PERCENTAGE:
                # Inicia ou continua evento de congestionamento
                if current_event is None:
                    current_event = {"start": current_time, "peak": "leve"}

                # Classifica nível pelo tempo médio parado
                if stopped_vehicles:
                    avg_time = sum(stopped_vehicles) / len(stopped_vehicles)
                    if avg_time >= STOP_TIME_SECONDS_ALTO:
                        current_level = "alto"
                    elif avg_time >= STOP_TIME_SECONDS_MODERADO:
                        current_level = "moderado"
                    else:
                        current_level = "leve"

                # Atualiza pico do evento
                level_order = {"leve": 1, "moderado": 2, "alto": 3}
                if level_order.get(current_level, 0) > level_order.get(current_event["peak"], 0):
                    current_event["peak"] = current_level

            elif current_event:
                # Finaliza evento
                current_event["end"] = current_time
                if current_event["end"] - current_event["start"] >= 2.0:
                    congestion_events.append(current_event)
                current_event = None
                current_level = "nenhum"

        # Banner de alerta no frame
        if current_level != "nenhum" and stopped_count >= 2:
            colors = {"alto": (0, 0, 255), "moderado": (0, 165, 255), "leve": (0, 255, 255)}
            color = colors.get(current_level, (0, 255, 255))
            cv2.rectangle(annotated, (20, 20), (width-20, 100), (0, 0, 100), -1)
            cv2.rectangle(annotated, (20, 20), (width-20, 100), color, 3)
            cv2.putText(annotated, f"CONGESTIONAMENTO {current_level.upper()}", (30, 55),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 3)
            cv2.putText(annotated, f"Parados: {stopped_count}/{total_vehicles}", (30, 85),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Contador no canto superior esquerdo
        cv2.putText(annotated, f"Veiculos: {total_vehicles} | Parados: {stopped_count}",
                   (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        writer.write(annotated)

    cap.release()
    writer.release()

    # Finaliza último evento se ainda estiver aberto no final do vídeo
    if current_event:
        current_event["end"] = current_time
        if current_event["end"] - current_event["start"] >= 2.0:
            congestion_events.append(current_event)

    # FORMATA EVENTOS PARA JSON
    processed_events = []
    for event in congestion_events:
        duration = event["end"] - event["start"]
        start_str = f"{int(event['start']//60)}:{int(event['start']%60):02d}"
        end_str = f"{int(event['end']//60)}:{int(event['end']%60):02d}"

        processed_events.append({
            "start_time": event["start"],
            "end_time": event["end"],
            "start_time_str": start_str,
            "end_time_str": end_str,
            "duration": round(duration, 1),
            "level": event["peak"],
            "comment": f"Congestionamento {event['peak'].upper()} do {start_str} ao {end_str} (duração: {duration:.1f}s)"
        })

    # Gera resumo textual
    if processed_events:
        level_order = {"leve": 1, "moderado": 2, "alto": 3}
        highest = max(processed_events, key=lambda x: level_order[x["level"]])
        total_time = sum(e["duration"] for e in processed_events)
        affected_minutes = set()
        for e in processed_events:
            for m in range(int(e["start_time"] // 60) + 1, int(e["end_time"] // 60) + 2):
                affected_minutes.add(m)

        summary = f"⚠️ CONGESTIONAMENTO {highest['level'].upper()} detectado! Duração total: {total_time:.1f}s, minutos afetados: {sorted(affected_minutes)}"
    else:
        summary = "✅ Trânsito fluindo normalmente!"

    # Converte AVI temporário para MP4 H.264
    if not convert_video_with_ffmpeg(temp_video, output_path):
        raise Exception("Falha na conversão do vídeo")

    # Limpa arquivo temporário
    if os.path.exists(temp_video):
        os.remove(temp_video)

    print(f"Processamento concluído em {time.time() - start_time:.1f} segundos")

    return {
        "total": sum(counts.values()),
        "cars": counts["car"],
        "motorcycles": counts["motorcycle"],
        "large_vehicles": counts["large_vehicle"],
        "congestionamento": len(processed_events) > 0,
        "congestion_level": highest["level"] if processed_events else "nenhum",
        "congestion_summary": summary,
        "congestion_events": processed_events,
        "total_congestion_time": round(sum(e["duration"] for e in processed_events), 1) if processed_events else 0
    }

# POST /upload — recebe o vídeo e inicia o processamento
@app.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    file_ext = file.filename.split('.')[-1]
    input_filename = f"input_{uuid.uuid4()}.{file_ext}"
    input_path = UPLOAD_DIR / input_filename
    output_filename = f"processed_{uuid.uuid4()}.mp4"
    output_path = OUTPUT_DIR / output_filename

    try:
        with open(input_path, "wb") as buffer:
            buffer.write(await file.read())

        print(f"\nProcessando vídeo: {file.filename}")
        stats = process_video(str(input_path), str(output_path))

        if input_path.exists():
            input_path.unlink()

        return JSONResponse({
            "stats": stats,
            "video_url": f"/video/{output_filename}"
        })

    except Exception as e:
        print(f"ERRO: {e}")
        import traceback
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)

# PONTO DE ENTRADA
if __name__ == "__main__":
    import uvicorn

    # Verifica se ffmpeg está instalado
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
        print("ffmpeg encontrado")
    except Exception:
        print("❌ ffmpeg não encontrado! Instale para conversão de vídeo")
        exit(1)

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
    