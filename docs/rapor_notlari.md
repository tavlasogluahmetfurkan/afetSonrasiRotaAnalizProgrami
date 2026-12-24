# Rapor notları

Bu dosya, BMT317 dönem projesi akademik raporunun ham malzemesidir. Geliştirme sırasında
alınan kararlar, kullanılan teknolojiler, algoritmalar ve ölçümler burada tutulur; rapor bu
notlardan yazılacaktır. Ekran görüntüleri `docs/img/`, deney çıktıları `docs/deney/`
klasöründedir.

## 1. Problem ve amaç

- Deprem sonrası bir mahallede yollar hasar görür. Kurtarma ekibi bir noktadan (A) bir
  hedefe (B) ya da birden çok enkaz noktasına en kısa **sürede** ulaşmak ister.
- Çalışma alanı: İstanbul, Kadıköy, Moda. OpenStreetMap'ten 1.916 düğüm, 3.794 yönlü kenar
  (yaklaşık 34 km yol) ve 2.063 bina.
  - Kenarların yarısı yaya yolu (1.919 footway, 214 pedestrian, 72 steps).
  - Kenarların 618'i tek yönlü.
- İki problem çözülür:
  1. **Tek hedef:** A'dan B'ye en hızlı rota (en kısa yol problemi).
  2. **Çok hedef:** A'dan çıkıp en çok 10 enkaz noktasını gezen en hızlı sıra. Bu, açık
     uçlu ve asimetrik Gezgin Satıcı Problemi'dir (TSP).

## 2. Model: hasar, hız, yürüme

| Durum | Araç | Yaya | Haritada |
|---|---|---|---|
| Hasarsız | 30 km/sa | 5 km/sa | gri |
| Az hasarlı | geçemez | 5 km/sa | sarı |
| Ağır hasarlı | geçemez | geçemez | kırmızı |
| Tek yönlü yolda ters yön | 10 km/sa | 5 km/sa (yaya yön kuralına bağlı değil) | – |

- Hasar, tıklanan noktanın 50 m yarıçapındaki yol parçalarına uygulanır.
  - Kesişim shapely ile geometrik olarak bulunur.
  - Bir yol daha hafif bir hasarla iyileşmez.
- Araç herhangi bir noktada bırakılabilir (P işareti). Ondan sonra hedefe yüründüğü
  varsayılır.
- Arama durumu `(düğüm, yaya_mı)` çiftidir. Bu çift sayesinde araçla gitmek, aracı bırakmak
  ve yürümek tek bir grafikte birlikte en iyilenir.
- **Neden süre, mesafe değil:**
  - Az hasar yalnız yayaya açık olduğu için kısa bir yürüme uzun bir araç yolundan daha
    yavaş olabilir.
  - Kullanıcı, algoritmanın gereksiz uzun yürüyüş seçtiği bir durumu bildirdi. Nedeni tek
    yönlü bir yol tuzağıydı; araç 1.916 düğümün yalnız 20'sine ulaşabiliyordu.
  - Çözüm olarak ters yönde 10 km/sa ile gitme izni eklendi. Afet anında trafik akışı zaten
    bozuktur.
- **Sanal düğümler:**
  - Seçilen nokta yol parçasının ortasına düşebilir. Bu durumda parça geçici negatif
    numaralı düğümlerle bölünür (`RoadNetwork.connected`).
  - Bölünen parçalar hasar ve yön bilgisini miras alır ve arama bitince silinir.
  - Böylece en yakın düğüme "yapışmaktan" doğan birkaç saniyelik hata ortadan kalkar.

## 3. Algoritmalar: neyi, nerede, neden

| Algoritma | Paradigma | Nerede | Neden | Zaman | Bellek |
|---|---|---|---|---|---|
| Dijkstra | Açgözlü (greedy) | `core/algorithms.py` `dijkstra_search`, `_explore` | Negatif ağırlık olmayan grafikte en kısa süreyi garanti eder | O((V+E) log V) | O(V) |
| A* | Sezgisel bilgili arama | `core/algorithms.py` `astar_search` | Dijkstra ile aynı sonucu daha az düğüm açarak bulur | En kötü O((V+E) log V), pratikte daha az | O(V) |
| Çok hedefli Dijkstra | Açgözlü | `dijkstra_all` | Enkaz noktaları arasındaki süre tablosu, kaynak başına tek arama | O(k·(V+E) log V) | O(V + k²) |
| En Yakın Komşu (Greedy NN) | Açgözlü | `core/tour.py` `greedy_order` | Hızlı ama en iyiyi garanti etmeyen ziyaret sırası | O(n²) | O(n) |
| Held–Karp | Dinamik programlama (bit maskesi) | `core/tour.py` `held_karp_order` | En iyi ziyaret sırasını kesin bulur | O(2ⁿ·n²) | O(2ⁿ·n) |
| Kaba kuvvet (yalnız testte) | Tam tarama | `tests/test_core.py` | Held–Karp'ın doğruluğunu n ≤ 7 için kanıtlamak | O(n!·n) | O(n) |

- **V, E:** arama durum uzayı her düğümü iki kez (araçta / yaya) içerir. Bu yalnız sabit
  çarpanı değiştirir: 2V durum, en çok 4E + V geçiş.
- **A* sezgisi:**
  - Sezgi, hedefe kuş uçuşu (haversine) mesafenin o anki moddaki en yüksek hıza
    bölümüdür: araçta 30 km/sa, yayada 5 km/sa.
  - Gerçek süreyi asla aşmadığı için kabul edilebilirdir (admissible). Bu yüzden A* da en
    iyi rotayı garanti eder.
  - Testlerde ve 300 gerçek rotada Dijkstra ile A* arasında 0 fark ölçüldü.
- **Öncelik kuyruğu:** Python'un `heapq` modülü, yani ikili yığın. Güncelleme yerine "tembel
  silme" kullanılır; eski kayıtlar kuyruktan çıkınca atlanır.
- **Held–Karp sınırı:** arayüz en çok 10 enkaz noktası kabul eder (`config.MAX_SITES`).
  - 2¹⁰·10² ≈ 100 bin adım, milisaniyeler sürer.
  - `core/tour.py` Held–Karp'ı en çok 12 noktaya kadar çalıştırır
    (`MAX_HELD_KARP_SITES`); ölçüm sayfası daha fazlasında yalnız Greedy'yi ölçer.
- **Paradigma şartı:** iki farklı paradigma, açgözlü (Dijkstra, Greedy NN) ve dinamik
  programlama (Held–Karp); ek olarak sezgisel arama (A*).

### Hazır kütüphane fonksiyonlarının gerekçesi

- `heapq`: yığın veri yapısı. Algoritmanın kendisi değil, kuyruk elemanıdır; Dijkstra ve A*
  elle yazıldı.
- `shapely.STRtree`:
  - Tıklanan noktaya en yakın yolu ve hasar çemberine giren yolları bulmak için uzamsal
    indekstir (R-ağacı).
  - Her tıklamada 3.794 kenarı tek tek taramak yerine O(log E) sorgu yapar.
  - Rota algoritmasının parçası değildir.
- `osmnx`: veriyi indirmek ve grafiğe çevirmek içindir. OSMnx'in kendi en kısa yol
  fonksiyonları **kullanılmadı**.
- `networkx`: yalnız testlerde, bağımsız bir referans çözücü olarak kullanılır. Bizim
  Dijkstra'mızın sonucu networkx'in sonucuyla karşılaştırılır.

## 4. Teknolojiler

| Teknoloji | Sürüm | Nerede | Ne için |
|---|---|---|---|
| Python | 3.12.5 | tüm proje | ana dil |
| PyQt6 | 6.6.1 | `ui/` | masaüstü arayüz, harita (QGraphicsView), grafikler (QPainter) |
| OSMnx | 1.9.2 | `core/data_manager.py` | OpenStreetMap yol ağı ve bina verisi |
| GeoPandas | 0.14.3 | `core/data_manager.py` | bina poligonları |
| Shapely | 2.0.2 | `core/data_manager.py` | yol geometrisi, STRtree uzamsal indeks, hasar kesişimi |
| NumPy | 1.26.4 | dolaylı | OSMnx/Shapely bağımlılığı |
| networkx | OSMnx ile gelir | grafik veri yapısı, testlerde referans | MultiDiGraph |
| unittest | standart kütüphane | `tests/test_core.py` | 34 birim testi |
| tracemalloc, time.perf_counter | standart kütüphane | `core/routing.py` `measure` | bellek ve süre ölçümü |

- **Harita projeksiyonu:**
  - Enlem/boylam düzleme metre cinsinden çevrilir; x ekseni cos(enlem) ile ölçeklenir.
  - Bu ölçek olmasaydı harita doğu–batı yönünde %32 gerilmiş görünürdü (1 / cos 41°).
  - Dünya yarıçapı 6.371.009 m, OSMnx ile aynı.
- **Veri önbelleği:** `cache/` klasörü. İlk açılış internetten indirir, sonrakiler
  önbellekten okur.
- **Arka plan yükleme:** harita ayrı bir iş parçacığında (`ui/loader.py`) yüklenir; arayüz
  donmaz.

## 5. Kod yapısı

```
main.py               uygulamayı başlatır
config.py             hızlar, hasar yarıçapı, en çok enkaz noktası
core/coordinate_sys.py  haversine, enlem/boylam <-> metre düzlemi
core/algorithms.py    Dijkstra, A*, çok hedefli Dijkstra
core/data_manager.py  veri yükleme, yol ağı, yola yapıştırma, hasar
core/routing.py       rota birleştirme, ölçüm (süre/bellek)
core/tour.py          Greedy NN, Held–Karp, süre tablosu, çok hedefli plan
ui/main_window.py     ana pencere, sol panel
ui/map_canvas.py      harita çizimi, rota, hasar, işaretler
ui/analysis_window.py karşılaştırma sayfası ve çubuk grafikler
ui/theme.py           renkler, stil, Türkçe sayı/süre biçimleri
tests/test_core.py    34 birim testi
benchmarks/           ölçeklenebilirlik deneyi ve grafikleri
```

## 6. Arayüz anlatımı (ekran görüntüleri)

Görüntüler `python -m benchmarks.screenshots` ile gerçek pencereden, fare tıklamalarıyla
1280×800 boyutunda üretilir. Arayüz değişirse yeniden çalıştırılır. Rastgele deprem
görüntüsü her çalıştırmada farklı olabilir.

| Dosya | Ne gösteriyor |
|---|---|
| `img/01_yukleniyor.png` | Açılış; harita arka planda indirilirken arayüz kullanılabilir |
| `img/02_harita.png` | Moda yol ağı ve binalar; yol sınıfları üç kalınlıkta, lejant, yakınlaştırma |
| `img/03_tek_rota.png` | A→B rotası, Dijkstra: 2 dk 42 sn, araçla 919 m, ters yönde 77 m |
| `img/04_agir_hasar.png` | Rotanın ortasına ağır hasar; yeni rota 18 sn daha uzun, eski rota kesik çizgiyle |
| `img/05_az_hasar.png` | Hedef çevresi az hasarlı: araç P'de bırakılır, 207 m yürünür, 3 dk 59 sn |
| `img/06_rastgele_deprem.png` | Rastgele deprem: 10 ağır + 10 az hasarlı nokta |
| `img/07_analiz_dijkstra_astar.png` | Dijkstra ve A* karşılaştırması: süre, ziyaret edilen düğüm, bellek |
| `img/08_cok_hedef_heldkarp.png` | 6 enkaz noktası, Held–Karp sırası: A→4→2→1→6→3→5, 7 dk 17 sn |
| `img/09_cok_hedef_greedy.png` | Aynı noktalar, Greedy sırası: A→4→6→1→3→5→2, 9 dk 8 sn |
| `img/10_analiz_greedy_heldkarp.png` | Greedy %25,4 daha uzun yol; Held–Karp 29 kat daha uzun hesap (0,44 ms) |

- **Kullanım akışı:**
  1. Haritaya tıklayarak ya da koordinat yazarak A ve B seçilir.
  2. Algoritma seçilir ve "Rota hesapla"ya basılır.
  3. Hasar eklendikçe rota kendiliğinden yeniden hesaplanır.
  4. "Analiz" sekmesi aynı noktalarda iki algoritmayı ölçer.
- **Çok hedef modu:**
  1. A seçilir ve "Nokta ekle" ile en çok 10 enkaz noktası eklenir.
  2. Ziyaret sırası yöntemi (Greedy / Held–Karp) ve yol algoritması (Dijkstra / A*) ayrı
     ayrı seçilir.
- **Renkler:**
  - Rota mavi, yürüme noktalı mavi, ağır hasar kırmızı, az hasar sarı, hasar öncesi rota
    açık gri kesik çizgi.
  - Renkler koyu zemin üzerinde kontrast ölçülerek seçildi; binaların dolgu ve kenar
    rengi ayrıdır.

## 7. Doğrulama

- **34 birim testi:**
  - Küçük ızgaralarda networkx referansıyla eşitlik.
  - Ters yön, yaya kaçışı, geri dönüş yapmama.
  - Grafiğin planlamadan sonra değişmeden kalması.
  - Held–Karp = kaba kuvvet (n = 1–7, ulaşılamaz kenarlar dahil).
  - Greedy'nin en iyiden asla iyi olmaması.
  - Greedy'nin yanıldığı klasik örnek: konumlar [0, 1, −2, 4]; Greedy 10, en iyi 8.
- **Gerçek harita kontrolleri (Moda):**
  - 300 rastgele rotada Dijkstra ile A* arasında 0 uyuşmazlık.
  - 142 rotada araçla gitmekten daha yavaş bir rota 0 kez seçildi.
  - 203 rotada 300 m'den uzun yürüme 4 kez seçildi; dördü de kaçınılmazdı.

## 8. Geliştirme sırasında bulunan ve düzeltilen hatalar

Raporda "geliştirme süreci" bölümü için:

| Hata | Ölçülen etki | Düzeltme |
|---|---|---|
| A* daha uzun rota buluyordu | 289 rotanın 107'sinde, %6,2'ye kadar | Kabul edilebilir sezgi |
| "Hasar öncesi" rota hasarı yok saymıyordu | 39/39 yanlış | `ignore_damage` |
| Hasar çemberini kesen yollar açık kalıyordu | 1.377 kenardan 282'si | Shapely ile geometrik kesişim |
| "Hasarı temizle" sonrası kapalı kalan kenarlar | 132 | Hasar ayrı öznitelikte tutuldu |
| Harita doğu–batı yönünde gerilmişti | %32 | cos(enlem) ölçeği |
| Harita dışına (Ankara) tıklama kabul ediliyordu | – | En çok 100 m yola yapışma |

## 9. Deney sonuçları

Tüm tablolar `docs/deney/sonuclar.md`, ham veri `docs/deney/*.csv` dosyalarındadır. Deney
`python -m benchmarks.scalability` ile yeniden üretilebilir (tohum 2026).

### Deney ortamı

- **Donanım:** Intel Core i7-13700H, 14 GB RAM.
- **Yazılım:** Windows 11 Pro (26200), Python 3.12.5, OSMnx 1.9.2.
- **Büyük ağ:** Kadıköy (42.319 düğüm) ile Üsküdar (35.931 düğüm) OpenStreetMap ağları
  birleştirildi: 78.173 düğüm, 150.631 kenar. Ortak sınır düğümleri aynı OSM numarasını
  taşıdığı için iki ağ birbirine bağlanır.
- **Alt ağlar:** merkeze en yakın 100, 1.000, 5.000, 10.000 ve 50.000 düğüm,
  genişlik öncelikli aramayla (BFS) alındı. Böylece her alt ağ bağlı ve gerçek bir yol
  ağıdır.

### Ölçüm yöntemi

- **Süre:** `time.perf_counter`, birkaç tekrarın ortancası.
- **Bellek:** `tracemalloc` ile en yüksek ayrılan bellek, ayrı bir çalıştırmada ölçüldü;
  izleme kodu yavaşlattığı için süreye karışmaz.
- **Isınma:** ölçümden önce bir çalıştırma yapılıp atıldı.
- **Senaryolar:** hasarsız ve hasarlı senaryolarda **aynı** başlangıç–hedef çiftleri
  kullanıldı. Hasarlı senaryoda yolların %5'i ağır, %5'i az hasarlı.
- **Ön planda çalıştırma:**
  - Deney önce arka planda çalıştırıldığında süreler yaklaşık 3 kat uzun ve düzensiz
    çıktı.
  - Windows arka plan işlemlerini büyük olasılıkla i7-13700H'nin verimlilik (E)
    çekirdeklerine veriyor.
  - Rapordaki sonuçlar ön planda çalıştırılarak alındı.
  - Bu, deney koşulu olarak raporda belirtilmeli.

### Dijkstra'nın en kötü durumu (hedefsiz, bütün ağı tarama)

| V | E | Süre | Düğüm başına |
|---:|---:|---:|---:|
| 100 | 208 | 1,2 ms | 12,3 µs |
| 1.000 | 2.134 | 16,8 ms | 16,8 µs |
| 10.000 | 19.196 | 197,6 ms | 19,8 µs |
| 50.000 | 94.582 | 1.367,8 ms | 27,4 µs |

- Teori O((V+E) log V) diyor. 100'den 50.000 düğüme beklenen büyüme oranı **1.103 kat**,
  ölçülen **1.140 kat**.
- Düğüm başına sürenin yavaşça artması log V çarpanıdır: yığın işlemleri. Büyük ağda
  önbellek etkisi de eklenir.
- Bellek doğrusal büyüyor: 50.000 düğümde yaklaşık 41 MB. Bu, O(V) ile uyumlu.

### Tek hedefe arama: Dijkstra ve A*

- **50.000 düğüm, hasarsız (20 çiftin ortancası):**
  - Dijkstra 525 ms, 20.767 düğüm ziyaret etti.
  - A* 74 ms, 4.224 düğüm ziyaret etti.
  - A* 7,1 kat hızlı, 4,9 kat daha az düğüm açtı ve 4,8 kat daha az bellek kullandı.
- **Doğruluk:** 200 aramanın hepsinde Dijkstra ile A* aynı süreyi buldu (0 uyuşmazlık).
  Bu, sezginin kabul edilebilir olduğunu deneysel olarak da doğrular.
- **Hasarlı ağda arama daha hızlı:**
  - Kapalı yollar arama uzayını küçültür; araç durumları azalır.
  - Bazı çiftlerde başlangıç küçük bir adada kalır. Hedefe ulaşılamaz ve arama erken biter.
  - Ulaşılan çift oranı 15/20 ile 20/20 arasındadır.
- **Gürültü:** tek hedefe aramanın süresi çiftin uzaklığına bağlıdır. Bu yüzden
  ölçeklenebilirlik için asıl ölçüt tam taramadır.

### Ziyaret sırası: Greedy ve Held–Karp

Matrisler Moda'daki gerçek yol sürelerinden alındı; her nokta sayısında 15 örnek kullanıldı.

| n | Greedy süre | Held–Karp süre | Held–Karp bellek | Greedy ort. sapma | Greedy en kötü | Greedy'nin en iyiyi bulduğu |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 0,004 ms | 0,010 ms | 0,8 KB | %0,7 | %9,5 | 13/15 |
| 6 | 0,007 ms | 0,160 ms | 12 KB | %2,4 | %15,2 | 7/15 |
| 10 | 0,012 ms | 6,1 ms | 403 KB | %7,3 | %21,3 | 2/15 |
| 12 | 0,015 ms | 33,8 ms | 1,85 MB | %9,8 | %29,1 | 1/15 |

- **Held–Karp her zaman en iyi sırayı buldu.** Testlerde kaba kuvvetle de doğrulandı.
- **Held–Karp'ın büyümesi:**
  - 10'dan 12 noktaya teori 5,76 kat, ölçüm 5,57 kat.
  - 13'ten 15 noktaya (rastgele matris) teori 5,33 kat, ölçüm 4,54 kat; 15 noktada 0,42 s
    ve 17,6 MB.
  - Bellek her ek noktada iki katına çıkıyor; bu O(2ⁿ·n) ile uyumlu.
  - Küçük n'de sabit maliyetler baskın olduğu için oran teoriden düşük kalır: 3'ten 12'ye
    teori 8.192 kat, ölçüm 3.378 kat.
- **Greedy'nin büyümesi:** 500'den 2.000 noktaya teori 16 kat, ölçüm 15,1 kat. Bu O(n²) ile
  uyumlu; 2.000 noktada 197 ms.
- **Greedy'nin kalitesi:**
  - Nokta sayısı arttıkça Greedy en iyiyi daha az buluyor: 3 noktada 13/15, 12 noktada
    1/15.
  - Ortalama sapma %1'den %10'a çıkıyor. 15 örnekle gürültülü ama eğilim açık.
- **Sonuç:**
  - Uygulamanın 10 nokta sınırında Held–Karp 6 ms sürer, kullanıcı fark etmez. En iyi
    sonucu verdiği için varsayılan yöntemdir.
  - Held–Karp hızla imkânsızlaşır. Ölçülen hızla (15 noktada saniyede yaklaşık 17 milyon
    adım), 15 noktadaki girdi başına 36 bayt ile:
    - 30 noktada yaklaşık 15 saat ve 1 TB bellek gerekir;
    - 40 noktada yaklaşık 3 yıl gerekir.
  - Greedy 2.000 noktayı 0,2 saniyede sıralar. Büyük girdide tek seçenek odur.

### Grafikler (`docs/deney/`)

- `tam_tarama.png`: Dijkstra bütün ağı tarama, log–log; düz bir çizgi.
- `yol_sure.png`, `yol_ziyaret.png`, `yol_bellek.png`: Dijkstra ve A*, ağ büyüdükçe.
- `sira_sure.png`: Greedy ve Held–Karp hesaplama süresi, logaritmik eksen. Held–Karp düz
  bir çizgi yani üstel, Greedy neredeyse yatay.
- `sira_kalite.png`: Greedy'nin en iyiden sapması.

## 10. Sınırlılıklar ve açık sorular

- Araç şu an yaya yollarından ve merdivenlerden de geçebiliyor: 203 rotanın 61'inde
  merdiven, araçla gidilen yolun %19'u yaya yolu. Kullanıcıya soruldu, karar bekleniyor.
- Tek araç kuralı (2026-12-24): araç bir ayakta bırakılırsa sonraki bütün ayaklar yürünür.
  Held–Karp ve Greedy durumu (nokta, araç var mı) ile çalışır; her nokta çifti için üç süre
  (aracı koruyarak, en hızlı, yürüyerek). Bırakılan araca geri dönülmez.
  Moda'da 80 rastgele turda kural ihlali 0; 12 turda araç son ayaktan önce bırakılıyordu.
- Ters yönde gitme sık kullanılıyor: 203 rotanın 105'inde, ortanca 46 m.
- Hız sabitleri varsayımdır: araç 30, yaya 5, ters yön 10 km/sa.
