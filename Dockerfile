FROM python:3.11-slim

# Scapy ve ağ araçları için gerekli sistem paketleri
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpcap-dev \
    iputils-ping \
    iproute2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Bağımlılıkları kur
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Proje dosyalarını kopyala
COPY core/ ./core/
COPY config.yaml .

# Veritabanı klasörünün var olduğundan emin ol
RUN mkdir -p /app/db

# Python çıktılarının anlık loglanması için
ENV PYTHONUNBUFFERED=1

EXPOSE 5000
EXPOSE 514/udp