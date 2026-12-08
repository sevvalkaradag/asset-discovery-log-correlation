from flask import Flask, render_template, redirect, url_for, Response, request, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
import os
import json
import csv
import io
from datetime import datetime
from switch_surucu import port_durum_degistir, kritik_portlari_getir, aktif_modu_getir

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "kurumsal-ips-gizli-anahtar-2026")
AJAN_API_ANAHTARI = os.environ.get("AJAN_API_KEY", "kurumsal-ajan-gizli-token-2026")
db_yolu = os.path.join(os.path.dirname(os.path.dirname(__file__)), "db", "veritabani.sqlite")

KULLANICILAR = {
    "admin": generate_password_hash("Admin123!")
}


def tablolari_hazirla():
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    imlec.execute('''
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            zaman TEXT,
            kullanici TEXT,
            islem TEXT,
            detay TEXT
        )
    ''')
    imlec.execute('''
        CREATE TABLE IF NOT EXISTS cihaz_detay (
            mac_adresi TEXT PRIMARY KEY,
            ip_adresi TEXT,
            hostname TEXT,
            isletim_sistemi TEXT,
            cpu_model TEXT,
            cpu_cekirdek INTEGER,
            ram_toplam_gb REAL,
            ram_kullanim_yuzde REAL,
            disk_toplam_gb REAL,
            disk_kullanim_yuzde REAL,
            seri_no TEXT,
            paket_sayisi INTEGER,
            ornek_paketler TEXT,
            son_guncelleme TEXT,
            detay_json TEXT
        )
    ''')
    # Eski tabloda detay_json sütunu yoksa ekle
    try:
        imlec.execute("ALTER TABLE cihaz_detay ADD COLUMN detay_json TEXT")
    except sqlite3.OperationalError:
        pass
    baglanti.commit()
    baglanti.close()


tablolari_hazirla()


def audit_kaydet(kullanici, islem, detay):
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    zaman_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    imlec.execute(
        "INSERT INTO audit_log (zaman, kullanici, islem, detay) VALUES (?, ?, ?, ?)",
        (zaman_str, kullanici, islem, detay)
    )
    baglanti.commit()
    baglanti.close()


def giris_gerekli(f):
    @wraps(f)
    def kontrol(*args, **kwargs):
        if "kullanici" not in session:
            flash("Devam etmek için yönetici girişi yapmalısınız.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return kontrol


@app.route('/api/envanter', methods=['POST'])
def api_envanter():
    if request.headers.get("X-API-KEY") != AJAN_API_ANAHTARI:
        return jsonify({"hata": "Yetkisiz erişim (Geçersiz API anahtarı)"}), 401

    veri = request.get_json(silent=True)
    if not veri or "mac_adresi" not in veri:
        return jsonify({"hata": "Eksik JSON verisi (mac_adresi zorunlu)"}), 400

    zaman_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    imlec.execute('''
        INSERT INTO cihaz_detay (
            mac_adresi, ip_adresi, hostname, isletim_sistemi, cpu_model, cpu_cekirdek,
            ram_toplam_gb, ram_kullanim_yuzde, disk_toplam_gb, disk_kullanim_yuzde,
            seri_no, paket_sayisi, ornek_paketler, son_guncelleme, detay_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(mac_adresi) DO UPDATE SET
            ip_adresi=excluded.ip_adresi,
            hostname=excluded.hostname,
            isletim_sistemi=excluded.isletim_sistemi,
            cpu_model=excluded.cpu_model,
            cpu_cekirdek=excluded.cpu_cekirdek,
            ram_toplam_gb=excluded.ram_toplam_gb,
            ram_kullanim_yuzde=excluded.ram_kullanim_yuzde,
            disk_toplam_gb=excluded.disk_toplam_gb,
            disk_kullanim_yuzde=excluded.disk_kullanim_yuzde,
            seri_no=excluded.seri_no,
            paket_sayisi=excluded.paket_sayisi,
            ornek_paketler=excluded.ornek_paketler,
            son_guncelleme=excluded.son_guncelleme,
            detay_json=excluded.detay_json
    ''', (
        veri.get("mac_adresi"),
        veri.get("ip_adresi", "-"),
        veri.get("hostname", "-"),
        veri.get("isletim_sistemi", "-"),
        veri.get("cpu_model", "-"),
        veri.get("cpu_cekirdek", 0),
        veri.get("ram_toplam_gb", 0.0),
        veri.get("ram_kullanim_yuzde", 0.0),
        veri.get("disk_toplam_gb", 0.0),
        veri.get("disk_kullanim_yuzde", 0.0),
        veri.get("seri_no", "-"),
        veri.get("paket_sayisi", 0),
        veri.get("ornek_paketler", "-"),
        zaman_str,
        json.dumps(veri, ensure_ascii=False)
    ))
    baglanti.commit()
    baglanti.close()

    return jsonify({"durum": "basarili", "mesaj": f"{veri.get('hostname')} envanteri güncellendi."}), 200


@app.route('/ajan/<mac_adresi>')
@giris_gerekli
def ajan_detay(mac_adresi):
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    imlec.execute('''
        SELECT mac_adresi, ip_adresi, hostname, isletim_sistemi, cpu_model, cpu_cekirdek,
               ram_toplam_gb, ram_kullanim_yuzde, disk_toplam_gb, disk_kullanim_yuzde,
               seri_no, paket_sayisi, ornek_paketler, son_guncelleme, detay_json
        FROM cihaz_detay
        WHERE mac_adresi = ?
    ''', (mac_adresi,))
    kayit = imlec.fetchone()
    baglanti.close()

    if not kayit:
        flash("Cihaz kaydı bulunamadı.", "danger")
        return redirect(url_for("index"))

    detay = json.loads(kayit[14]) if kayit[14] else {}
    return render_template(
        "ajan_detay.html",
        kullanici=session.get("kullanici"),
        kayit=kayit,
        detay=detay
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        kullanici_adi = request.form.get("kullanici_adi", "").strip()
        sifre = request.form.get("sifre", "")

        if kullanici_adi in KULLANICILAR and check_password_hash(KULLANICILAR[kullanici_adi], sifre):
            session["kullanici"] = kullanici_adi
            audit_kaydet(kullanici_adi, "LOGIN", f"Yönetici panele giriş yaptı (IP: {request.remote_addr})")
            return redirect(url_for("index"))
        else:
            audit_kaydet(kullanici_adi or "Bilinmiyor", "LOGIN_FAIL", f"Hatalı giriş denemesi (IP: {request.remote_addr})")
            flash("Kullanıcı adı veya şifre hatalı!", "danger")

    return render_template("login.html")


@app.route('/logout')
@giris_gerekli
def logout():
    kullanici = session.pop("kullanici", "Bilinmiyor")
    audit_kaydet(kullanici, "LOGOUT", "Yönetici oturumu kapattı.")
    flash("Oturum güvenli bir şekilde kapatıldı.", "info")
    return redirect(url_for("login"))


@app.route('/')
@giris_gerekli
def index():
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()

    imlec.execute('''
        SELECT mac_adresi, ip_adresi, switch_adi, port, vlan, kaynak, durum, son_gorulme, isletim_sistemi, acik_portlar
        FROM cihazlar
        ORDER BY CASE WHEN durum IN ('yabanci', 'izole') THEN 0 ELSE 1 END, vlan ASC, ip_adresi ASC
    ''')
    cihaz_kayitlari = imlec.fetchall()

    imlec.execute('''
        SELECT COALESCE(cihazlar.mac_adresi, 'Bilinmiyor'), loglar.kaynak_ip, loglar.mesaj, loglar.zaman, 
               COALESCE(cihazlar.durum, 'guvenli')
        FROM loglar
        LEFT JOIN cihazlar ON loglar.kaynak_ip = cihazlar.ip_adresi
        ORDER BY loglar.id DESC LIMIT 50
    ''')
    korelasyon_kayitlari = imlec.fetchall()

    imlec.execute('SELECT zaman, kullanici, islem, detay FROM audit_log ORDER BY id DESC LIMIT 50')
    audit_kayitlari = imlec.fetchall()

    imlec.execute('''
        SELECT mac_adresi, ip_adresi, hostname, isletim_sistemi, cpu_model, cpu_cekirdek,
               ram_toplam_gb, ram_kullanim_yuzde, disk_toplam_gb, disk_kullanim_yuzde,
               seri_no, paket_sayisi, ornek_paketler, son_guncelleme
        FROM cihaz_detay
        ORDER BY son_guncelleme DESC
    ''')
    ajan_kayitlari = imlec.fetchall()

    istatistik = {
        "toplam": len(cihaz_kayitlari),
        "arp": sum(1 for c in cihaz_kayitlari if c[5] and "ARP" in c[5]),
        "fdb": sum(1 for c in cihaz_kayitlari if c[5] and "FDB" in c[5]),
        "syslog": sum(1 for c in cihaz_kayitlari if c[5] and "SYSLOG" in c[5]),
        "yabanci": sum(1 for c in cihaz_kayitlari if c[6] in ('yabanci', 'izole'))
    }

    imlec.execute('SELECT COALESCE(isletim_sistemi, "Bilinmiyor"), COUNT(*) FROM cihazlar GROUP BY isletim_sistemi')
    os_data = {str(k): v for k, v in imlec.fetchall()}

    imlec.execute('SELECT COALESCE(vlan, "-"), COUNT(*) FROM cihazlar GROUP BY vlan')
    vlan_data = {str(k): v for k, v in imlec.fetchall()}

    topo_nodes = []
    topo_edges = []
    eklenen_switchler = set()

    for c in cihaz_kayitlari:
        mac, ip, sw, port, vlan, kaynak, durum, son_gorulme, os_bilgi, acik_portlar = c

        sw_id = sw if (sw and sw != '-') else 'Bilinmeyen-Ag'
        if sw_id not in eklenen_switchler:
            topo_nodes.append({
                "id": f"sw_{sw_id}",
                "label": sw_id.upper(),
                "shape": "box",
                "color": {"background": "#212529", "border": "#0d6efd"},
                "font": {"color": "#ffffff", "bold": True, "size": 15}
            })
            eklenen_switchler.add(sw_id)

        if durum == 'yabanci':
            renk = {"background": "#dc3545", "border": "#842029"}
            yazi_rengi = "#ffffff"
        elif durum == 'izole':
            renk = {"background": "#343a40", "border": "#000000"}
            yazi_rengi = "#adb5bd"
        else:
            renk = {"background": "#198754", "border": "#0f5132"}
            yazi_rengi = "#ffffff"

        topo_nodes.append({
            "id": mac,
            "label": f"{ip}\n(VLAN {vlan})",
            "title": f"IP: {ip} | MAC: {mac} | OS: {os_bilgi} | Durum: {durum}",
            "shape": "ellipse",
            "color": renk,
            "font": {"color": yazi_rengi, "size": 12}
        })

        edge_etiket = port if (port and port != '-') else f"VLAN {vlan}"
        topo_edges.append({
            "from": f"sw_{sw_id}",
            "to": mac,
            "label": edge_etiket,
            "dashes": True if durum == 'izole' else False,
            "color": {"color": "#dc3545" if durum in ('yabanci', 'izole') else "#6c757d"},
            "font": {"size": 10, "align": "middle"}
        })

    if "switch1" in eklenen_switchler and "switch2" in eklenen_switchler:
        topo_edges.append({
            "from": "sw_switch1",
            "to": "sw_switch2",
            "label": "TRUNK",
            "width": 3,
            "color": {"color": "#0d6efd"},
            "font": {"size": 11, "bold": True, "color": "#0d6efd"}
        })

    baglanti.close()

    return render_template(
        'index.html',
        kullanici=session.get("kullanici"),
        loglar=korelasyon_kayitlari,
        cihazlar=cihaz_kayitlari,
        audit_loglar=audit_kayitlari,
        ajan_kayitlari=ajan_kayitlari,
        kritik_portlar=list(kritik_portlari_getir()),
        istatistik=istatistik,
        os_labels=json.dumps(list(os_data.keys())),
        os_values=json.dumps(list(os_data.values())),
        vlan_labels=json.dumps(list(vlan_data.keys())),
        vlan_values=json.dumps(list(vlan_data.values())),
        topo_nodes=json.dumps(topo_nodes),
        topo_edges=json.dumps(topo_edges)
    )


@app.route('/port_kapat/<switch_adi>/<port_adi>')
@giris_gerekli
def port_kapat(switch_adi, port_adi):
    kullanici = session.get("kullanici")
    hedef = f"{switch_adi}:{port_adi}"

    if hedef in kritik_portlari_getir():
        audit_kaydet(kullanici, "ENGEL_KRITIK_PORT", f"{hedef} kritik port olduğu için kapatma işlemi engellendi!")
        flash(f"⛔ İŞLEM ENGELLENDİ: {hedef} kritik port (Whitelist) listesinde olduğu için kapatılamaz!", "danger")
        return redirect(url_for('index'))

    if switch_adi != '-' and port_adi != '-':
        try:
            sonuc = port_durum_degistir(switch_adi, port_adi, "down")

            baglanti = sqlite3.connect(db_yolu)
            imlec = baglanti.cursor()
            imlec.execute("UPDATE cihazlar SET durum = 'izole' WHERE switch_adi = ? AND port = ?", (switch_adi, port_adi))
            baglanti.commit()
            baglanti.close()

            audit_kaydet(kullanici, "PORT_KAPAT", sonuc)
            flash(f"🛑 {sonuc}", "warning")
        except Exception as e:
            audit_kaydet(kullanici, "PORT_KAPAT_HATA", f"{hedef} kapatılamadı: {e}")
            flash(f"Port kapatılırken hata oluştu: {e}", "danger")

    return redirect(url_for('index'))


@app.route('/port_ac/<switch_adi>/<port_adi>')
@giris_gerekli
def port_ac(switch_adi, port_adi):
    kullanici = session.get("kullanici")
    hedef = f"{switch_adi}:{port_adi}"

    if switch_adi != '-' and port_adi != '-':
        try:
            sonuc = port_durum_degistir(switch_adi, port_adi, "up")

            baglanti = sqlite3.connect(db_yolu)
            imlec = baglanti.cursor()
            imlec.execute("UPDATE cihazlar SET durum = 'guvenli' WHERE switch_adi = ? AND port = ?", (switch_adi, port_adi))
            baglanti.commit()
            baglanti.close()

            audit_kaydet(kullanici, "PORT_AC", sonuc)
            flash(f"✅ {sonuc}", "success")
        except Exception as e:
            audit_kaydet(kullanici, "PORT_AC_HATA", f"{hedef} açılamadı: {e}")
            flash(f"Port açılırken hata oluştu: {e}", "danger")

    return redirect(url_for('index'))


@app.route('/rapor_indir')
@giris_gerekli
def rapor_indir():
    kullanici = session.get("kullanici")
    baglanti = sqlite3.connect(db_yolu)
    imlec = baglanti.cursor()
    imlec.execute('''
        SELECT mac_adresi, ip_adresi, isletim_sistemi, acik_portlar, switch_adi, port, vlan, kaynak, durum, son_gorulme
        FROM cihazlar
        ORDER BY CASE WHEN durum IN ('yabanci', 'izole') THEN 0 ELSE 1 END, vlan ASC, ip_adresi ASC
    ''')
    kayitlar = imlec.fetchall()
    baglanti.close()

    cikti = io.StringIO()
    yazici = csv.writer(cikti, delimiter=';')
    yazici.writerow(['MAC Adresi', 'IP Adresi', 'Isletim Sistemi', 'Acik Portlar', 'Switch', 'Port', 'VLAN', 'Kesif Kaynagi', 'Durum', 'Son Gorulme'])
    for satir in kayitlar:
        yazici.writerow(satir)

    csv_icerik = cikti.getvalue().encode('utf-8-sig')
    dosya_adi = f"ag_envanter_raporu_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    audit_kaydet(kullanici, "RAPOR_INDIR", f"Envanter raporu indirildi ({dosya_adi}).")

    return Response(
        csv_icerik,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={dosya_adi}'}
    )


if __name__ == '__main__':
    print(f"[*] Platform başlatılıyor... Aktif Mod: {aktif_modu_getir().upper()}")
    app.run(debug=False, host='0.0.0.0', port=5000)