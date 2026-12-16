# İlgili çalışmalar (literatür taslağı)

> **Taslak notu (yazar için, tezden silinecek):**
> - Bu liste 3 Aralık 2026'da internetten derlenmiştir (yapay zekâ desteğiyle, Claude). Her kaynağın
>   başlığı, yazarları, yılı ve bağlantısı arama sonuçlarındaki kayıtlardan (arXiv sayfası, yayıncı,
>   üniversite deposu) **doğrulanmıştır**. Ancak çoğunun yalnız **özeti** okunmuştur, tam metni değil.
> - Tezde bir kaynaktan **sayı, yöntem ya da sonuç** aktarmadan önce o makalenin tam metnini oku.
> - **[DOĞRULA]** ile işaretli yerlerde künye bilgisi eksik ya da kaynaklar arasında farklıdır.
> - arXiv kaynakları hakemli olmayabilir; tezde bunu belirtmek ya da hakemli sürümünü tercih etmek iyi olur.
> - Bu bölüm bilerek "bu alanda ilk" iddiası içermez. Literatürü sen de taradıktan sonra karar ver.

## 1. Dil modelleriyle robot ve drone yönetimi

Büyük dil modellerinin (LLM) robot yönetiminde kullanımı 2022'den itibaren hızla artmıştır.
**SayCan** (Ahn vd., 2022), dil modelinin önerdiği adımları robotun o an gerçekten yapabileceği
becerilerle sınırlamış ("dil modeli ne yapılmalı der, robot ne yapılabileceğini söyler") ve bu
topraklamanın başarımı neredeyse iki katına çıkardığını raporlamıştır. **Code as Policies** (Liang
vd., 2022) dil modelinin doğal dil komutlarından doğrudan robot kontrol kodu yazabileceğini
göstermiştir. **ChatGPT for Robotics** (Vemprala vd., 2023), aralarında AirSim'de drone
navigasyonunun da bulunduğu görevlerde ChatGPT'yi üst düzey bir fonksiyon kütüphanesiyle
kullanmış; ancak yazarlar modelin çıktısının dikkatli bir inceleme olmadan doğrudan robota
uygulanmaması gerektiğini vurgulamıştır.

Drone'lara özgü çalışmalarda **TypeFly** (Chen vd., 2023), kullanıcının doğal dildeki görevini
bulut tabanlı bir LLM'e (GPT-4) küçük, özel bir görev diline (MiniSpec) çevirtmiş ve yanıt süresini
azaltmayı hedeflemiştir. Türkiye'den **Sezgin ve Boyacı (2025)**, drone komutlarını LLM ve getirme
destekli üretim (RAG) ile API çağrılarına dönüştüren bir çerçeve önermiş, 1.500 komutluk bir veri
kümesinde ortalama 0,9 sn sorgu süresi raporlamıştır (İngilizce komutlar; Türkçe dergide).

Alanı özetleyen çalışmalar da bulunmaktadır: **Javaid vd. (2024)** LLM tabanlı İHA mimarilerini
gözden geçirmiş; **Chen vd. (2025)** ise akademik çalışmalarla endüstrideki İHA projeleri arasındaki
boşluğu incelemiştir.

## 2. Sesli komutla İHA yönetimi

Sesle drone yönetimi LLM'lerden önce de çalışılmıştır. NASA ve Carnegie Mellon Üniversitesi'nden
çalışmalar, uçuş rotasını ve görev parametrelerini konuşarak tanımlamayı fare ile tanımlamaya göre
kullanıcı çalışmalarıyla karşılaştırmıştır **[DOĞRULA: yazar ve başlıkları tam metinden al]**.
Türkçe tarafında **Sofuoğlu (2017)**, bir drone'u Türkçe tek kelimelik (izole) ses komutlarıyla
yönlendirmek için klasik ses tanıma yöntemlerini (GMM, HMM, DTW, yapay sinir ağları)
karşılaştırmıştır. Daha yakın tarihte **Simões vd. (2024)**, drone'a sesli komut için üç yolu
karşılaştırmıştır: önce yazıya çevirip LLM ile anlamak, sesten doğrudan sınıflandırmak ve Siamese
ağları.

## 3. Dil modeli kullanan robotlarda güvenlik

Dil modelinin robotu yönetmesi yeni güvenlik riskleri doğurmuştur. **Robey vd. (2024)**, RoboPAIR
yöntemiyle LLM ile yönetilen robotların (ticari bir robot köpek dahil) güvenlik filtrelerinin
aşılarak zararlı fiziksel eylemlere yönlendirilebildiğini göstermiştir. Aynı grup **RoboGuard**
(Ravichandran vd., 2025) ile, önceden tanımlı güvenlik kurallarını ortama oturtan ve dil modelinin
planıyla çelişirse planı düzelten iki aşamalı bir koruma önermiştir.

İHA'lar için **PEACE** (Uysal vd., 2026), planlamayı (LLM) alt düzey kontrolden ayıran ve irtifa
sınırı ile yatay geofence'i ayrı bir kısıt katmanında uygulayan bir ajan önermiştir (PX4 otopilotu).
**SAGE-LLM** (Zhao vd., 2026), LLM'in İHA kararlarını bulanık kontrol bariyer fonksiyonlarıyla
doğrulamayı amaçlamıştır.

Dil modellerinin bilinen bir sorunu **halüsinasyondur**, yani modelin girdide olmayan bilgiyi
üretmesi. **Huang vd. (2025)** bu sorunun türlerini, nedenlerini ve tespit yöntemlerini
derlemiştir. Bu tezdeki "uydurma denetimi" (kanıt denetimi) bu soruna komut düzeyinde bir önlemdir.

## 4. Çift katmanlı güvenlik ve çalışma zamanı güvencesi

Bu tezdeki "uygulama katmanı + otopilot katmanı" yaklaşımının köklü bir karşılığı vardır.
**Simplex mimarisi** (Sha, 2001), tam olarak doğrulanamayan karmaşık bir denetleyiciyi basit ve
doğrulanmış bir güvenli denetleyiciyle birlikte çalıştırır; karmaşık parçanın komutu güvensizse
güvenli denetleyici devreye girer. Havacılıkta bu fikir **ASTM F3269** standardıyla
(Çalışma Zamanı Güvencesi, Run-Time Assurance) çerçevelenmiştir: bir izleyici karmaşık işlevi
gözler, gerekirse kontrolü güvenli bir kurtarma işlevine verir. NASA'nın **Safeguard** sistemi
(Young vd., 2017; Dill vd., 2018), otopilottan bağımsız çalışan, uçuştan önce tanımlanan
girilmez/çıkılmaz bölgeleri ve irtifa sınırlarını uygulayan bir geofence sistemidir.

Bu tezde dil modeli "karmaşık, doğrulanamayan parça" konumundadır. Güvenlik katmanı (G1–G12),
sürekli izleyici (S1–S5) ve otopilotun çiti ise güvenli tarafı oluşturur. D3 deneyi, bu iki
güvenlik katmanının birbirini nasıl tamamladığını ölçmektedir.

## 5. Kullanılabilirlik ölçümü

Kullanıcı çalışması (D4) yapılırsa, kullanılabilirlik için yaygın olarak **SUS** (System Usability
Scale; Brooke, 1996) kullanılmaktadır.

## 6. Karşılaştırma

**Tablo 1.** Yakın çalışmalarla karşılaştırma (özetlere göre; tam metinden doğrulanmalı)

| Çalışma | Araç | Dil | Dil modelinin rolü | Ayrı kural katmanı | Otopilot içi koruma | Uçuş sırasında sürekli izleme | Mevzuat | Ses |
|---|---|---|---|---|---|---|---|---|
| ChatGPT for Robotics (2023) | çeşitli, AirSim drone | İngilizce | kod yazar | yok (insan kontrolü) | — | — | — | — |
| TypeFly (2023) | drone | İngilizce | görev programı yazar | — | — | — | — | — |
| Sezgin ve Boyacı (2025) | drone (IoD) | İngilizce | API çağrısı üretir | **[DOĞRULA]** | **[DOĞRULA]** | **[DOĞRULA]** | — | — |
| RoboGuard (2025) | yer robotu | İngilizce | plan üretir | var (kural + düzeltme) | — | — | — | — |
| PEACE (2026) | İHA (PX4) | İngilizce | görev planlar | var (irtifa, geofence) | **[DOĞRULA]** | **[DOĞRULA]** | — | — |
| **Bu çalışma** | İHA (ArduPilot) | **Türkçe** | tek, kalıplı komut seçer | var (G1–G12) | var (çit, failsafe; uçuşta güncellenir) | var (S1–S5) | SHT-İHA 2026 | yazı + ses |

**Bu çalışmanın farkı (taslak):** Yakın çalışmalar çoğunlukla İngilizce ve uçuştan önceki görev
planlamasına odaklanmaktadır. Bu çalışma ise (1) uçuş **sırasında** verilen anlık Türkçe komutları,
(2) dil modelini yalnızca kalıplı bir komut seçen, uydurma denetimiyle sınırlanmış bir parça olarak,
(3) güvenliği hem uygulamada hem otopilotun içinde tutup iki katmanın katkısını ölçerek (D3) ve
(4) Türkiye'nin İHA mevzuatına (SHT-İHA 2026) bağlayarak ele almaktadır. **Bu iddiaları tezde
yazmadan önce literatürü kendin de tara; özellikle PEACE ve Sezgin ve Boyacı'nın tam metinlerini oku.**

## Kaynaklar

- Ahn, M. vd. (2022). Do As I Can, Not As I Say: Grounding Language in Robotic Affordances. *Conference on Robot Learning (CoRL)*, PMLR 205, 287–318. https://arxiv.org/abs/2204.01691
- Brooke, J. (1996). SUS: A "quick and dirty" usability scale. P. W. Jordan, B. Thomas, B. A. Weerdmeester ve A. L. McClelland (Ed.), *Usability Evaluation in Industry* içinde. Taylor and Francis. **[DOĞRULA: sayfa aralığı]**
- Chen, G., Yu, X., Ling, N. ve Zhong, L. (2023). TypeFly: Flying Drones with Large Language Model. arXiv:2312.14950. https://arxiv.org/abs/2312.14950
- Chen, Y., Que, X., Zhang, J., Chen, T., Li, G. ve Chen, J. (2025). When Large Language Models Meet UAVs: How Far Are We? arXiv:2509.12795. https://arxiv.org/abs/2509.12795 **[DOĞRULA: sürüm 2'de başlık ve yazar listesi değişmiş; yayımlandığı dergi kesin değil]**
- Dill, E. T., Hayhurst, K. J., Young, S. D. ve Narkawicz, A. J. (2018). [Safeguard / güvenceli geofence ile otonom tehlike azaltma üzerine NASA makalesi; **başlığı NTRS kaydından al**]. https://ntrs.nasa.gov/citations/20180006283
- Huang, L. vd. (2025). A Survey on Hallucination in Large Language Models: Principles, Taxonomy, Challenges, and Open Questions. *ACM Transactions on Information Systems*. https://doi.org/10.1145/3703155 (arXiv:2311.05232)
- Javaid, S., Saeed, N. ve He, B. (2024). Large Language Models for UAVs: Current State and Pathways to the Future. *IEEE Open Journal of Vehicular Technology*, 5, 1166–1192. https://arxiv.org/abs/2405.01745 **[DOĞRULA: yazar listesi, bir katalogda ek yazar var]**
- Liang, J. vd. (2022). Code as Policies: Language Model Programs for Embodied Control. arXiv:2209.07753. https://arxiv.org/abs/2209.07753
- Ravichandran, Z., Robey, A., Kumar, V., Pappas, G. J. ve Hassani, H. (2025). Safety Guardrails for LLM-Enabled Robots. *IEEE Robotics and Automation Letters* (2026). arXiv:2503.07885. https://arxiv.org/abs/2503.07885
- Robey, A., Ravichandran, Z., Kumar, V., Hassani, H. ve Pappas, G. J. (2024). Jailbreaking LLM-Controlled Robots. arXiv:2410.13691. https://arxiv.org/abs/2410.13691
- Sezgin, A. ve Boyacı, A. (2025). Real-Time Drone Command Processing: A Large Language Model Approach for IoD Systems. *Turkish Journal of Science and Technology*, 20(1), 281–297. https://doi.org/10.55525/tjst.1623326
- Sha, L. (2001). Using Simplicity to Control Complexity. *IEEE Software*, 18(4), 20–28. **[DOĞRULA: cilt/sayı/sayfa]**
- SHGM (2026). İnsansız Hava Aracı Sistemleri Talimatı (SHT-İHA). Sivil Havacılık Genel Müdürlüğü. https://web.shgm.gov.tr/documents/sivilhavacilik/files/SHT-IHA2026.pdf
- Simões, L. E. P., Silva, R. M., Rodrigues, L. B. ve da Silva, G. R. (2024). Evaluating Voice Command Pipelines for Drone Control: From STT and LLM to Direct Classification and Siamese Networks. arXiv:2407.08658. https://arxiv.org/abs/2407.08658
- Sofuoğlu, (2017). İnsansız hava araçlarının uzaktan kontrolü için ses tanıma algoritması implementasyonu [Yüksek lisans tezi]. Yaşar Üniversitesi. https://acikbilim.yok.gov.tr/handle/20.500.12812/698385 **[DOĞRULA: yazarın adı]**
- ASTM International (2021). ASTM F3269-21: Standard Practice for Methods to Safely Bound Behavior of Aircraft Systems Containing Complex Functions Using Run-Time Assurance. https://store.astm.org/f3269-21.html
- Uysal, E., Kehrer, T. ve Panichella, S. (2026). PEACE: A Planner-Executor Agent with Constraint Enforcement for UAVs. arXiv:2606.00104. https://arxiv.org/abs/2606.00104
- Vemprala, S., Bonatti, R., Bucker, A. ve Kapoor, A. (2023). ChatGPT for Robotics: Design Principles and Model Abilities. arXiv:2306.17582. https://arxiv.org/abs/2306.17582
- Young, S. D., Dill, E. T., Hayhurst, K. J. ve Gilabert, R. V. (2017). [Safeguard sisteminin gelişimi ve test sonuçları üzerine NASA makalesi; **başlığı NTRS kaydından al**]. https://ntrs.nasa.gov/citations/20170009617
- Zhao, W. vd. (2026). SAGE-LLM: Towards Safe and Generalizable LLM Controller with Fuzzy-CBF Verification and Graph-Structured Knowledge Retrieval for UAV Decision. arXiv:2602.23719. https://arxiv.org/abs/2602.23719
- ArduPilot geliştirme belgeleri (geofence, SITL, failsafe). https://ardupilot.org/dev/ **[DOĞRULA: kullanılan sayfaların erişim tarihleri]**
