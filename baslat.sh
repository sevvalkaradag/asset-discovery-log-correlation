#!/bin/bash

echo "=================================================="
echo "  Kurumsal Ağ Keşif, Korelasyon ve IPS Platformu"
echo "=================================================="

# Ctrl+C yapıldığında arka plandaki tüm servisleri temizle
temizle() {
    echo ""
    echo "[*] Tüm servisler kapatılıyor..."
    kill $SYSLOG_PID $ZAMANLAYICI_PID 2>/dev/null
    exit 0
}
trap temizle SIGINT SIGTERM

echo "[1/3] Syslog & Korelasyon Sunucusu başlatılıyor (UDP 514)..."
./.venv/bin/python core/syslog_sunucu.py &
SYSLOG_PID=$!

echo "[2/3] Otomatik Ağ Keşif Zamanlayıcısı başlatılıyor..."
./.venv/bin/python core/zamanlayici.py &
ZAMANLAYICI_PID=$!

echo "[3/3] Gunicorn Kurumsal Web Sunucusu başlatılıyor (Port 5000)..."
./.venv/bin/gunicorn --chdir core -w 4 -b 0.0.0.0:5000 web_sunucu:app