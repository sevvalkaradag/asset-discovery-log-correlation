import platform
import socket
import subprocess
import uuid
import time
import psutil
import requests

SUNUCU_URL = "http://127.0.0.1:5000/api/envanter"
API_ANAHTARI = "kurumsal-ajan-gizli-token-2026"


def mac_adresi_getir():
    mac_int = uuid.getnode()
    return ":".join(f"{(mac_int >> ele) & 0xff:02x}" for ele in range(40, -1, -8))


def yerel_ip_getir():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def dmi_oku(dosya_adi, varsayilan="Bilinmiyor"):
    try:
        with open(f"/sys/class/dmi/id/{dosya_adi}", "r", encoding="utf-8") as f:
            deger = f.read().strip()
            return deger if deger else varsayilan
    except Exception:
        return varsayilan


def cpu_model_getir():
    if platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for satir in f:
                    if "model name" in satir:
                        return satir.split(":", 1)[1].strip()
        except Exception:
            pass
    return platform.processor() or platform.machine()


def seri_no_getir():
    sistem = platform.system()
    if sistem == "Linux":
        return dmi_oku("product_serial", "Yetki Gerekli / Bilinmiyor")
    elif sistem == "Windows":
        try:
            cikti = subprocess.check_output("wmic bios get serialnumber", shell=True).decode(errors="ignore")
            satirlar = [s.strip() for s in cikti.splitlines() if s.strip() and "SerialNumber" not in s]
            return satirlar[0] if satirlar else "Bilinmiyor"
        except Exception:
            pass
    return "Bilinmiyor"


def kurulu_paketler_getir():
    sistem = platform.system()
    paketler = []
    try:
        if sistem == "Linux":
            cikti = subprocess.check_output(
                ["dpkg-query", "-f", "${binary:Package}\t${Version}\n", "-W"],
                stderr=subprocess.DEVNULL
            ).decode(errors="ignore")
            for satir in cikti.splitlines():
                if "\t" in satir:
                    ad, surum = satir.split("\t", 1)
                    paketler.append({"ad": ad.strip(), "surum": surum.strip()})
        elif sistem == "Windows":
            cikti = subprocess.check_output(
                "wmic product get name,version", shell=True, stderr=subprocess.DEVNULL
            ).decode(errors="ignore")
            for satir in cikti.splitlines()[1:]:
                parcalar = satir.strip().rsplit("  ", 1)
                if parcalar and parcalar[0].strip():
                    paketler.append({
                        "ad": parcalar[0].strip(),
                        "surum": parcalar[1].strip() if len(parcalar) > 1 else "-"
                    })
    except Exception:
        pass
    return paketler


def diskleri_getir():
    diskler = []
    for part in psutil.disk_partitions(all=False):
        try:
            kullanim = psutil.disk_usage(part.mountpoint)
            diskler.append({
                "cihaz": part.device,
                "baglama_noktasi": part.mountpoint,
                "dosya_sistemi": part.fstype,
                "toplam_gb": round(kullanim.total / (1024 ** 3), 2),
                "kullanilan_gb": round(kullanim.used / (1024 ** 3), 2),
                "bos_gb": round(kullanim.free / (1024 ** 3), 2),
                "yuzde": kullanim.percent
            })
        except PermissionError:
            continue
    return diskler


def ag_arayuzlerini_getir():
    arayuzler = []
    adresler = psutil.net_if_addrs()
    durumlar = psutil.net_if_stats()
    for ad, addr_list in adresler.items():
        ip_v4 = "-"
        mac = "-"
        netmask = "-"
        for addr in addr_list:
            if addr.family == socket.AF_INET:
                ip_v4 = addr.address
                netmask = addr.netmask or "-"
            elif addr.family == psutil.AF_LINK:
                mac = addr.address
        durum = "UP" if (ad in durumlar and durumlar[ad].isup) else "DOWN"
        hiz = durumlar[ad].speed if ad in durumlar else 0
        arayuzler.append({
            "ad": ad,
            "ip": ip_v4,
            "mac": mac,
            "netmask": netmask,
            "durum": durum,
            "hiz_mbps": hiz
        })
    return arayuzler


def envanter_topla():
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    paketler = kurulu_paketler_getir()
    ornek_paketler = ", ".join([p["ad"] for p in paketler[:15]]) + ("..." if len(paketler) > 15 else "")
    uptime_sn = int(time.time() - psutil.boot_time())
    saat, kalan = divmod(uptime_sn, 3600)
    dakika, _ = divmod(kalan, 60)

    return {
        "mac_adresi": mac_adresi_getir(),
        "ip_adresi": yerel_ip_getir(),
        "hostname": socket.gethostname(),
        "isletim_sistemi": f"{platform.system()} {platform.release()}",
        "os_detay": platform.platform(),
        "uretici": dmi_oku("sys_vendor"),
        "model": dmi_oku("product_name"),
        "bios_surum": dmi_oku("bios_version"),
        "uptime": f"{saat} saat {dakika} dakika",
        "cpu_model": cpu_model_getir(),
        "cpu_fiziksel": psutil.cpu_count(logical=False) or 0,
        "cpu_cekirdek": psutil.cpu_count(logical=True) or 0,
        "cpu_kullanim_yuzde": psutil.cpu_percent(interval=1),
        "ram_toplam_gb": round(ram.total / (1024 ** 3), 2),
        "ram_kullanilan_gb": round(ram.used / (1024 ** 3), 2),
        "ram_bos_gb": round(ram.available / (1024 ** 3), 2),
        "ram_kullanim_yuzde": ram.percent,
        "disk_toplam_gb": round(disk.total / (1024 ** 3), 2),
        "disk_kullanim_yuzde": disk.percent,
        "seri_no": seri_no_getir(),
        "paket_sayisi": len(paketler),
        "ornek_paketler": ornek_paketler,
        "diskler": diskleri_getir(),
        "ag_arayuzleri": ag_arayuzlerini_getir(),
        "paketler": paketler
    }


def gonder():
    veri = envanter_topla()
    print("[*] Toplanan Envanter:", veri["hostname"], "|", veri["ip_adresi"], "|", veri["mac_adresi"])
    try:
        yanit = requests.post(
            SUNUCU_URL,
            json=veri,
            headers={"X-API-KEY": API_ANAHTARI},
            timeout=15
        )
        if yanit.status_code == 200:
            print("[+] Envanter sunucuya başarıyla gönderildi:", yanit.json())
        else:
            print(f"[!] Sunucu hatası ({yanit.status_code}): {yanit.text}")
    except Exception as e:
        print(f"[!] Sunucuya bağlanılamadı: {e}")


if __name__ == "__main__":
    gonder()