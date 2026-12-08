import socket
import sqlite3
import os
import re
import time
from datetime import datetime

# Veritabanı yolu
db_yolu = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "veritabani.sqlite")

# Brute Force takip ayarları
hatali_girisler = {}  # {"ip_adresi": [zaman1, zaman2, ...]}
ZAMAN_PENCERESI = 60  # Saniye
ESIK_DEGER = 5        # 60 saniyede 5 hatalı deneme = Alarm


def brute_force_kontrol(hedef_ip, mesaj, baglanti):
    if "AUTH_FAIL" in mesaj or "Failed password" in mesaj or "Invalid user" in mesaj:
        simdi = time.time()

        if hedef_ip not in hatali_girisler:
            hatali_girisler[hedef_ip] = []

        # Sadece son 60 saniyedeki kayıtları tutar
        hatali_girisler[hedef_ip] = [t for t in hatali_girisler[hedef_ip] if simdi - t <= ZAMAN_PENCERESI]
        hatali_girisler[hedef_ip].append(simdi)

        deneme_sayisi = len(hatali_girisler[hedef_ip])
        print(f"[!] Hatalı giriş tespit edildi: {hedef_ip} ({deneme_sayisi}/{ESIK_DEGER})")

        if deneme_sayisi >= ESIK_DEGER:
            alarm_mesaji = f"PORT_SECURITY_WARN [BRUTE_FORCE_ALERT]: {hedef_ip} adresinden {ZAMAN_PENCERESI}sn icinde {deneme_sayisi} hatali giris!"
            print(f"\n🚨 [KRİTİK ALARM] {alarm_mesaji}\n")

            imlec = baglanti.cursor()
            zaman_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # 1. Alarmı loglar tablosuna yazar
            imlec.execute(
                "INSERT INTO loglar (kaynak_ip, mesaj, zaman) VALUES (?, ?, ?)",
                (hedef_ip, alarm_mesaji, zaman_str),
            )

            # 2. Cihazı tehdit ('yabanci') olarak işaretler
            imlec.execute("UPDATE cihazlar SET durum = 'yabanci' WHERE ip_adresi = ?", (hedef_ip,))
            baglanti.commit()

            # Alarm üretildikten sonra sayacı sıfırla
            hatali_girisler[hedef_ip] = []


def log_isle(kaynak_ip, mesaj):
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    zaman_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. Gelen ham logu veritabanına kaydet
    imlec.execute(
        "INSERT INTO loglar (kaynak_ip, mesaj, zaman) VALUES (?, ?, ?)",
        (kaynak_ip, mesaj, zaman_str),
    )

    # 2. Mesaj içinde geçen IP, MAC, Switch, Port ve VLAN bilgilerini Regex ile yakala
    ip_eslesme = re.search(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", mesaj)
    mac_eslesme = re.search(r"([0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5})", mesaj)
    switch_eslesme = re.search(r"(switch\d+)", mesaj)
    port_eslesme = re.search(r"dev\s+(eth\d+)", mesaj)
    vlan_eslesme = re.search(r"vlan\s+(\d+)", mesaj)

    hedef_ip = ip_eslesme.group(1) if ip_eslesme else kaynak_ip
    mac = mac_eslesme.group(1).lower() if mac_eslesme else None
    switch_adi = switch_eslesme.group(1) if switch_eslesme else "-"
    port = port_eslesme.group(1) if port_eslesme else "-"
    vlan = vlan_eslesme.group(1) if vlan_eslesme else "-"

    # 3. Port Güvenliği İhlali veya FDB Öğrenme Korelasyonu
    if mac:
        durum = "yabanci" if "PORT_SECURITY_WARN" in mesaj else "guvenli"
        imlec.execute("SELECT kaynak, durum FROM cihazlar WHERE mac_adresi = ?", (mac,))
        mevcut = imlec.fetchone()

        if mevcut:
            eski_kaynak, eski_durum = mevcut
            yeni_kaynak = eski_kaynak if "SYSLOG" in (eski_kaynak or "") else f"{eski_kaynak}+SYSLOG"
            yeni_durum = "yabanci" if durum == "yabanci" else eski_durum

            imlec.execute(
                """
                UPDATE cihazlar
                SET ip_adresi = ?, switch_adi = ?, port = ?, vlan = ?, kaynak = ?, durum = ?, son_gorulme = ?
                WHERE mac_adresi = ?
                """,
                (hedef_ip, switch_adi, port, vlan, yeni_kaynak, yeni_durum, zaman_str, mac),
            )
        else:
            imlec.execute(
                """
                INSERT INTO cihazlar (mac_adresi, ip_adresi, switch_adi, port, vlan, kaynak, durum, son_gorulme, isletim_sistemi, acik_portlar)
                VALUES (?, ?, ?, ?, ?, 'SYSLOG', ?, ?, 'Bilinmiyor', '-')
                """,
                (mac, hedef_ip, switch_adi, port, vlan, durum, zaman_str),
            )

    baglanti.commit()

    # 4. Brute Force Anomali Kontrolü
    brute_force_kontrol(hedef_ip, mesaj, baglanti)

    baglanti.close()


def sunucu_baslat():
    sunucu = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sunucu.bind(("0.0.0.0", 514))
    print("[*] Merkezi Log ve Korelasyon Sunucusu Aktif.")
    print("[*] Syslog dinleniyor: 0.0.0.0:514 (Durdurmak için Ctrl+C)")

    try:
        while True:
            veri, adres = sunucu.recvfrom(4096)
            kaynak_ip = adres[0]
            mesaj = veri.decode("utf-8", errors="ignore").strip()
            print(f"[LOG] {kaynak_ip} -> {mesaj}")
            log_isle(kaynak_ip, mesaj)
    except KeyboardInterrupt:
        print("\n[*] Syslog sunucusu kapatıldı.")
    finally:
        sunucu.close()


if __name__ == "__main__":
    sunucu_baslat()