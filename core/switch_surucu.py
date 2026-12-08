import os
import subprocess
import yaml

CONFIG_YOLU = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")


def config_oku():
    with open(CONFIG_YOLU, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def aktif_modu_getir():
    return config_oku().get("mod", "lab").lower()


def kritik_portlari_getir():
    return set(config_oku().get("kritik_portlar", []))


def port_durum_degistir(switch_adi, port_adi, durum):
    """
    durum: 'down' (kapat) veya 'up' (aç)
    config.yaml içindeki moda göre Docker veya Gerçek Switch (SSH/Netmiko) üzerinden işlem yapar.
    """
    ayarlar = config_oku()
    mod = ayarlar.get("mod", "lab").lower()

    if mod == "lab":
        komut = [
            "sudo", "docker", "exec",
            f"clab-bitirme-lab-{switch_adi}",
            "ip", "link", "set", port_adi, durum
        ]
        subprocess.run(komut, check=True)
        return f"[LAB] {switch_adi}:{port_adi} -> {durum.upper()}"

    elif mod == "kurumsal":
        from netmiko import ConnectHandler

        switchler = ayarlar.get("switchler", {})
        if switch_adi not in switchler:
            raise ValueError(f"'{switch_adi}' config.yaml içindeki switchler listesinde tanımlı değil!")

        cihaz = switchler[switch_adi]
        tip = cihaz.get("device_type", "cisco_ios")

        # Markaya göre port kapatma / açma CLI komutları
        if tip == "huawei":
            komutlar = [f"interface {port_adi}", "shutdown" if durum == "down" else "undo shutdown"]
        elif tip == "juniper_junos":
            komutlar = [f"set interfaces {port_adi} disable" if durum == "down" else f"delete interfaces {port_adi} disable"]
        else:
            # Cisco IOS, Aruba, HP ProCurve standartı
            komutlar = [f"interface {port_adi}", "shutdown" if durum == "down" else "no shutdown"]

        with ConnectHandler(**cihaz) as baglanti:
            if cihaz.get("secret"):
                baglanti.enable()
            baglanti.send_config_set(komutlar)
            baglanti.save_config()

        return f"[KURUMSAL-SSH] {switch_adi} ({cihaz['host']}) {port_adi} -> {durum.upper()}"

    else:
        raise ValueError(f"Geçersiz çalışma modu: {mod}. 'lab' veya 'kurumsal' olmalıdır.")