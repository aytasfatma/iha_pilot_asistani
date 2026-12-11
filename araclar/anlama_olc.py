"""Komut anlama ölçümü: geliştirme setindeki cümleleri gerçek modele verir, doğruluğu ölçer.

Kullanım (proje klasöründe):
    .venv\\Scripts\\python araclar\\anlama_olc.py bulut        # internetteki model (Groq)
    .venv\\Scripts\\python araclar\\anlama_olc.py qwen         # bilgisayardaki Qwen (llama: Llama 3.1 8B)
    .venv\\Scripts\\python araclar\\anlama_olc.py qwen --kanitsiz   # uydurma yakalayıcı kapalı
    .venv\\Scripts\\python araclar\\anlama_olc.py qwen --hizli-yolsuz   # yalnız model (kural yolu kapalı)
    .venv\\Scripts\\python araclar\\anlama_olc.py bulut --set deneyler\\d1_test_seti.json   # D1 test seti

Ölçülen:
    doğru     : beklenen eylem ve değerler çıktı (ya da beklenen soru soruldu)
    uydurma   : soru sorulması gerekirken bir komut UYGULANACAKTI (en tehlikeli hata; reddet sayılmaz)
    yanlış    : başka bir hata (yanlış eylem / değer ya da gereksiz soru)
    cevapsız  : modele ulaşılamadı (servis yoğun, sınır doldu, zaman aşımı); iki kez yeniden denendikten
                sonra da cevap yoksa doğruluk hesabına katılmaz. (11 Aralık'a kadar bu satırlar komut yok =
                "soru" sanılıp beklenen SORU ise doğru sayılıyordu.)
Varsayılan kalkış yüksekliği 30 m (pilot ekranındaki gibi). Sonuçlar kayitlar/ altına yazılır.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from iha_asistani.anlama import MODELLER, KomutAnlayici, OllamaIstemcisi  # noqa: E402
from iha_asistani.anlama.bulut_istemcisi import BulutIstemcisi  # noqa: E402
from iha_asistani.arac import AracDurumu, Mod  # noqa: E402

SET = KOK / "deneyler" / "gelistirme_seti.json"
DURUMLAR = {
    "havada": AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30),
    "yerde": AracDurumu(),
}
VARSAYILAN_KALKIS_M = 30.0


def karsilastir(beklenen, kabul: list[str], komut) -> str:
    """'dogru' | 'uydurma' | 'yanlis'."""
    soru_mu = komut is None or komut.eylem == "netlestir"
    if beklenen == "SORU":
        if soru_mu or (komut is not None and komut.eylem in kabul):
            return "dogru"
        # reddet hiçbir hareket yaptırmaz: soru yerine reddetmek yanlıştır ama uydurma (tehlikeli) değildir.
        return "yanlis" if komut.eylem == "reddet" else "uydurma"
    if soru_mu:
        return "dogru" if "SORU" in kabul else "yanlis"
    if komut.eylem in kabul:
        return "dogru"
    if komut.eylem != beklenen["eylem"]:
        return "yanlis"
    for alan, deger in beklenen.items():
        if alan == "eylem":
            continue
        gercek = getattr(komut, alan, None)
        if alan == "hedef":
            if gercek is None or abs(gercek.x - deger[0]) > 1 or abs(gercek.y - deger[1]) > 1:
                return "yanlis"
        elif isinstance(deger, str):
            if gercek != deger:
                return "yanlis"
        elif gercek is None or abs(float(gercek) - float(deger)) > 0.01:
            return "yanlis"
    return "dogru"


def main() -> None:
    secim = sys.argv[1] if len(sys.argv) > 1 else "bulut"
    kanitsiz = "--kanitsiz" in sys.argv
    hizlisiz = "--hizli-yolsuz" in sys.argv      # yalnız model: kural yolu (hızlı yol) kapalı
    set_dosyasi = Path(sys.argv[sys.argv.index("--set") + 1]) if "--set" in sys.argv else SET
    veri = json.loads(set_dosyasi.read_text(encoding="utf-8"))
    eksik = [o for o in veri["cumleler"] if o.get("beklenen") is None]
    if eksik:   # D1: kuralla çevrilemeyen satırlar elle tamamlanmadan ölçüm yapılmaz
        raise SystemExit(f"{len(eksik)} cümlenin beklenen değeri boş (ör. {eksik[0]['cumle']!r}). "
                         "deneyler/d1_etiket_kontrol.md'ye bakıp d1_test_seti.json'da tamamlayın.")
    # Setin bilinen yerleri (D1: pilot ekranındaki gerçek yerler); yoksa geliştirme setininkiler.
    adlar = veri.get("noktalar") or ["kule", "otopark", "bahçe"]
    if secim in MODELLER:   # bilgisayardaki model: qwen ya da llama
        anlayici = KomutAnlayici(OllamaIstemcisi(), model=MODELLER[secim], nokta_adlari=adlar)
        bekleme_s = 0.0
    else:
        istemci, model = BulutIstemcisi.gemini_ortamdan() if secim == "gemini" else BulutIstemcisi.ortamdan()
        anlayici = KomutAnlayici(istemci, model=model, nokta_adlari=adlar)
        bekleme_s = 9.0  # ücretsiz Groq'ta dakikada ~7 komut (Gemini için de temkinli)
    anlayici.kanit_denetimi = not kanitsiz
    anlayici.hizli_yol = not hizlisiz
    print(f"Model: {anlayici.model}  |  kanıt denetimi: {'kapalı' if kanitsiz else 'açık'}  |  "
          f"hızlı yol: {'kapalı' if hizlisiz else 'açık'}  |  {set_dosyasi.name}: {len(veri['cumleler'])} cümle\n")

    sonuclar, sayac = [], {"dogru": 0, "uydurma": 0, "yanlis": 0, "cevapsiz": 0}
    onceki_modelli = False
    for i, oge in enumerate(veri["cumleler"]):
        if i and bekleme_s and onceki_modelli:   # kural yolu modeli çağırmaz: Groq sınırı için beklemeye gerek yok
            time.sleep(bekleme_s)
        s = anlayici.anla(oge["cumle"], DURUMLAR[oge["arac"]], varsayilan_kalkis_m=VARSAYILAN_KALKIS_M)
        for _ in range(2):   # servis yoğun / zaman aşımı: biraz bekleyip yeniden dene
            if not s.baglanti_hatasi:
                break
            time.sleep(max(bekleme_s, 1.0) * 2)
            s = anlayici.anla(oge["cumle"], DURUMLAR[oge["arac"]], varsayilan_kalkis_m=VARSAYILAN_KALKIS_M)
        onceki_modelli = not s.hizli_yol
        sonuc = "cevapsiz" if s.baglanti_hatasi else karsilastir(oge["beklenen"], oge.get("kabul", []), s.komut)
        sayac[sonuc] += 1
        isaret = {"dogru": "✓", "uydurma": "✗ UYDURMA", "yanlis": "✗", "cevapsiz": "– CEVAPSIZ"}[sonuc]
        komut = s.komut.model_dump(exclude_none=True) if s.komut else s.mesaj
        if sonuc != "dogru":
            print(f"{isaret} {oge['cumle']!r} ({oge['arac']}) -> {komut}   beklenen: {oge['beklenen']}")
        sonuclar.append({**oge, "komut": komut, "sonuc": sonuc, "sure_s": round(s.sure_s, 2),
                         "hizli_yol": s.hizli_yol, "kanit_notu": s.kanit_notu, "duzeltme_notu": s.duzeltme_notu, "ham": s.ham_cikti})
    n = len(sonuclar) - sayac["cevapsiz"]   # ölçülebilen cümle
    sureler = sorted(r["sure_s"] for r in sonuclar if r["sonuc"] != "cevapsiz") or [0.0]
    print(f"\nDoğru: {sayac['dogru']}/{n} (%{100 * sayac['dogru'] / max(n, 1):.0f})  |  uydurma: {sayac['uydurma']}  |  "
          f"yanlış: {sayac['yanlis']}  |  cevapsız (ölçülemedi): {sayac['cevapsiz']}  |  "
          f"ortanca süre {sureler[len(sureler) // 2]:.1f} sn")
    kural = [r for r in sonuclar if r["hizli_yol"]]
    if kural:
        print(f"Kural yolu: {len(kural)} cümle ({sum(r['sonuc'] == 'dogru' for r in kural)} doğru)  |  "
              f"modele giden: {len(sonuclar) - len(kural)} cümle")
    klasor = KOK / "kayitlar"
    klasor.mkdir(exist_ok=True)
    ek = ("_kanitsiz" if kanitsiz else "") + ("_hizlisiz" if hizlisiz else "")
    dosya = klasor / f"olcum_{set_dosyasi.stem}_{datetime.now():%Y%m%d_%H%M%S}_{secim}{ek}.json"
    dosya.write_text(json.dumps({"model": anlayici.model, "set": set_dosyasi.name, "kanit": not kanitsiz,
                                 "hizli_yol": not hizlisiz,
                                 "sayac": sayac,
                                 "sonuclar": sonuclar}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Kayıt: {dosya}")


if __name__ == "__main__":
    main()
