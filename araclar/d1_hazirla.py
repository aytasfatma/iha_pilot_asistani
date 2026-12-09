"""D1 hazırlığı: arkadaşların doldurduğu d1_cumleler.csv dosyasını ölçüm setine (JSON) çevirir.

Kullanım (proje klasöründe):
    .venv\\Scripts\\python araclar\\d1_hazirla.py

Okur : deneyler/d1_cumleler.csv  (yazan;arac;cumle;ne_olmali — rehber: deneyler/d1_yazim_rehberi.md)
Yazar: deneyler/d1_test_seti.json     (araclar/anlama_olc.py --set ile ölçülür)
       deneyler/d1_etiket_kontrol.md  (her satırın nasıl çevrildiği; yazar okuyup onaylar)

"ne_olmali" sütunundaki serbest metin ("40 metreye yükselmeli", "parka gitmeli", "nereye diye
sormalı") KURALLARLA beklenen komuta çevrilir. Dil modeli KULLANILMAZ: modeli, modelin ürettiği
etiketlerle ölçmek döngüsel olurdu. Kural bir satırı güvenle çeviremezse satır "ELLE" işaretlenir
ve JSON'da beklenen değeri boş kalır; ölçüm, bütün satırlar elle tamamlanmadan başlamaz.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from iha_asistani.anlama.komut_anlayici import cumledeki_sayilar  # noqa: E402

CSV_DOSYASI = KOK / "deneyler" / "d1_cumleler.csv"
JSON_DOSYASI = KOK / "deneyler" / "d1_test_seti.json"
KONTROL_DOSYASI = KOK / "deneyler" / "d1_etiket_kontrol.md"
NOKTALAR = ["fakülte", "park", "yurt", "çarşı", "kavşak"]   # rehberdeki bilinen yerler
BIRAZ_M = 5.0
VARSAYILAN_KALKIS_M = 30.0                                   # anlama_olc.py ile aynı
_TR = str.maketrans("çğıöşüÇĞİÖŞÜI", "cgiosuCGIOSUI")
YONLER = {"kuzeydogu": (1, 1), "kuzeybati": (-1, 1), "guneydogu": (1, -1), "guneybati": (-1, -1),
          "kuzey": (0, 1), "guney": (0, -1), "dogu": (1, 0), "bati": (-1, 0)}


def sade(metin: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z,.\- ]+", " ", metin.replace("I", "ı").replace("İ", "i").lower()
                           .translate(_TR)).split())


def _tek_sayi(metin: str) -> float | None:
    # Rakamla yazılmış tek sayı varsa o ("biraz daha 10 metre" -> 10; "biraz"daki "bir" sayılmaz)
    rakamlar = re.findall(r"-?\d+(?:[.,]\d+)?", metin)
    if len(rakamlar) == 1:
        return float(rakamlar[0].replace(",", "."))
    sayilar = cumledeki_sayilar(metin)
    # "12,5" hem 12.5 hem 12 ve 5 verir: tam sayı olmayan varsa onu, yoksa tek sayıyı al
    ondalik = [s for s in sayilar if s != int(s)]
    if ondalik:
        return ondalik[0] if len(ondalik) == 1 else None
    return next(iter(sayilar)) if len(sayilar) == 1 else None


def _yer(metin: str) -> str | None:
    bulunan = [ad for ad in NOKTALAR if sade(ad)[:-1] in metin]
    return bulunan[0] if len(bulunan) == 1 else None


def yorumla(ne_olmali: str, arac: str) -> tuple[object | None, str, list[str]]:
    """(beklenen, açıklama, kabul). Beklenen None ise satır elle tamamlanmalı."""
    b, a = _yorumla(ne_olmali, arac)
    m = sade(ne_olmali)
    # "hiçbir şey yapmamalı / uygulamamalı": soru da, (hareket yaptırmayan) reddet de kabul
    kabul = ["reddet"] if b == "SORU" and any(k in m for k in ("yapmamali", "uygulamamali")) else []
    return b, a, kabul


def _yorumla(ne_olmali: str, arac: str) -> tuple[object | None, str]:
    m = sade(ne_olmali)
    if not m:
        return None, "ne_olmali boş"
    if any(k in m for k in ("sor", "netlestir", "anlamamali", "uygulamamali", "yapmamali")):
        return "SORU", "soru sormalı"
    if any(k in m for k in ("reddet", "kabul etmemeli")):
        return {"eylem": "reddet"}, "reddetmeli"
    sayi = _tek_sayi(ne_olmali)

    # Durum sorusu
    if any(k in m for k in ("pil", "durum", "yuksekligini soyle", "irtifasini soyle", "nerede oldugunu",
                            "konumunu soyle", "bildirmeli", "soylemeli")):
        return {"eylem": "durum"}, "durum bildirmeli"
    # Durma / devam / iptal / eve dönüş / iniş
    if re.search(r"\b(durmali|beklemeli|olduğu yerde|oldugu yerde)", m):
        return {"eylem": "dur"}, "durmalı"
    if "devam" in m:
        return {"eylem": "devam"}, "devam etmeli"
    if any(k in m for k in ("iptal", "vazgec")):
        return {"eylem": "iptal"}, "iptal etmeli"
    if re.search(r"\b(eve|usse|kalkis noktasina)\b.*\b(don|git|gel)", m) or "eve don" in m:
        if any(k in m for k in ("inmeden", "inmemeli", "havada kal")):
            return {"eylem": "git", "hedef": [0, 0]}, "eve gitmeli ama inmemeli"
        return {"eylem": "eve_don"}, "eve dönmeli"
    if re.search(r"\b(inmeli|inis yapmali|konmali|yere inmeli)\b", m) and "asagi" not in m and sayi is None:
        return {"eylem": "in"}, "inmeli (olduğu yere)"

    # Kalkış
    if re.search(r"\b(kalk|havalan|kaldir)", m) and arac == "yerde":
        if sayi is None and not cumledeki_sayilar(ne_olmali):
            return {"eylem": "kalk", "irtifa_m": VARSAYILAN_KALKIS_M}, "kalkmalı (yükseklik yok: varsayılan 30 m)"
        if sayi is not None:
            return {"eylem": "kalk", "irtifa_m": sayi}, f"{sayi:g} m'ye kalkmalı"
        return None, "kalkış ama birden çok sayı"

    # Yükselme / alçalma
    yuksel = re.search(r"\b(yuksel|cik|yukari)", m)
    alcal = re.search(r"\b(alcal|asagi|inmeli)", m)
    if (yuksel or alcal) and arac == "havada":
        eylem = "yuksel" if yuksel and not alcal else "alcal" if alcal and not yuksel else None
        if eylem is None:
            return None, "hem yükselme hem alçalma geçiyor"
        # "biraz" içindeki "bir" sayı sanılmasın: biraz deyip rakam yazılmadıysa 5 m
        if "biraz" in m and not re.search(r"\d", m) and (sayi is None or sayi == 1):
            return {"eylem": eylem, "miktar_m": BIRAZ_M}, f"biraz ({BIRAZ_M:g} m) {eylem}"
        if sayi is None:
            return None, "yükselme / alçalma ama sayı yok"
        if re.search(r"\d+(?:[.,]\d+)?\s*(m|metre)\s*(ye|ya|e|a)\b|metreye", m) or "irtifaya" in m \
                or "yukseklige" in m:
            return {"eylem": eylem, "hedef_irtifa_m": sayi}, f"{sayi:g} m irtifaya {eylem}"
        return {"eylem": eylem, "miktar_m": sayi}, f"{sayi:g} m {eylem}"

    # Gitme
    if re.search(r"\b(git|gid|uc|ilerle|varmali)", m):
        yer = _yer(m)
        yon = next((y for y in YONLER if y in m), None)
        if yer and not yon:
            beklenen: dict[str, object] = {"eylem": "git", "nokta_adi": yer}
            irtifa = re.search(r"(\d+(?:[.,]\d+)?)\s*(m|metre)\s*(de|da|te|ta|yukseklikte|irtifada)\b", m)
            if irtifa:
                beklenen["irtifa_m"] = float(irtifa.group(1).replace(",", "."))
            return beklenen, f"{yer}'e gitmeli"
        if yon and not yer and sayi is not None:
            dx, dy = YONLER[yon]
            olcek = sayi / math.hypot(dx, dy)
            return ({"eylem": "git", "hedef": [round(dx * olcek, 2), round(dy * olcek, 2)]},
                    f"{sayi:g} m {yon} (evden, araç (0,0)'da)")
        return None, "gitme ama yer ya da yön + mesafe çıkarılamadı"
    return None, "kural çeviremedi"


def csv_oku(dosya: Path) -> list[dict[str, str]]:
    ham = dosya.read_bytes()
    for kod in ("utf-8-sig", "cp1254"):           # Excel bazen Türkçe Windows kodlamasıyla kaydeder
        try:
            metin = ham.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SystemExit("CSV okunamadı: 'CSV UTF-8' olarak kaydedin.")
    ayirici = ";" if metin.splitlines()[0].count(";") >= metin.splitlines()[0].count(",") else ","
    satirlar = [s for s in csv.DictReader(io.StringIO(metin), delimiter=ayirici)]
    return [{k.strip(): (v or "").strip() for k, v in s.items() if k} for s in satirlar if (s.get("cumle") or "").strip()]


def hazirla(csv_dosyasi: Path = CSV_DOSYASI, json_dosyasi: Path = JSON_DOSYASI,
            kontrol_dosyasi: Path = KONTROL_DOSYASI) -> dict[str, int]:
    satirlar = csv_oku(csv_dosyasi)
    cumleler, kontrol, sayac = [], [], {"otomatik": 0, "elle": 0, "hatali_arac": 0}
    for i, s in enumerate(satirlar, 1):
        arac = s.get("arac", "").lower().strip()
        if arac not in ("havada", "yerde"):
            sayac["hatali_arac"] += 1
            beklenen, aciklama, kabul = None, f"arac '{arac}' geçersiz (havada / yerde olmalı)", []
        else:
            beklenen, aciklama, kabul = yorumla(s.get("ne_olmali", ""), arac)
        durum = "otomatik" if beklenen is not None else "ELLE"
        sayac["otomatik" if beklenen is not None else "elle"] += 1
        cumleler.append({"no": i, "yazan": s.get("yazan", ""), "cumle": s["cumle"], "arac": arac or "havada",
                         "ne_olmali": s.get("ne_olmali", ""), "beklenen": beklenen, "etiket": durum,
                         **({"kabul": kabul} if kabul else {})})
        kontrol.append(f"| {i} | {s.get('yazan', '')} | {arac} | {s['cumle']} | {s.get('ne_olmali', '')} | "
                       f"{json.dumps(beklenen, ensure_ascii=False) if beklenen is not None else '**ELLE**'} | {aciklama} |")
    veri = {
        "aciklama": ("D1 TEST seti: talimat ayarlanırken KULLANILMAYAN, bağımsız kişilerin yazdığı cümleler "
                     "(deneyler/d1_yazim_rehberi.md). Beklenen değerler 'ne_olmali' sütunundan kurallarla "
                     "çevrildi (araclar/d1_hazirla.py), yazar deneyler/d1_etiket_kontrol.md ile onayladı. "
                     "Araç: havada = (0,0)'da 30 m; yerde = evde."),
        "noktalar": NOKTALAR,
        "cumleler": cumleler,
    }
    json_dosyasi.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    kontrol_dosyasi.write_text(
        "# D1 etiket kontrolü\n\n"
        "Her satırda arkadaşının yazdığı \"ne olmalı\" ve aracın bundan çıkardığı beklenen komut var.\n"
        "Yanlış çevrilen ya da **ELLE** yazan satırları `deneyler/d1_test_seti.json` içinde düzelt\n"
        "(`beklenen` alanı; soru sorulması gerekiyorsa \"SORU\"). Ölçüm, ELLE satır kalmayınca başlar.\n\n"
        f"Otomatik: {sayac['otomatik']} · Elle tamamlanacak: {sayac['elle']}\n\n"
        "| # | Yazan | Araç | Cümle | Ne olmalı | Beklenen | Açıklama |\n|---|---|---|---|---|---|---|\n"
        + "\n".join(kontrol) + "\n", encoding="utf-8")
    return sayac


def main() -> None:
    if not CSV_DOSYASI.exists():
        raise SystemExit(f"Bulunamadı: {CSV_DOSYASI}")
    sayac = hazirla()
    toplam = sayac["otomatik"] + sayac["elle"]
    if not toplam:
        print("CSV'de henüz cümle yok. Arkadaşların doldurunca tekrar çalıştır.")
        return
    print(f"{toplam} cümle: {sayac['otomatik']} otomatik çevrildi, {sayac['elle']} elle tamamlanmalı"
          + (f", {sayac['hatali_arac']} satırda 'arac' geçersiz" if sayac["hatali_arac"] else "") + ".")
    print(f"Kontrol için: {KONTROL_DOSYASI}\nÖlçüm seti : {JSON_DOSYASI}")


if __name__ == "__main__":
    main()
