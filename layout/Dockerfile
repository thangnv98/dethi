FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    doclayout-yolo \
    huggingface_hub \
    opencv-python-headless \
    pillow

WORKDIR /app
COPY app.py /app/app.py
EXPOSE 8081
CMD ["python", "/app/app.py"]
