import os
import sys
import time
import subprocess
import yaml
from datetime import datetime

PROJE_DIZINI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_YOLU = os.path.join(PROJE_DIZINI, "config.yaml")
KESIF_BETIGI = os.path.join(PROJE_DIZINI, "core", "ag_kesif.py")


def tarama_araligi_getir():
    try:
        with open(CONFIG_YOLU, "r", encoding="utf-8") as f:
            ayarlar = yaml.safe_load(f)
            return int(ayarlar.get("tarama_araligi_saniye", 300))
    except Exception:
        return 300


def baslat():
    print("[*] Otomatik Ağ Keşif Zamanlayıcısı Başlatıldı.")
    try:
        while True:
            aralik = tarama_araligi_getir()
            zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"\n[{zaman}] Periyodik ağ taraması başlatılıyor...")

            try:
                subprocess.run([sys.executable, KESIF_BETIGI], check=False)
            except Exception as e:
                print(f"[!] Tarama sırasında hata oluştu: {e}")

            print(f"[*] Sonraki tarama {aralik} saniye sonra yapılacak.")
            time.sleep(aralik)
    except KeyboardInterrupt:
        print("\n[*] Zamanlayıcı durduruldu.")


if __name__ == "__main__":
    baslat()