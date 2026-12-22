# Deney sonuçları

`python -m benchmarks.scalability` ile üretildi; tohum (seed) 2026, toplam 5 dakika.

## Deney ortamı

| | |
|---|---|
| İşlemci | 13th Gen Intel(R) Core(TM) i7-13700H |
| Bellek | 14 GB |
| İşletim sistemi | Windows-11-10.0.26200-SP0 |
| Python | 3.12.5 |
| OSMnx | 1.9.2 |
| NetworkX | 3.7 |
| Tarih | 2026-12-22 |

## 1. Dijkstra'nın en kötü durumu: bütün ağı tarama

Kadıköy ve Üsküdar'ın birleşik yol ağından (78.173 düğüm) merkeze en yakın N düğüm genişlik öncelikli aramayla alındı. Dijkstra hedefsiz çalıştırıldı, yani ulaşılabilen her düğümü kesinleştirdi. 3 farklı başlangıç × 3 tekrar; süre ortancadır. Ölçümden önce bir ısınma çalıştırması yapıldı.

| Düğüm (V) | Kenar (E) | Süre (ms) | Düğüm başına (µs) | Bellek (KB) |
|---:|---:|---:|---:|---:|
| 100 | 208 | 1,2 | 12,3 | 57 |
| 1.000 | 2.134 | 16,8 | 16,8 | 678 |
| 5.000 | 9.259 | 93,8 | 18,8 | 3.591 |
| 10.000 | 19.196 | 197,6 | 19,8 | 8.838 |
| 50.000 | 94.582 | 1.367,8 | 27,4 | 40.987 |

## 2. Yol arama: Dijkstra ve A* (tek hedef)

Aynı alt ağlarda her boyut için 20 rastgele başlangıç–hedef çifti seçildi; iki senaryoda da aynı çiftler çözüldü. Hasarlı senaryoda yolların %5'i ağır, %5'i az hasarlı yapıldı. Her çift 3 kez çözüldü; süre önce çift içinde, sonra çiftler arasında ortancadır. Bellek `tracemalloc` ile ölçülen en yüksek ayrılmadır (çiftlerin ortancası). Ölçümden önce bir ısınma çalıştırması yapıldı.

| Düğüm | Kenar | Senaryo | Algoritma | Süre (ms) | Bellek (KB) | Ziyaret edilen düğüm | Ulaşılan çift | Dijkstra–A* uyuşmazlığı |
|---:|---:|---|---|---:|---:|---:|---:|---:|
| 100 | 208 | hasarsız | Dijkstra | 0,37 | 14 | 31 | 20/20 | 0 |
| 100 | 208 | hasarsız | A* | 0,18 | 8 | 15 | 20/20 | 0 |
| 100 | 208 | hasarlı | Dijkstra | 0,33 | 14 | 28 | 17/20 | 0 |
| 100 | 208 | hasarlı | A* | 0,18 | 8 | 17 | 17/20 | 0 |
| 1.000 | 2.134 | hasarsız | Dijkstra | 11,47 | 431 | 700 | 20/20 | 0 |
| 1.000 | 2.134 | hasarsız | A* | 3,44 | 116 | 246 | 20/20 | 0 |
| 1.000 | 2.134 | hasarlı | Dijkstra | 10,74 | 307 | 636 | 19/20 | 0 |
| 1.000 | 2.134 | hasarlı | A* | 3,32 | 108 | 222 | 19/20 | 0 |
| 5.000 | 9.259 | hasarsız | Dijkstra | 47,36 | 2.406 | 2.787 | 20/20 | 0 |
| 5.000 | 9.259 | hasarsız | A* | 10,46 | 543 | 745 | 20/20 | 0 |
| 5.000 | 9.259 | hasarlı | Dijkstra | 27,61 | 1.072 | 2.406 | 18/20 | 0 |
| 5.000 | 9.259 | hasarlı | A* | 12,99 | 529 | 1.095 | 18/20 | 0 |
| 10.000 | 19.196 | hasarsız | Dijkstra | 106,32 | 4.430 | 5.682 | 20/20 | 0 |
| 10.000 | 19.196 | hasarsız | A* | 26,60 | 1.121 | 1.479 | 20/20 | 0 |
| 10.000 | 19.196 | hasarlı | Dijkstra | 56,73 | 2.444 | 3.416 | 15/20 | 0 |
| 10.000 | 19.196 | hasarlı | A* | 14,49 | 637 | 999 | 15/20 | 0 |
| 50.000 | 94.582 | hasarsız | Dijkstra | 525,50 | 14.776 | 20.767 | 20/20 | 0 |
| 50.000 | 94.582 | hasarsız | A* | 73,91 | 3.110 | 4.224 | 20/20 | 0 |
| 50.000 | 94.582 | hasarlı | Dijkstra | 240,40 | 10.262 | 16.612 | 17/20 | 0 |
| 50.000 | 94.582 | hasarlı | A* | 96,27 | 4.493 | 5.456 | 17/20 | 0 |

## 3. Ziyaret sırası: Greedy Nearest Neighbor ve Held–Karp

Moda yol ağında rastgele seçilen noktalar arasındaki gerçek yol süreleri Dijkstra ile hesaplandı. Her nokta sayısı için 15 örnek çözüldü (her noktaya ulaşılabilen örnekler).

| Nokta | Yöntem | Süre (ms) | Bellek (KB) | Ortalama sapma | En kötü sapma | En iyi sırayı bulduğu örnek |
|---:|---|---:|---:|---:|---:|---:|
| 3 | Greedy | 0,004 | 0,5 | %0,7 | %9,5 | 13/15 |
| 3 | Held–Karp | 0,010 | 0,8 | %0,0 | %0,0 | 15/15 |
| 4 | Greedy | 0,004 | 0,5 | %2,5 | %19,2 | 10/15 |
| 4 | Held–Karp | 0,024 | 1,6 | %0,0 | %0,0 | 15/15 |
| 5 | Greedy | 0,006 | 1,0 | %2,6 | %17,8 | 10/15 |
| 5 | Held–Karp | 0,063 | 3,4 | %0,0 | %0,0 | 15/15 |
| 6 | Greedy | 0,007 | 1,1 | %2,4 | %15,2 | 7/15 |
| 6 | Held–Karp | 0,160 | 12,2 | %0,0 | %0,0 | 15/15 |
| 7 | Greedy | 0,008 | 1,1 | %5,5 | %16,1 | 4/15 |
| 7 | Held–Karp | 0,404 | 34,2 | %0,0 | %0,0 | 15/15 |
| 8 | Greedy | 0,009 | 1,1 | %2,3 | %12,0 | 10/15 |
| 8 | Held–Karp | 1,008 | 81,8 | %0,0 | %0,0 | 15/15 |
| 9 | Greedy | 0,011 | 1,1 | %7,4 | %36,2 | 3/15 |
| 9 | Held–Karp | 2,543 | 183,8 | %0,0 | %0,0 | 15/15 |
| 10 | Greedy | 0,012 | 1,1 | %7,3 | %21,3 | 2/15 |
| 10 | Held–Karp | 6,063 | 402,9 | %0,0 | %0,0 | 15/15 |
| 11 | Greedy | 0,014 | 1,1 | %4,6 | %20,3 | 2/15 |
| 11 | Held–Karp | 14,488 | 869,2 | %0,0 | %0,0 | 15/15 |
| 12 | Greedy | 0,015 | 1,1 | %9,8 | %29,1 | 1/15 |
| 12 | Held–Karp | 33,777 | 1.850,1 | %0,0 | %0,0 | 15/15 |

## 4. Büyük girdilerde büyüme

Rastgele noktalar (5 km × 5 km), tek çalıştırma.

| Yöntem | Nokta | Süre (ms) | Bellek (KB) |
|---|---:|---:|---:|
| Held–Karp | 13 | 91,8 | 3.935,4 |
| Held–Karp | 14 | 200,3 | 8.324,4 |
| Held–Karp | 15 | 416,6 | 17.561,7 |
| Greedy | 100 | 0,6 | 10,4 |
| Greedy | 500 | 13,0 | 44,2 |
| Greedy | 1.000 | 50,6 | 64,4 |
| Greedy | 2.000 | 196,6 | 198,8 |

## Grafikler

![Dijkstra tam tarama](tam_tarama.png)
![Yol arama süresi](yol_sure.png)
![Ziyaret edilen düğüm](yol_ziyaret.png)
![Yol arama belleği](yol_bellek.png)
![Sıralama süresi](sira_sure.png)
![Greedy sapması](sira_kalite.png)
