# data/

Radarın kendi kayıtları. Bu klasördeki dosyaları radar yazar; elle düzenlemeniz gerekmez.
GitHub Actions her değişikliği bir commit olarak saklar, böylece tüm geçmiş Git'te durur.

| Dosya | İçerik |
| --- | --- |
| `crossings.json` | Geçişlerin tarihli ücret kayıtları (1–6. sınıf). Eski kayıt silinmez, bitiş tarihi doldurulur. |
| `events/*.json` | Her değişiklik kaydı: durum, kanıtlar (kaynak bağlantısı ve alıntı), yürürlük tarihi, geçmiş. |
| `rules/*.json` | Süreli ücretsiz geçiş kuralları (kapsam, başlangıç, bitiş). |
| `state.json` | Kaynakların son durumu: görülen başlıklar, tarife PDF'lerinin özetleri, okunan Resmî Gazete sayıları (`resmi-gazete`) ve doğruluk denetiminin son sonucu (`_denetim`). |
| `health.json` | Kaynak sağlığı: son başarılı okuma, hata. |
| `notifications.json` | Gönderilen bildirimlerin listesi (aynı bildirim iki kez gitmesin diye). |
| `panel.json` | Web panelinin okuduğu özet. |
| `ucret-tablosu.json` | Otoyol gişeleri arası ücretler ve mesafeler (KGM tarife PDF'lerinden; günde bir ve tarife değişince yenilenir). Her gişe: `ad`, `lat`, `lon`, `il`, `bolge`; konum ve il `config/giseler.yaml` kaydından gelir (kayıtta yoksa ya da konumu bilinmiyorsa boş). Ücretine köprü dahil tablolarda `dahil_gecisler` (köprü kimlikleri) ve `dahil_gecis_yerleri` (köprü → köprünün bir yakasındaki istasyon sıraları; uçlarından tam biri bu kümede olan yolculuk köprüden geçer, panel köprü ücretini ayrı satırda gösterir). Paneldeki ücret hesabı ve haritadaki gişeler bu dosyadan gelir. `baglantilar`: tarifeler arası bağlantılar (`config/giseler.yaml`); isteğe bağlı `gecisler` (geçiş kimliği → `yol_km`) Boğaz bağlantısında kullanıcının seçebildiği şehir içi geçişlerdir (FSM, 15 Temmuz, Avrasya; ücreti ayrıca eklenir). |
| `ucret-gecmisi.json` | Otoyolların önceki ücretleri. Her otoyol: `guncel` (`ucret-tablosu.json`'daki ücretlerin başlangıcı ve radarın onları kaydettiği an) ve `donemler` (önceki tarifeler, eskiden yeniye: `baslangic`, `bitis`, `kayit`, gişe adları ve ücretler; ücret düzeni tablodakiyle aynıdır). Radar yeni tarifeyi tabloya yazmadan önce eskisini buraya ekler. Ücretler değişmediyse ya da yalnızca radarın okuma kuralı düzeltildiyse yeni dönem açılmaz; KGM tarihi değiştirmeden ücreti değiştirirse dönem, değişikliğin görüldüğü andan başlar (`tarihsiz`). Dosya silinirse `python -m radar ucret-gecmisi` Git'ten yeniden kurar. Köprü ve tünellerin geçmişi `crossings.json`'dadır. |
| `yol-geometri.json` | Otoyolların ve tablolar arası bağlantıların gerçek yol çizgisi (OpenStreetMap, OSRM ile; Google polyline, hassasiyet 5). Her otoyol: `cizgi`, `km` ve `istasyon_n` (her gişenin çizgideki köşe sırası; konumsuz ya da çizgiden 3 km'den uzak gişe için `null`) ve isteğe bağlı `kollar` (ana hatta oturmayan gişe sırası → `n`: kolun ana hattan ayrıldığı köşe, `cizgi`: ayrılma noktasından gişeye; 60 km'den uzun kol yazılmaz). Panel rotayı bu çizgiden keser; dosya yoksa gişeleri düz çizgiyle birleştirir. Radar turu yazmaz: gişe konumları değişince elle `python -m radar yol-geometri` (yalnız bir otoyol için `--yalniz <otoyol id>`). Boğaz bağlantısının her geçiş için ayrı çizgisi vardır (`gecis`: geçiş kimliği; OSRM'e araç yönü verilerek köprü/tünelden geçirilir). |
| `meta.json` | Panelin en son ne zaman yazıldığı. |

Sıfırdan başlamak isterseniz bu klasördeki README dışındaki her şeyi silin; bir sonraki çalışma
ilk çalıştırma gibi davranır (başlangıç kaydı alır, değişiklik bildirimi göndermez).
